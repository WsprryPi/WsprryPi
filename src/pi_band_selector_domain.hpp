// SPDX-License-Identifier: MIT
#pragma once
#include "pi_band_selector_profile.hpp"
#include <atomic>
#include <functional>
#include <mutex>

namespace wsprrypi::pi_selector {
// Lock order for saves is tone lifecycle, configuration, native management
// admission, selector domain, then the SQLite transaction. Neither RF nor I/O
// callbacks enter a settings owner.
struct Domain {
    std::mutex mutex;
    bool booted{}, busy{};
    std::atomic<bool> restart{false};
    std::atomic<Route> route{Route::Native};
    std::optional<Json> active;
    Json ptt;
    std::string fault;
    std::function<Json()> status;
    bool output_owned() const { return busy || (status && status().value("owned",false)); }
    std::function<void()> cancel;
};
inline Domain &domain() { static Domain value; return value; }
inline void cancel_output() {
    std::function<void()> cancel;
    { std::lock_guard lock(domain().mutex); cancel = domain().cancel; }
    if (cancel) cancel();
}
inline void hardware_fault(const std::string &message) {
    auto &d = domain();
    std::lock_guard lock(d.mutex);
    d.fault = message;
}
inline std::string hardware_error() {
    auto &d = domain();
    std::lock_guard lock(d.mutex);
    return d.fault;
}
inline bool uses_i2c() { return domain().route.load() == Route::I2c; }
inline bool uses_native() { return domain().route.load() == Route::Native; }
inline void require_local_admission() {
    if (domain().restart.load()) throw std::runtime_error("Restart the application to activate saved band selection.");
}
inline Json selector_status() {
    auto &d = domain();
    std::lock_guard lock(d.mutex);
    Json state = d.status ? d.status() : Json::object();
    if (!d.fault.empty()) state["fault"] = d.fault;
    return {{"active_route",d.booted ? Json(d.route.load()==Route::Native ? "native" : d.route.load()==Route::I2c ? "i2c" : "manual") : Json(nullptr)},
            {"active",d.active ? *d.active : Json(nullptr)},{"active_ptt",d.ptt},
            {"restart_required",d.restart.load()},{"output",std::move(state)}};
}
} // namespace wsprrypi::pi_selector
