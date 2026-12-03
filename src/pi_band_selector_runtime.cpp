// SPDX-License-Identifier: MIT
#include "pi_band_selector_runtime.hpp"
#include <algorithm>
#include <stdexcept>

namespace wsprrypi::pi_selector {
namespace {
constexpr Millis operation_time{100};
constexpr Millis dispatch_reserve{300};
}
Runtime::Runtime(Profile profile, Outputs outputs)
    : profile_(std::move(profile)), outputs_(std::move(outputs)) {
    require(profile_.route == Route::I2c && profile_.confirmed && profile_.idle &&
            outputs_.write && outputs_.ptt, "Selector and PTT owners are required.");
    worker_ = std::thread(&Runtime::worker, this);
}
Runtime::~Runtime() {
    {
        Lock lock(mutex_);
        stopping_ = true;
        if (owner_) cancel_locked();
        cv_.notify_all();
    }
    if (startup_cleanup_.joinable()) startup_cleanup_.join();
    if (worker_.joinable()) worker_.join();
}
void Runtime::fault(const std::string &message) {
    if (error_.empty()) error_ = message;
    prepared_ = false;
    cv_.notify_all();
}
bool Runtime::set_ptt(bool on) {
    // PTT has its own GPIO path. No I²C guard or storage lock is required.
    bool ok = false;
    try { ok = outputs_.ptt(on); } catch (...) {}
    if (!on && !ok) ptt_release_failed_ = true;
    ptt_inactive_ = !on && ok;
    if (!ok) fault(on ? "Amp Control assertion failed." : "Amp Control release failed.");
    return ok;
}
bool Runtime::current(std::uint64_t epoch) const {
    return owner_ == epoch && !cancelled_ && !stopping_ && error_.empty();
}
bool Runtime::wait(Lock &lock, std::uint64_t epoch, Time end, bool cleanup) {
    const auto interrupted = [&] { return stopping_ || owner_ != epoch || (!cleanup && !current(epoch)); };
    return !cv_.wait_until(lock, end, interrupted);
}
bool Runtime::write(Lock &lock, std::uint64_t epoch, int logical, Time limit, bool cleanup) {
    const auto now = Clock::now();
    if (pending_ || !ptt_inactive_ || owner_ != epoch || (!cleanup && !current(epoch)) || now >= limit)
        return false;
    intended_ = logical;
    auto op = std::make_shared<Write>(epoch, profile_.port_byte(static_cast<std::uint8_t>(logical)),
                                      std::min(limit, now + operation_time));
    pending_ = op;
    cv_.notify_all();
    cv_.wait_until(lock, op->deadline, [&] {
        return op->done || stopping_ || owner_ != epoch || (!cleanup && !current(epoch));
    });
    if (op->done && op->successful && (cleanup || current(epoch))) return true;
    op->invalidated = true;
    if (!op->running && pending_ == op) pending_.reset();
    known_ = false;
    fault("Band selector write failed, expired, or was interrupted. Commanded state is unknown.");
    return false;
}
void Runtime::worker() {
    Lock lock(mutex_);
    while (true) {
        if (!pending_ && owner_ && initialized_ && !staged_ && !cancelled_ && !finishing_) {
            const auto id = owner_;
            if (!cv_.wait_until(lock, backend_deadline_, [&] {
                    return stopping_ || pending_ || owner_ != id || staged_ || cancelled_;
                })) {
                cancel_locked();
            }
        } else if (!pending_ && !stopping_) {
            cv_.wait(lock);
        }
        if (!pending_ && !stopping_) continue;
        if (stopping_) return;
        auto op = pending_;
        if (owner_ == op->epoch && Clock::now() < op->deadline) {
            op->running = true;
            lock.unlock();
            bool ok = false;
            try { ok = outputs_.write(op->byte, op->deadline, op->invalidated); } catch (...) {}
            const auto completed = Clock::now();
            lock.lock();
            op->successful = ok && !op->invalidated && completed < op->deadline && owner_ == op->epoch;
            if (ok) last_byte_ = op->byte;
            known_ = op->successful;
        }
        op->done = true;
        pending_.reset();
        cv_.notify_all();
    }
}
void Runtime::initialize() {
    Lock lock(mutex_);
    require(!owner_ && !initialized_ && error_.empty(), "Selector initialization is unavailable.");
    const auto epoch = owner_ = ++epoch_;
    if (!set_ptt(false) || !wait(lock,epoch,Clock::now()+Millis(profile_.release_ms)) ||
        !write(lock,epoch,*profile_.idle,Clock::now()+operation_time) ||
        !wait(lock,epoch,Clock::now()+Millis(profile_.settle_ms))) {
        fault("Band selector initialization failed.");
        if (ptt_inactive_ && !ptt_release_failed_) {
            idle_required_ = true;
            // Startup has already confirmed RF inactivity. Retain the epoch
            // while the original syscall retires, then request one fresh idle.
            startup_cleanup_ = std::thread([this,epoch] { (void)finish(epoch,false,true); });
        }
        throw std::runtime_error(error_);
    }
    initialized_ = true;
    owner_ = 0;
}
std::uint64_t Runtime::reserve(Time deadline) {
    Lock lock(mutex_);
    require(initialized_ && !stopping_ && error_.empty() && !owner_ && !pending_ &&
            deadline > Clock::now(), "Band selector is unavailable, busy, or out of time.");
    cancelled_ = staged_ = prepared_ = finishing_ = idle_required_ = false;
    target_pattern_.reset();
    backend_deadline_ = deadline;
    owner_ = ++epoch_;
    cv_.notify_all();
    return owner_;
}
void Runtime::stage(std::uint64_t epoch, std::span<const double> realized) {
    Lock lock(mutex_);
    require(current(epoch) && !staged_ && Clock::now() < backend_deadline_, "Backend preparation expired or was cancelled.");
    target_pattern_ = profile_.resolve(realized);
    staged_ = true;
    cv_.notify_all();
}
void Runtime::prepare(std::uint64_t epoch, std::optional<Time> target) {
    Lock lock(mutex_);
    require(current(epoch) && staged_ && !prepared_, "Band selector preparation is unavailable.");
    if (!target_pattern_) { prepared_ = true; return; }
    const auto begin = Clock::now();
    const auto budget = Millis(profile_.preparation_ms());
    require(!target || *target - begin >= budget, "Insufficient lead time for band selection.");
    const auto latest = target.value_or(begin + budget) - Millis(profile_.lead_ms) - dispatch_reserve;
    idle_required_ = true;
    const auto hold = [&](int ms) {
        const auto end = Clock::now() + Millis(ms);
        return end <= latest && wait(lock,epoch,end) && Clock::now() <= latest;
    };
    if (!set_ptt(false) || !hold(profile_.release_ms) ||
        (profile_.intermediate && (!write(lock,epoch,*profile_.intermediate,latest) || !hold(profile_.dwell_ms))) ||
        !write(lock,epoch,*target_pattern_,latest) || !hold(profile_.settle_ms))
        throw std::runtime_error(error_.empty() ? "Band selection missed its preparation deadline." : error_);
    // Assert close to the target, retaining the complete configured lead.
    // The dispatch reserve absorbs scheduler latency.
    if (target && !wait(lock,epoch,latest)) throw std::runtime_error("Band selection cancelled.");
    if (!current(epoch) || (target && Clock::now() + Millis(profile_.lead_ms) > *target) || !set_ptt(true))
        throw std::runtime_error("Amplifier lead could not be established.");
    ready_at_ = Clock::now() + Millis(profile_.lead_ms);
    if ((target && ready_at_ > *target) || !wait(lock,epoch,ready_at_)) {
        set_ptt(false);
        throw std::runtime_error("Amplifier lead expired or was interrupted.");
    }
    prepared_ = true;
}
bool Runtime::admit(std::uint64_t epoch) {
    Lock lock(mutex_);
    if (!current(epoch) || !prepared_) return false;
    if (target_pattern_ && outputs_.validate_binding) {
        lock.unlock();
        bool valid = true;
        try { outputs_.validate_binding(); } catch (...) { valid = false; }
        lock.lock();
        if (!current(epoch)) return false;
        if (!valid) {
            known_ = false;
            fault("The selected I²C adapter binding is no longer valid.");
            cancel_locked();
            return false;
        }
    }
    return !target_pattern_ || (known_ && Clock::now() >= ready_at_);
}
void Runtime::cancel_locked() {
    cancelled_ = true;
    prepared_ = false;
    if (pending_) {
        pending_->invalidated = true;
        known_ = false;
        fault("Band selector write was interrupted. Commanded state is unknown.");
        if (!pending_->running) pending_.reset();
    }
    if (!ptt_inactive_ && !ptt_release_failed_) set_ptt(false);
    cv_.notify_all();
}
void Runtime::cancel(std::uint64_t epoch) {
    Lock lock(mutex_);
    if (owner_ && owner_ == epoch) cancel_locked();
}
void Runtime::cancel_current() {
    Lock lock(mutex_);
    if (owner_) cancel_locked();
}
bool Runtime::finish(std::uint64_t epoch, bool normal, bool rf_inactive) {
    Lock lock(mutex_);
    if (!owner_ || owner_ != epoch || finishing_) return false;
    finishing_ = true;
    if (!rf_inactive) {
        cancel_locked();
        fault("RF inactivity is unconfirmed. Band selector cleanup is held.");
        return false;
    }
    if (idle_required_ && normal && current(epoch))
        wait(lock,epoch,Clock::now()+Millis(profile_.tail_ms));
    const bool clean_normal = normal && current(epoch);
    if (ptt_release_failed_ || (!ptt_inactive_ && !set_ptt(false))) return false;
    if (pending_) cv_.wait(lock, [&] { return !pending_ || stopping_; });
    if (idle_required_ && !stopping_) {
        if (!wait(lock,epoch,Clock::now()+Millis(profile_.release_ms),true)) return false;
        if ((!clean_normal || cancelled_ || !profile_.hold_between_jobs) &&
            !write(lock,epoch,*profile_.idle,Clock::now()+operation_time,true)) return false;
    }
    owner_ = 0;
    cv_.notify_all();
    return error_.empty();
}
void Runtime::shutdown(bool rf_inactive) {
    Lock lock(mutex_);
    auto retirement = std::move(startup_cleanup_);
    if (retirement.joinable()) {
        lock.unlock();
        retirement.join();
        lock.lock();
    }
    if (owner_) { cancel_locked(); return; }
    if (!initialized_ || !rf_inactive || stopping_ || ptt_release_failed_) return;
    finishing_ = true;
    const auto epoch = owner_ = ++epoch_;
    if (set_ptt(false) && wait(lock,epoch,Clock::now()+Millis(profile_.release_ms),true))
        write(lock,epoch,*profile_.idle,Clock::now()+operation_time,true);
    initialized_ = false;
    if (!pending_) owner_ = 0;
}
bool Runtime::retiredSafely() const {
    std::lock_guard lock(mutex_);
    return !owner_ && !pending_ && ptt_inactive_ && !ptt_release_failed_ &&
           known_ && last_byte_ == profile_.port_byte(*profile_.idle);
}
bool Runtime::cleaning() const { std::lock_guard lock(mutex_); return owner_ && finishing_; }
bool Runtime::owned() const { std::lock_guard lock(mutex_); return owner_ != 0; }
Json Runtime::status() const {
    std::lock_guard lock(mutex_);
    return {{"initialized",initialized_},{"owned",owner_ != 0},{"cleanup_pending",owner_ && finishing_},
            {"ptt_configured",outputs_.ptt_configured},{"commanded_state_known",known_},
            {"intended_pattern",intended_ ? Json(*intended_) : Json(nullptr)},
            {"last_written_byte",last_byte_ ? Json(*last_byte_) : Json(nullptr)},{"fault",error_}};
}
} // namespace wsprrypi::pi_selector
