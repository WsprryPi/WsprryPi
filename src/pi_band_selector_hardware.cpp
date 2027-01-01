// SPDX-License-Identifier: MIT
#include "firmware_mutation.hpp"
#include "pi_band_selector_hardware.hpp"
#include "pi_band_selector_domain.hpp"
#include "pi_band_selector_allocation.hpp"
#include "application_storage/application_state.hpp"
#include "config_types.hpp"
#include "scheduling_internal.hpp"
#include "gpio_output.hpp"
#include "wspr_transmit.hpp"
#if defined(__linux__) && !WSPRRYPI_CONTROLLER_ONLY
#include "WSPR-Transmitter/src/linux_i2c_bus.hpp"
#endif

namespace wsprrypi::pi_selector {
namespace {
std::optional<Outputs> simulated;
std::shared_ptr<Runtime> runtime;
bool simulated_owner{};
using Wall = std::chrono::system_clock;
Time monotonic(Wall::time_point target) {
    return Clock::now() + std::chrono::duration_cast<Clock::duration>(target - Wall::now());
}
class Job final : public WsprTransmitter::OutputJob {
public:
    Job(std::shared_ptr<Runtime> owner, Wall::time_point slot)
        : owner_(std::move(owner)), target_(slot == Wall::time_point{} ? std::nullopt : std::optional(monotonic(slot))),
          epoch_(owner_->reserve(std::min(target_.value_or(Time::max()),Clock::now()+std::chrono::seconds(2)))) {}
    void stage(const std::vector<double> &frequencies) override { owner_->stage(epoch_, frequencies); }
    void prepare(std::optional<Wall::time_point> slot) override {
        if (!target_ && slot) target_ = monotonic(*slot);
        require_local_admission();
        owner_->prepare(epoch_,target_);
    }
    bool admit() override {
        return !domain().restart.load() && owner_->admit(epoch_) &&
            (!target_ || Clock::now() <= *target_ + Millis(50));
    }
    bool cleanupPending() const override { return owner_->cleaning(); }
    void cancel() noexcept override { owner_->cancel(epoch_); }
    bool finish(bool normal,bool inactive) override {
        const bool ok = owner_->finish(epoch_,normal,inactive);
        std::lock_guard lock(domain().mutex);
        domain().busy = owner_->owned();
        return ok;
    }
private:
    const std::shared_ptr<Runtime> owner_;
    std::optional<Time> target_;
    const std::uint64_t epoch_;
};
Outputs physical(const Profile &profile,const ArgParserConfig &cfg) {
#if defined(__linux__) && !WSPRRYPI_CONTROLLER_ONLY
    if (const auto disabled = std::getenv("WSPRRYPI_DISABLE_HARDWARE_ACCESS"); disabled && std::string_view(disabled)=="1")
        throw std::runtime_error("Physical selector access is disabled.");
    auto ptt = std::make_shared<GPIOOutput>();
    if (cfg.use_amp && !ptt->enableGPIOPin(cfg.amp_pin,cfg.amp_pin_active_high))
        throw std::runtime_error("Cannot acquire the configured Amp Control GPIO.");
    auto port = std::make_shared<linux_i2c_bus::Device>(profile.identity,profile.bus.value_or(-1),*profile.address);
    return {[port](std::uint8_t byte, Time deadline, const std::atomic<bool> &cancelled) {
                return port->transaction(deadline,[&] { return port->write(&byte,1,deadline,&cancelled) == 1; });
            },[ptt,enabled=cfg.use_amp](bool on) { return !enabled || ptt->toggleGPIO(on); },cfg.use_amp,
            [port] { port->validate(); }};
#else
    (void)profile; (void)cfg;
    throw std::runtime_error("Physical I²C band selection requires Linux i2c-dev.");
#endif
}
WsprTransmitter::OutputReservation selector_reservation() {
    return [](Wall::time_point slot) -> std::shared_ptr<WsprTransmitter::OutputJob> {
        auto &state = domain();
        std::lock_guard admission(state.mutex);
        require_local_admission();
        require(state.fault.empty() && runtime && !state.busy,"Local band selector is unavailable or busy.");
        auto job = std::make_shared<Job>(runtime,slot);
        state.busy = true;
        return job;
    };
}

void apply_profile(WsprTransmitter &tx, const Json &document, const Json &ptt,
                   const std::function<void()> &persist) {
    auto &d = domain();
    // The scheduler owns native GPIO selection before a job reaches the RF
    // controller. Never wait for it while holding managed configuration admission.
    std::unique_lock scheduler(set_config_mtx,std::try_to_lock);
    if (!scheduler) throw std::runtime_error("output_busy");
    if (config.transmit || !d.rf_quiesced.load())
        throw std::runtime_error("Disable transmissions and confirm local output is idle.");
    auto candidate = config;
    candidate.band_selector_profile = document.dump();
    const auto profile = decode(document,ptt);
    candidate.native_selector_enabled = profile.route == Route::Native;
    candidate.use_amp = ptt.at("enabled");
    candidate.amp_pin = ptt.at("pin");
    candidate.amp_pin_active_high = ptt.at("active_high");
    const bool simulate = candidate.transmit_backend == TransmitBackendKind::SIMULATED;
    if (!simulate) check_allocation(document,ptt,candidate);
    tx.changeOutputReservation([&]() -> WsprTransmitter::OutputReservation {
        std::unique_lock lock(d.mutex);
        if (d.restart.load() || d.output_owned()) throw std::runtime_error("output_busy");
        const bool retiring_native = !runtime;
        const bool unchanged = d.active == document && d.ptt == ptt &&
            !d.activation_held.load() && d.fault.empty() &&
            (!runtime || runtime->status().at("fault") == "");
        const bool previous_hold = d.activation_held.load();
        d.busy = true;
        d.activation_held.store(true);
        lock.unlock();
        bool persisted = false;
        try {
            persist();
            persisted = true;
            if (!unchanged) {
                if (runtime) {
                    runtime->shutdown(true);
                    if (!runtime->retiredSafely())
                        throw std::runtime_error("Previous filter output could not be confirmed idle.");
                }
                if (!simulate && retiring_native) {
                    if (ampControl.isEnabled() && !ampControl.toggleGPIO(false))
                        throw std::runtime_error("Cannot release Amp Control.");
                    ampControl.stop();
                    if (!stop_active_transmission_selectors(&config,false,nullptr,nullptr,true))
                        throw std::runtime_error("Cannot confirm the previous native band GPIO is inactive.");
                    release_idle_selector_gpio_reservations();
                }
                lock.lock();
                d.status = {};
                d.cancel = {};
                runtime.reset();
                lock.unlock();
                if (profile.route == Route::I2c) {
                    if (simulate && !simulated) throw std::runtime_error("Selector simulation fixture is unavailable.");
                    auto owner = std::make_shared<Runtime>(profile,simulate ? *simulated : physical(profile,candidate));
                    lock.lock();
                    runtime = owner;
                    d.status = [owner] { return owner->status(); };
                    d.cancel = [owner] { owner->cancel_current(); };
                    lock.unlock();
                    owner->initialize();
                } else if (!simulate) {
                    if (candidate.use_amp && !ampControl.enableGPIOPin(candidate.amp_pin,candidate.amp_pin_active_high))
                        throw std::runtime_error("Cannot acquire the configured Amp Control GPIO.");
                    if (candidate.native_selector_enabled) {
                        std::string error;
                        if (!sync_configured_selector_gpio_idle_state(candidate,runtime_should_hold_selector_gpios_initialized(candidate),&error))
                            throw std::runtime_error(error);
                    }
                }
            }
            lock.lock();
            config.band_selector_profile = candidate.band_selector_profile;
            config.native_selector_enabled = candidate.native_selector_enabled;
            config.use_amp = candidate.use_amp;
            config.amp_pin = candidate.amp_pin;
            config.amp_pin_active_high = candidate.amp_pin_active_high;
            d.active = document;
            d.ptt = ptt;
            simulated_owner = simulate;
            d.route.store(profile.route);
            d.fault.clear();
            d.busy = false;
            d.activation_held.store(false);
            return profile.route == Route::I2c ? selector_reservation() : WsprTransmitter::OutputReservation{};
        } catch (const std::exception &error) {
            if (!lock.owns_lock()) lock.lock();
            d.busy = false;
            // Only a known pre-journal refusal leaves the old route intact.
            if (!persisted && dynamic_cast<const FirmwareMaintenance *>(&error))
                d.activation_held.store(previous_hold);
            else
                d.fault = error.what();
            throw;
        }
    });
}

}
void set_selector_simulation_fixture(Outputs outputs) {
    std::lock_guard lock(domain().mutex);
    require(!domain().booted && outputs.write && outputs.ptt,"Inject fake selector and PTT before startup.");
    simulated = std::move(outputs);
}
void bind_outputs(const ArgParserConfig &cfg,WsprTransmitter &transmitter) {
    auto &d = domain();
    std::unique_lock lock(d.mutex);
    const auto profile_json = cfg.band_selector_profile.empty() ? std::optional<Json>{}
        : std::optional(Json::parse(cfg.band_selector_profile));
    const Json ptt = {{"enabled",cfg.use_amp},{"pin",cfg.amp_pin},{"active_high",cfg.amp_pin_active_high}};
    if (d.booted) {
        if (d.activation_held.load()) return;
        const bool simulate = cfg.transmit_backend == TransmitBackendKind::SIMULATED;
        if (profile_json != d.active || (uses_i2c() && (d.ptt != ptt || simulate != simulated_owner)))
            d.restart.store(true);
        return;
    }
    d.transmitter_idle = [&transmitter] { return transmitter.outputReservationReplaceable(); };
    d.apply = [&transmitter](const Json &document,const Json &ptt,const std::function<void()> &persist) {
        apply_profile(transmitter,document,ptt,persist);
    };
    d.booted = true;
    d.active = profile_json;
    d.ptt = ptt;
    if (!d.active) return;
    const auto profile = decode(*d.active,d.ptt);
    d.route.store(profile.route);
    if (!uses_i2c()) return;
    simulated_owner = cfg.transmit_backend == TransmitBackendKind::SIMULATED;
    transmitter.setOutputReservation(selector_reservation());
    d.busy = true;
    const auto fixture = simulated;
    const bool simulate = simulated_owner;
    lock.unlock();
    try {
        if (simulate) require(fixture && fixture->write && fixture->ptt,"Simulated I²C selection requires injected selector and PTT owners.");
        else check_allocation(*profile_json,ptt,cfg);
        auto owner = std::make_shared<Runtime>(profile,simulate ? *fixture : physical(profile,cfg));
        lock.lock();
        runtime = owner;
        d.status = [owner] { return owner->status(); };
        d.cancel = [owner] { owner->cancel_current(); };
    } catch (const std::exception &error) {
        if (!lock.owns_lock()) lock.lock();
        d.fault = error.what();
    }
    d.busy = false;
}
void initialize_outputs() {
    if (!uses_i2c()) return;
    std::shared_ptr<Runtime> owner;
    {
        std::lock_guard lock(domain().mutex);
        owner = runtime;
        if (!owner) throw std::runtime_error(domain().fault);
    }
    owner->initialize();
}
void shutdown_outputs(bool rf_inactive) {
    std::shared_ptr<Runtime> owner;
    {
        std::lock_guard lock(domain().mutex);
        owner = runtime;
    }
    if (owner) owner->shutdown(rf_inactive);
}
} // namespace wsprrypi::pi_selector
