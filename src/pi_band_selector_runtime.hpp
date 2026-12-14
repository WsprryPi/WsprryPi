// SPDX-License-Identifier: MIT
#pragma once
#include "pi_band_selector_profile.hpp"
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>

namespace wsprrypi::pi_selector {
using Clock = std::chrono::steady_clock;
using Time = Clock::time_point;
using Millis = std::chrono::milliseconds;

// Hardware and explicitly injected fixtures use the same admission owner.
struct Outputs {
    std::function<bool(std::uint8_t,Time,const std::atomic<bool> &)> write;
    std::function<bool(bool)> ptt;
    bool ptt_configured{};
    std::function<void()> validate_binding{};
};

class Runtime {
public:
    Runtime(Profile, Outputs);
    ~Runtime();
    Runtime(const Runtime &) = delete;
    Runtime &operator=(const Runtime &) = delete;
    void initialize();
    std::uint64_t reserve(Time backend_deadline);
    void stage(std::uint64_t, std::span<const double> realized);
    void prepare(std::uint64_t, std::optional<Time> target);
    bool admit(std::uint64_t);
    void cancel(std::uint64_t);
    void cancel_current();
    bool finish(std::uint64_t, bool normal, bool rf_inactive);
    void shutdown(bool rf_inactive);
    Json status() const;
    bool owned() const;
    bool retiredSafely() const;
    bool cleaning() const;
private:
    using Lock = std::unique_lock<std::mutex>;
    struct Write {
        std::uint64_t epoch;
        std::uint8_t byte;
        Time deadline;
        Write(std::uint64_t id, std::uint8_t value, Time limit) : epoch(id), byte(value), deadline(limit) {}
        bool running{}, done{}, successful{};
        std::atomic<bool> invalidated{false};
    };
    bool set_ptt(bool);
    bool current(std::uint64_t) const;
    bool wait(Lock &, std::uint64_t, Time, bool cleanup = false);
    bool write(Lock &, std::uint64_t, int logical, Time, bool cleanup = false);
    void cancel_locked();
    void fault(const std::string &);
    void worker();
    const Profile profile_;
    const Outputs outputs_;
    mutable std::mutex mutex_;
    std::condition_variable cv_;
    std::shared_ptr<Write> pending_;
    std::uint64_t epoch_{}, owner_{};
    std::optional<int> intended_, last_byte_;
    std::optional<std::uint8_t> target_pattern_;
    Time ready_at_{}, backend_deadline_{};
    bool initialized_{}, cancelled_{}, staged_{}, prepared_{}, finishing_{}, known_{}, stopping_{};
    bool ptt_inactive_{}, ptt_release_failed_{}, idle_required_{};
    std::string error_;
    std::thread worker_;
    std::thread startup_cleanup_;
};
} // namespace wsprrypi::pi_selector
