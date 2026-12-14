#include "local_output/authority.hpp"
#include "local_output/revocation_journal.hpp"

#include <utility>
#include <limits>
#include <stdexcept>

namespace wsprrypi {

PiOutputAuthority::OutputState PiOutputAuthority::output_state_locked() const {
    const auto remote=service_.status();
    return {remote.boot_id,remote.owner_id,remote.job_id,remote.state,remote.output_active,
        local_work_active_,local_test_tone_,output_unknown_};
}
PiOutputAuthority::OutputTransition::OutputTransition(PiOutputAuthority &value)
    :owner(value),before(value.output_state_locked()){}
PiOutputAuthority::OutputTransition::~OutputTransition(){
    try{
    if(before==owner.output_state_locked())return;
    if(owner.output_generation_==std::numeric_limits<std::uint64_t>::max()){
        owner.output_generation_exhausted_=owner.output_unknown_=true;
        owner.effective_local_enable_=false;owner.remote_admission_closed_=true;
    }else ++owner.output_generation_;
    }catch(...){
        owner.output_generation_exhausted_=owner.output_unknown_=true;
        owner.effective_local_enable_=false;owner.remote_admission_closed_=true;
    }
}
PiOutputAuthority::ObservedOutput PiOutputAuthority::observed_output_locked(const std::string &self) const {
    const auto remote=service_.status();
    return {output_generation_,local_work_active_?std::optional<std::string>(self):remote.owner_id,
        local_work_active_?std::nullopt:remote.job_id};
}
PiOutputAuthority::ObservedOutput PiOutputAuthority::observed_output(const std::string &self) const {
    std::lock_guard lock(mutex_);return observed_output_locked(self);
}
bool PiOutputAuthority::reserve_observed_stop(const std::string &self,const std::string &boot,const ObservedOutput &expected){
    std::lock_guard lock(mutex_);
    if(observed_stop_reserved_||output_generation_exhausted_||configuration_users_||boot!=service_.status().boot_id||expected!=observed_output_locked(self))return false;
    observed_stop_reserved_=true;return true;
}
void PiOutputAuthority::release_observed_stop(){std::lock_guard lock(mutex_);observed_stop_reserved_=false;}

PiOutputAuthority::PiOutputAuthority(wsprrypico::native_execution::JobService& service,
                               bool local_enabled, RevocationJournal* journal)
    : service_(service), journal_(journal), requested_local_enable_(local_enabled),
      effective_local_enable_(local_enabled),
      remote_admission_closed_(local_enabled) {
    if (journal_ && !journal_->load()) {
        effective_local_enable_ = false;
        remote_admission_closed_ = true;
        revocation_unavailable_ = true;
    } else if (journal_) {
        revocation_generation_ = journal_->generation();
    }
}

bool PiOutputAuthority::remote_job_active(wsprrypico::native_execution::State state) {
    return state == wsprrypico::native_execution::State::Armed ||
           state == wsprrypico::native_execution::State::Running;
}

PiOutputAuthority::EnableResult PiOutputAuthority::enable_interactive(
    EnableChoice choice, bool confirmed, const std::function<void()>& persist,
    std::optional<std::pair<std::string, std::string>> observed, bool managed_save) {
    std::lock_guard lock(mutex_);
    OutputTransition transition(*this);
    if (choice == EnableChoice::Decline)
        return EnableResult::Declined;
    if (observed_stop_reserved_)
        return EnableResult::ConfirmationRequired;
    const auto status = service_.status();
    if (status.owner_id && !confirmed)
        return EnableResult::ConfirmationRequired;
    if (confirmed && observed &&
        (observed->first != status.owner_id.value_or("") ||
         observed->second != status.job_id.value_or("")))
        return EnableResult::ConfirmationRequired;
    if (managed_save && (configuration_users_ || configuration_pending_ || reconfiguration_hold_ ||
                         output_generation_exhausted_ || output_unknown_ || revocation_unavailable_ ||
                         finishing_remote_job_ || (status.output_active && !status.owner_id) ||
                         status.state == wsprrypico::native_execution::State::Failed))
        throw std::runtime_error("native_configuration_unavailable");
    // Persistence failure leaves ownership and admission untouched. Holding
    // this gate prevents a CLAIM racing the operator's confirmation.
    if (persist) persist();
    return enable_locked(choice == EnableChoice::FinishCurrent);
}

PiOutputAuthority::EnableResult PiOutputAuthority::enable_noninteractive() {
    std::lock_guard lock(mutex_);
    OutputTransition transition(*this);
    if (observed_stop_reserved_) return EnableResult::ConfirmationRequired;
    return enable_locked(false);
}

PiOutputAuthority::EnableResult PiOutputAuthority::enable_locked(bool finish) {
    requested_local_enable_ = true;
    remote_admission_closed_ = true;
    if(output_generation_exhausted_){effective_local_enable_=false;return EnableResult::OutputUnknown;}
    bool durable = !revocation_unavailable_;
    if (!revocation_recorded_for_enable_) {
        durable = durable && (!journal_ || journal_->advance());
        if (durable) {
            revocation_generation_ = journal_ ? journal_->generation() :
                                                        revocation_generation_ + 1;
            revocation_recorded_for_enable_ = true;
        } else revocation_unavailable_ = true;
    }
    const auto status = service_.status();
    if (!durable) finish = false;
    if (status.owner_id && finish && remote_job_active(status.state)) {
        finishing_remote_job_ = true;
        effective_local_enable_ = false;
        return EnableResult::PendingJob;
    }
    if (status.owner_id || status.output_active) {
        if (!service_.local_abort().ok) {
            output_unknown_ = true;
            effective_local_enable_ = false;
            return EnableResult::OutputUnknown;
        }
    }
    finishing_remote_job_ = false;
    if (!durable) {
        effective_local_enable_ = false;
        return EnableResult::RevocationUnavailable;
    }
    if (local_work_active_) {
        // Repeated configuration commits must not revoke a schedule that
        // already holds effective local Enable. A new Enable while a Test
        // Tone or disabled schedule is draining still waits for cleanup.
        if (effective_local_enable_ && !local_test_tone_ && !output_unknown_ &&
            status.state != wsprrypico::native_execution::State::Failed)
            return EnableResult::Enabled;
        effective_local_enable_ = false;
        return EnableResult::PendingLocalWork;
    }
    if (service_.status().output_active || output_unknown_ ||
        service_.status().state == wsprrypico::native_execution::State::Failed) {
        effective_local_enable_ = false;
        return EnableResult::OutputUnknown;
    }
    effective_local_enable_ = true;
    return EnableResult::Enabled;
}

void PiOutputAuthority::finish_takeover_locked() {
    if (!finishing_remote_job_) return;
    const auto status = service_.status();
    if (remote_job_active(status.state)) return;
    if (!service_.local_abort().ok || service_.status().output_active) {
        output_unknown_ = true;
        effective_local_enable_ = false;
    } else if (!local_work_active_ && !output_unknown_) {
        effective_local_enable_ = true;
    }
    finishing_remote_job_ = false;
}

void PiOutputAuthority::disable_local() {
    std::lock_guard lock(mutex_);
    OutputTransition transition(*this);
    requested_local_enable_ = false;
    effective_local_enable_ = false;
    finishing_remote_job_ = false;
    remote_admission_closed_ = revocation_unavailable_;
    revocation_recorded_for_enable_ = false;
}

bool PiOutputAuthority::can_start_local_locked(bool requires_enable) const {
    if(observed_stop_reserved_||output_generation_exhausted_||configuration_users_)return false;
    if (reconfiguration_hold_) return false;
    if (requires_enable && !effective_local_enable_) return false;
    const auto status = service_.status();
    return !status.owner_id && !status.output_active && !output_unknown_ &&
           status.state != wsprrypico::native_execution::State::Failed &&
           !revocation_unavailable_ && !local_work_active_ && !finishing_remote_job_;
}

bool PiOutputAuthority::begin_scheduled_work() {
    std::lock_guard lock(mutex_);
    OutputTransition transition(*this);
    if(observed_stop_reserved_||output_generation_exhausted_)return false;
    if (reconfiguration_hold_) return false;
    if (local_work_active_)
        return local_test_tone_ || effective_local_enable_;
    if (!can_start_local_locked(true)) return false;
    local_work_active_ = true;
    local_test_tone_ = false;
    return true;
}

bool PiOutputAuthority::begin_test_tone() {
    std::lock_guard lock(mutex_);
    OutputTransition transition(*this);
    if (configuration_users_ || !can_start_local_locked(false)) return false;
    local_work_active_ = true;
    local_test_tone_ = true;
    return true;
}

void PiOutputAuthority::end_local_work(bool output_inactive) {
    std::lock_guard lock(mutex_);
    OutputTransition transition(*this);
    end_local_work_locked(output_inactive);
}

void PiOutputAuthority::end_scheduled_work(bool output_inactive) {
    std::lock_guard lock(mutex_);
    OutputTransition transition(*this);
    if (!local_test_tone_) end_local_work_locked(output_inactive);
}

void PiOutputAuthority::end_local_work_locked(bool output_inactive) {
    local_work_active_ = false;
    local_test_tone_ = false;
    if (!output_inactive) output_unknown_ = true;
    effective_local_enable_ = requested_local_enable_ && !output_unknown_ &&
        !revocation_unavailable_ && !finishing_remote_job_ &&
        !service_.status().owner_id && !service_.status().output_active &&
        service_.status().state != wsprrypico::native_execution::State::Failed;
}

bool PiOutputAuthority::begin_configuration() {
    std::lock_guard lock(mutex_);
    const auto status = service_.status();
    if (observed_stop_reserved_ || output_generation_exhausted_ ||
        status.owner_id || status.output_active || output_unknown_ ||
        revocation_unavailable_ || finishing_remote_job_ ||
        status.state == wsprrypico::native_execution::State::Failed)
        return false;
    ++configuration_users_;
    return true;
}

void PiOutputAuthority::end_configuration() {
    std::lock_guard lock(mutex_);
    if (configuration_users_) --configuration_users_;
}

void PiOutputAuthority::suspend_remote_admission() {
    std::lock_guard lock(mutex_);
    configuration_pending_ = true;
}

bool PiOutputAuthority::reserve_reconfiguration() {
    std::lock_guard lock(mutex_);
    const auto state = service_.status();
    if (observed_stop_reserved_ || output_generation_exhausted_ || local_work_active_ || configuration_users_ || state.owner_id ||
        state.output_active || output_unknown_ || finishing_remote_job_)
        return false;
    configuration_pending_ = reconfiguration_hold_ = true;
    return true;
}

bool PiOutputAuthority::local_stop() {
    std::lock_guard lock(mutex_);
    OutputTransition transition(*this);
    const bool had_remote = service_.status().owner_id.has_value() ||
                            service_.status().output_active;
    if (had_remote) (void)enable_locked(false);
    requested_local_enable_ = effective_local_enable_ = finishing_remote_job_ = false;
    remote_admission_closed_ = output_unknown_ || revocation_unavailable_;
    revocation_recorded_for_enable_ = false;
    return !output_unknown_ && !service_.status().output_active &&
           service_.status().state != wsprrypico::native_execution::State::Failed;
}

bool PiOutputAuthority::reconcile_output(const std::function<bool()> &confirm_native_inactive) {
    std::lock_guard lock(mutex_);
    OutputTransition transition(*this);
    if (observed_stop_reserved_ || output_generation_exhausted_ || local_work_active_ ||
        configuration_users_ || revocation_unavailable_ || !confirm_native_inactive())
        return false;
    if (!output_unknown_)
        return true;
    remote_admission_closed_ = true;
    // Recovery is a local takeover even while local scheduling stays disabled.
    // Record it durably before replacing sessions so an absent controller
    // removes its saved assignment when it returns.
    if (journal_ && !journal_->advance()) {
        revocation_unavailable_ = true;
        (void)service_.local_abort();
        effective_local_enable_ = false;
        return false;
    }
    revocation_generation_ = journal_ ? journal_->generation() : revocation_generation_ + 1;
    service_.reset(); // New boot identity invalidates every old session/replay.
    const auto state = service_.status();
    output_unknown_ = state.output_active || state.state == wsprrypico::native_execution::State::Failed;
    finishing_remote_job_ = false;
    effective_local_enable_ = requested_local_enable_ && !output_unknown_;
    remote_admission_closed_ = requested_local_enable_ || output_unknown_;
    return !output_unknown_;
}

void PiOutputAuthority::poll() {
    std::lock_guard lock(mutex_);
    OutputTransition transition(*this);
    service_.poll();
    finish_takeover_locked();
}

wsprrypico::native_execution::ServiceStatus PiOutputAuthority::status() const {
    std::lock_guard lock(mutex_);
    return service_.status();
}

const wsprrypico::native_execution::ServiceConfig& PiOutputAuthority::config() const {
    return service_.config();
}

PiOutputAuthority::Snapshot PiOutputAuthority::snapshot() const {
    std::lock_guard lock(mutex_);
    return snapshot_locked();
}
std::pair<PiOutputAuthority::Snapshot,PiOutputAuthority::ObservedOutput>
PiOutputAuthority::management_snapshot(const std::string &self) const {
    std::lock_guard lock(mutex_);
    return {snapshot_locked(),observed_output_locked(self)};
}
PiOutputAuthority::Snapshot PiOutputAuthority::snapshot_locked() const {
    return {requested_local_enable_, effective_local_enable_, local_work_active_,
            remote_admission_closed_ || configuration_pending_ || reconfiguration_hold_, output_unknown_, revocation_unavailable_,
            finishing_remote_job_,
            revocation_generation_, service_.status(),observed_stop_reserved_};
}
} // namespace wsprrypi
