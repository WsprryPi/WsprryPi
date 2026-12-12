#include "local_output/authority.hpp"

#include "NativeExecution/include/native_execution/inhibited_rf_engine.hpp"

#include <chrono>
#include <cstdint>
#include <future>
#include <stdexcept>
#include <string>

using namespace wsprrypico::native_execution;
using wsprrypi::PiOutputAuthority;

namespace {
void check(bool value, const char* message) {
    if (!value) throw std::runtime_error(message);
}

class TestClock final : public Clock {
public:
    ClockSnapshot now{ClockState::Synchronized, 1'000'000'000'000ULL,
                      10'000'000'000ULL, 1000, 0, LeapState::Normal,
                      std::nullopt};
    ClockSnapshot snapshot() const override { return now; }
};

class TestIdentity final : public IdentitySource {
    char next_ = 'a';
public:
    std::string new_boot_id() override { return std::string(32, next_++); }
};

void test_local_cleanup_and_configuration_hold_admission() {
    TestClock clock;
    TestIdentity ids;
    InhibitedRfEngine engine;
    JobService service(clock, engine, ids);
    PiOutputAuthority authority(service, true);
    check(authority.begin_scheduled_work(), "enabled local work should reserve output");
    check(authority.enable_noninteractive() == PiOutputAuthority::EnableResult::Enabled &&
              authority.snapshot().effective_local_enable &&
              authority.snapshot().local_work_active,
          "reapplying Enable must retain admission for an already enabled local schedule");
    const auto generation = authority.snapshot().revocation_generation;
    check(authority.enable_noninteractive() == PiOutputAuthority::EnableResult::Enabled &&
              authority.snapshot().revocation_generation == generation,
          "repeated Enable must not create another revocation epoch");
    authority.disable_local();
    check(authority.enable_noninteractive() == PiOutputAuthority::EnableResult::PendingLocalWork &&
              !authority.snapshot().effective_local_enable,
          "re-enabling a disabled schedule must wait for outstanding local cleanup");
    authority.disable_local();
    authority.end_scheduled_work(true);
    check(authority.begin_configuration(), "idle local configuration should reserve output");
    check(!authority.begin_test_tone(), "Test Tone must not race local configuration");
    authority.end_configuration();
    check(authority.enable_noninteractive()==PiOutputAuthority::EnableResult::Enabled,
          "Fixture enables local recurrence before its configuration reservation");
    const auto held_output=authority.observed_output(std::string(32,'f'));
    check(authority.begin_configuration()&&!authority.begin_scheduled_work(),
          "A new scheduled occurrence must not race configuration publication");
    check(!authority.reserve_observed_stop(std::string(32,'f'),std::string(32,'a'),held_output),
          "Stop cannot overlap an admitted configuration transaction");
    authority.end_configuration();
    check(authority.begin_scheduled_work(),"Explicit configuration release restores ordinary local admission");
    authority.end_scheduled_work(true);
    authority.disable_local();
    check(authority.begin_test_tone(), "idle Test Tone should reserve output");
    check(authority.enable_noninteractive() == PiOutputAuthority::EnableResult::PendingLocalWork &&
              !authority.snapshot().effective_local_enable,
          "Enable during a Test Tone must still wait for its cleanup");
    authority.end_scheduled_work(true);
    authority.end_local_work(false);
    check(!authority.begin_configuration(), "unknown local output must block configuration");
    check(authority.enable_noninteractive() == PiOutputAuthority::EnableResult::OutputUnknown &&
              !authority.snapshot().effective_local_enable,
          "local Enable must remain ineffective after unconfirmed cleanup");
    const auto held = authority.snapshot().revocation_generation;
    check(!authority.reconcile_output([] { return false; }) &&
              authority.snapshot().output_unknown &&
              authority.snapshot().revocation_generation == held &&
              !authority.begin_scheduled_work(),
          "An idle private engine cannot clear the hold before native cleanup is confirmed");
    check(authority.reconcile_output([] { return true; }) &&
              !authority.snapshot().output_unknown && authority.snapshot().effective_local_enable,
          "Confirmation of native cleanup allows explicit reconciliation");
    const auto recovered = authority.snapshot().revocation_generation;
    check(authority.reconcile_output([] { return true; }) &&
              authority.snapshot().revocation_generation == recovered,
          "Repeating a successful reconciliation cannot replace the current authority");
}
void test_managed_enable_persistence() {
    TestClock clock;
    TestIdentity ids;
    InhibitedRfEngine engine;
    JobService service(clock, engine, ids);
    PiOutputAuthority authority(service);
    const auto enable = [&](const std::function<void()> &persist) {
        return authority.enable_interactive(PiOutputAuthority::EnableChoice::EndNow, false, persist, {}, true);
    };
    check(authority.begin_configuration(), "Ordinary save holds its reservation");
    try {
        enable([] { throw std::logic_error("Enable raced an ordinary save"); });
        throw std::logic_error("Configuration reservation lost");
    } catch (const std::runtime_error &failure) {
        check(std::string(failure.what()) == "native_configuration_unavailable", failure.what());
    }
    authority.end_configuration();
    const auto before = authority.snapshot();
    struct SaveFailure {};
    try {
        enable([] { throw SaveFailure{}; });
        throw std::runtime_error("Failed save reported success");
    } catch (const SaveFailure &) {}
    const auto failed = authority.snapshot();
    check(!failed.requested_local_enable && !failed.effective_local_enable && !failed.remote_admission_closed &&
          !failed.remote.owner_id && failed.revocation_generation == before.revocation_generation,
          "Failed persistence preserves admission and the revocation journal");

    Request request;
    request.session_id = std::string(32, 'a');
    request.request_id = std::string(32, 'b');
    request.principal = "fixture";
    request.payload_digest.fill(1);
    request.operation = "HELLO";
    request.body = HelloBody{};
    check(service.handle(request).ok, "Established isolated job service session");

    // The retired network listener cannot accept a CLAIM. Exercise a claimant
    // reading the actual admission state, then submit that decision to the
    // isolated JobService after Enable (JobService is single-threaded).
    std::promise<void> persisting, attempting;
    auto entered = persisting.get_future();
    auto started = attempting.get_future();
    auto admission = std::async(std::launch::async, [&] {
        check(entered.wait_for(std::chrono::seconds(3)) == std::future_status::ready, "Enable did not reach persistence");
        entered.get();
        attempting.set_value();
        return !authority.snapshot().remote_admission_closed;
    });
    unsigned saves = 0;
    const auto enabled = enable([&] {
        ++saves;
        persisting.set_value();
        check(started.wait_for(std::chrono::seconds(3)) == std::future_status::ready, "Claimant did not start");
        started.get();
        check(admission.wait_for(std::chrono::milliseconds(50)) == std::future_status::timeout,
              "A claimant cannot observe open admission during persistence");
    });
    check(enabled == PiOutputAuthority::EnableResult::Enabled && saves == 1, "Retry saves and enables exactly once");
    const bool admitted = admission.get();
    request.operation = "CLAIM";
    request.request_id = std::string(32, 'c');
    request.body = ClaimBody{std::string(32, 'd'), 5000};
    check(service.handle(Request(request), [admitted](const auto &) { return admitted; }).error == ErrorCode::Busy &&
          !authority.snapshot().remote.owner_id, "Competing CLAIM cannot acquire ownership");
    authority.disable_local();
    request.request_id = std::string(32, 'e');
    check(service.handle(request).ok, "Control CLAIM is valid with open admission");
    const auto conflict = enable([] { throw std::runtime_error("Conflicting enable reached persistence"); });
    check(conflict == PiOutputAuthority::EnableResult::ConfirmationRequired, "Existing owner requires confirmation");
    const auto stale = authority.enable_interactive(PiOutputAuthority::EnableChoice::EndNow, true,
        [] { throw std::logic_error("Stale confirmation reached persistence"); },
        std::pair{std::string(32, 'f'), std::string{}}, true);
    check(stale == PiOutputAuthority::EnableResult::ConfirmationRequired, "Stale owner confirmation refused");
    const auto confirmed = authority.enable_interactive(PiOutputAuthority::EnableChoice::EndNow, true,
        [&] { ++saves; }, std::pair{std::string(32, 'd'), std::string{}}, true);
    check(confirmed == PiOutputAuthority::EnableResult::Enabled && saves == 2 &&
          !authority.snapshot().remote.owner_id, "Confirmed takeover persists before releasing the observed owner");
}

void test_observed_stop_fences_replacement_output() {
    TestClock clock;TestIdentity ids;InhibitedRfEngine engine;
    JobService service(clock,engine,ids);PiOutputAuthority authority(service,false);
    const std::string self(32,'f'),boot(32,'a');
    const auto idle=authority.observed_output(self);
    check(idle.generation==1&&!idle.owner_id&&!idle.job_id,"Initial output observation is explicit idle");
    check(authority.begin_test_tone(),"Fixture local reservation");
    const auto local=authority.observed_output(self);
    check(local.generation>idle.generation&&local.owner_id==self&&!local.job_id,"Local output admission advances the generation");
    check(authority.reserve_observed_stop(self,boot,local),"Current local work can reserve cancellation");
    check(!authority.begin_scheduled_work()&&!authority.begin_test_tone(),"Existing local ownership cannot bypass the cancellation fence");
    authority.end_local_work(true);
    authority.release_observed_stop();
    const auto returned=authority.observed_output(self);
    check(returned.generation>local.generation&&!returned.owner_id&&!returned.job_id,"Idle ABA advances the generation");
    check(!authority.reserve_observed_stop(self,boot,idle),"An old idle observation cannot authorize Stop after output ABA");
    check(!authority.reserve_observed_stop(self,std::string(32,'b'),returned),"A different boot cannot reuse a matching output generation");
    check(authority.reserve_observed_stop(self,boot,returned),"Fresh observation reserves cancellation");
    check(!authority.reserve_observed_stop(self,boot,returned)&&!authority.begin_test_tone(),"Cancellation reservation excludes another Stop and local output");
    check(!authority.begin_configuration(),"Configuration cannot overlap a bound cancellation reservation");
    bool persisted=false;
    check(authority.enable_interactive(PiOutputAuthority::EnableChoice::EndNow,true,[&]{persisted=true;})==
        PiOutputAuthority::EnableResult::ConfirmationRequired&&!persisted&&
        authority.enable_noninteractive()==PiOutputAuthority::EnableResult::ConfirmationRequired&&
        !authority.reserve_reconfiguration()&&!authority.reconcile_output([] { return true; }),
        "Enable, reconfiguration, and recovery cannot replace a bound cancellation reservation or persist first");
    check(authority.observed_output(self)==returned,
          "Reservation does not fabricate an output transition");
    authority.release_observed_stop();
    check(authority.begin_test_tone(), "Explicit release restores local output admission");
    const auto replacement=authority.observed_output(self);
    check(!authority.reserve_observed_stop(self,boot,local)&&authority.observed_output(self)==replacement,
          "Stale Stop must not cancel replacement local output");
    check(authority.reserve_observed_stop(self,boot,replacement),
          "Fresh observation binds the replacement");
    authority.end_local_work(true);
    authority.release_observed_stop();
}

} // namespace

int main() {
    test_local_cleanup_and_configuration_hold_admission();
    test_managed_enable_persistence();
    test_observed_stop_fences_replacement_output();
}
