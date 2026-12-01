// SPDX-License-Identifier: MIT
#include "pi_band_selector_hardware.hpp"
#include "pi_band_selector_domain.hpp"
#include "pi_band_selector_allocation.hpp"
#include "application_storage/application_state.hpp"
#include "config_types.hpp"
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
        const bool simulate = cfg.transmit_backend == TransmitBackendKind::SIMULATED;
        if (profile_json != d.active || (uses_i2c() && (d.ptt != ptt || simulate != simulated_owner)))
            d.restart.store(true);
        return;
    }
    d.booted = true;
    d.active = profile_json;
    d.ptt = ptt;
    if (!d.active) return;
    const auto profile = decode(*d.active,d.ptt);
    d.route.store(profile.route);
    if (!uses_i2c()) return;
    simulated_owner = cfg.transmit_backend == TransmitBackendKind::SIMULATED;
    transmitter.setOutputReservation([](Wall::time_point slot) -> std::shared_ptr<WsprTransmitter::OutputJob> {
        auto &state = domain();
        std::lock_guard admission(state.mutex);
        require_local_admission();
        require(state.fault.empty() && runtime && !state.busy,"Local band selector is unavailable or busy.");
        auto job = std::make_shared<Job>(runtime,slot);
        state.busy = true;
        return job;
    });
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
