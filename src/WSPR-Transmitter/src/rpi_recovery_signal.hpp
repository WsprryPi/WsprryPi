#pragma once

#include <chrono>
#include <condition_variable>
#include <mutex>
#include <optional>

namespace wsprrypi::detail
{
// One worker consumes coalesced watchdog requests. Every change to the
// wait predicate is serialized with the final check before sleep.
template<class Mutex = std::mutex, class Condition = std::condition_variable>
class RpiRecoverySignal
{
public:
    using Clock = std::chrono::steady_clock;

    void stop()
    {
        {
            std::lock_guard lock(mutex_);
            stopped_ = true;
            cancelLocked();
        }
        changed_.notify_all();
    }

    // Latching precedes the watchdog's diagnostic capture and DMA reset.
    // Only the subsequent request may wake the worker for a new fault.
    void latchFault()
    {
        std::lock_guard lock(mutex_);
        faulted_ = true;
    }

    bool faulted() const
    {
        std::lock_guard lock(mutex_);
        return faulted_;
    }

    void request()
    {
        {
            std::lock_guard lock(mutex_);
            if (stopped_ || !enabled_ || !faulted_) return;
            pending_ = immediate;
        }
        changed_.notify_all();
    }

    // A failed attempt cannot resurrect work cancelled while it ran.
    void retry(Clock::time_point earliest)
    {
        {
            std::lock_guard lock(mutex_);
            if (stopped_ || !claimed_ || pending_) return;
            pending_ = earliest;
            claimed_ = false;
        }
        changed_.notify_all();
    }

    void setEnabled(bool enabled)
    {
        {
            std::lock_guard lock(mutex_);
            enabled_ = enabled;
            if (!enabled) cancelLocked();
        }
        changed_.notify_all();
    }

    bool enabled() const
    {
        std::lock_guard lock(mutex_);
        return enabled_;
    }

    void clearFault()
    {
        {
            std::lock_guard lock(mutex_);
            faulted_ = false;
            cancelLocked();
        }
        changed_.notify_all();
    }

    bool wait()
    {
        std::unique_lock lock(mutex_);
        while (!stopped_ && !due())
        {
            if (pending_)
            {
                // The deadline may change while the lock is released.
                const auto deadline = *pending_;
                changed_.wait_until(lock, deadline);
            }
            else
                changed_.wait(lock);
        }
        return !stopped_;
    }

    // The worker may have waited for synchronous recovery since waking.
    // Recheck shutdown, cancellation and the deadline before taking work.
    bool claim(bool allowRetry)
    {
        std::lock_guard lock(mutex_);
        if (stopped_ || !due()) return false;
        // A fresh watchdog request survives transmit-thread state cleanup.
        // Only a deferred retry requires the controller to still be hung.
        claimed_ = *pending_ == immediate || allowRetry;
        pending_.reset();
        return claimed_;
    }

private:
    void cancelLocked()
    {
        pending_.reset();
        claimed_ = false;
    }

    static constexpr auto immediate = Clock::time_point::min();
    bool due() const { return pending_ && Clock::now() >= *pending_; }

    mutable Mutex mutex_;
    Condition changed_;
    bool enabled_{true};
    bool stopped_{false};
    bool faulted_{false};
    bool claimed_{false};
    std::optional<Clock::time_point> pending_;
};
}
