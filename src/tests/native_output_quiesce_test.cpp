#include "local_output/tone_engine.hpp"

#include <chrono>
#include <stdexcept>

using namespace wsprrypico::native_execution;
using namespace wsprrypi;

namespace {
void check(bool value, const char* message) {
    if (!value) throw std::runtime_error(message);
}

class TestClock final : public Clock {
public:
    const std::uint64_t origin = monotonic_now();
    static std::uint64_t monotonic_now() {
        return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(
            std::chrono::steady_clock::now().time_since_epoch()).count());
    }
    ClockSnapshot snapshot() const override {
        const auto monotonic = monotonic_now();
        // Start this fixture at a full UTC second, rather than an arbitrary
        // fractional second with potentially almost no admission window left.
        return {ClockState::Synchronized, 1'000'000'000'000ULL + monotonic - origin,
                monotonic, 1000, 0, LeapState::Normal, std::nullopt};
    }
};

class QuiesceBackend final : public ITransmissionBackend {
public:
    bool startup_ok = true;
    bool cleanup_ok = true;
    bool stopped = false;
    unsigned quiesce_attempts = 0;
    unsigned cleanup_attempts = 0;

    BackendInfo info() const override { return {BackendKind::SIMULATED, "test", "test"}; }
    BackendCapabilities capabilities() const override { return {}; }
    BackendCompileResult configure(const ExecutionPlan&, const BackendExecutionInputs&) override {
        throw std::logic_error("Quiescence must not configure an execution");
    }
    ExecutionResult execute(const ExecutionPlan&) override {
        throw std::logic_error("Quiescence must not start an execution");
    }
    StartupQuiesceResult quiesceForStartup() override {
        ++quiesce_attempts;
        return {startup_ok, {}};
    }
    void stop() noexcept override { stopped = true; }
    CleanupResult cleanup() noexcept override {
        ++cleanup_attempts;
        return {cleanup_ok, {}};
    }
};
} // namespace

int main() {
    TestClock clock;
    const auto deadline = [&] { return clock.snapshot().monotonic_now_ns + 1'000'000'000ULL; };
    QuiesceBackend healthy;
    PiToneEngine engine(healthy, {}, BackendKind::SIMULATED, clock, {});
    check(engine.startup_safe() && !engine.output_active() && healthy.quiesce_attempts == 1,
          "Startup must establish inactive output");
    healthy.cleanup_ok = false;
    check(!engine.disable(deadline()) && healthy.stopped && healthy.cleanup_attempts == 1,
          "Stop must propagate backend cleanup failure");
    healthy.cleanup_ok = true;
    check(engine.disable(deadline()) && !engine.output_active() && healthy.cleanup_attempts == 2,
          "Successful cleanup must confirm inactive output");

    QuiesceBackend uncertain;
    uncertain.startup_ok = false;
    PiToneEngine inhibited(uncertain, {}, BackendKind::SIMULATED, clock, {});
    check(!inhibited.startup_safe() && inhibited.output_active(),
          "Unconfirmed startup quiescence leaves output unknown");
    check(!inhibited.disable(deadline()) && inhibited.output_active() &&
          uncertain.stopped && uncertain.quiesce_attempts == 2,
          "Stopping uncertain output must retry hardware quiescence");
    uncertain.startup_ok = true;
    check(!inhibited.disable(deadline()) && !inhibited.output_active(),
          "Recovery confirms inactive output without overriding failed startup admission");
}
