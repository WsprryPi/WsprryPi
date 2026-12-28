// SPDX-License-Identifier: MIT
#include "rp1_gpclk_route_service.hpp"
#include "WSPR-Transmitter/src/rp1_gpclk_development_policy.hpp"
#include <cstdlib>
#include <limits>
#include <set>
#include <system_error>
#include <stdexcept>
#if defined(__linux__) && !defined(WSPRRYPI_ROUTE_SERVICE_TEST)
#include "rp1_provider_process.hpp"
#include "backend_capabilities.hpp"
#if WSPRRYPI_BACKEND_RP1_GPCLK
#include "WSPR-Transmitter/src/rp1_gpclk_linux_provider.hpp"
#include "WSPR-Transmitter/src/rp1_gpclk_uapi.h"
#endif
#endif

namespace wsprrypi {
namespace {
using Json = nlohmann::json;

unsigned route(int pin) {
    if (pin == 4) return 1;
    if (pin == 20) return 2;
    throw std::invalid_argument("Select GPIO4 or GPIO20.");
}

void require(bool ok) {
    if (!ok) throw std::runtime_error("RP1 route verification failed. Keep transmission off.");
}

void transition(const Json &before, const Json &after, unsigned expected) {
    auto generation = before.at("generation").get<std::uint64_t>();
    require(generation != std::numeric_limits<std::uint64_t>::max() &&
            after.at("generation") == generation + 1 &&
            after.at("session") == before.at("session") && after.at("route") == expected);
}
}

Json Rp1GpclkRouteService::run(const std::string &command) {
    const auto bytes = command_(command);
    require(bytes.size() <= 2048 && bytes.find('\0') == std::string::npos);
    std::set<std::string> keys;
    auto state = Json::parse(bytes, [&](int, Json::parse_event_t event, Json &value) {
        if (event == Json::parse_event_t::key) require(keys.insert(value.get<std::string>()).second);
        return true;
    });
    const bool removing = command == "remove";
    require(state.is_object() && state.size() == (removing ? 6 : 9));
    for (auto key : {"session","generation","overlay","error","route","flags"})
        require(state.at(key).is_number_unsigned());
    require(state["session"] != 0 && state["error"] == 0 && state["route"] <= 2 &&
            (state["route"] == 0 ? state["overlay"] == 0 && state["flags"] == 0 :
             state["overlay"] > 0 && state["overlay"] <= INT32_MAX &&
             state["flags"] == 6 && state["generation"] != 0));
    if (!removing) {
        const auto id = state.at("pair").get<std::string>();
        require(id.size() == 67 && id.compare(0,3,"v1-") == 0 &&
                id.find_first_not_of("0123456789abcdef",3) == std::string::npos &&
                state.at("rebootRequired").is_boolean() &&
                (state.at("outputInhibited") == "Y" || state.at("outputInhibited") == "N"));
    }
    return state;
}

// Skip a busy controller. Serialize with route changes because concurrent
// admin operations can fail with EBUSY. Never bind a frame or select a pin.
const char *Rp1GpclkRouteService::driverStatus() noexcept {
    try {
        std::unique_lock lock(mutex_, std::try_to_lock);
        if (!lock) return "busy";
        const auto state = run("status");
        if (state.at("outputInhibited") == "Y") return "inhibited";
        if (state.at("rebootRequired") == true) return "restart";
        if (state.at("route") == 0) return "neutral";
        return state.at("route") == 1 ? "gpio4" : "gpio20";
    } catch (...) {
        return "unresponsive";
    }
}

Json Rp1GpclkRouteService::effect(const std::string &command) {
    try { return run(command); }
    catch (const std::exception &) {
        // A failed command may have changed the route. Observe once, never replay.
        auto state = run("status");
        throw std::runtime_error("RP1 change failed. Observed route: " +
            std::string(state.at("route") == 1 ? "GPIO4" : state.at("route") == 2 ? "GPIO20" : "none") +
            ". Transmission remains off.");
    }
}

Json Rp1GpclkRouteService::select(int pin, const Json &before) {
    const auto expected = route(pin);
    if (before.at("route") == expected) return before;
    require(before.at("route") == 0);
    auto selected = effect(pin == 4 ? "gpio4" : "gpio20");
    transition(before, selected, expected);
    require(selected.at("pair") == before.at("pair") &&
            selected.at("outputInhibited") == before.at("outputInhibited"));
    return selected;
}

bool Rp1GpclkRouteService::start(int pin) {
    std::lock_guard lock(mutex_);
    route(pin);
    return select(pin, run("status")).at("outputInhibited") == "N";
}

void Rp1GpclkRouteService::change(int old_pin, int new_pin, const std::function<void()> &save) {
    std::lock_guard lock(mutex_);
    if (!old_pin && !new_pin) { save(); return; }
    if (old_pin) route(old_pin);
    if (new_pin) route(new_pin);
    invalidateRp1WsprFrame();
    invalidateRp1GpclkDevelopmentOperation();
    Json current;
    try { current = run("status"); }
    catch (const std::system_error &error) {
        if (new_pin || error.code() != std::errc::no_such_file_or_directory) throw;
        save();
        return;
    }
    if (current["route"] != 0 && (!new_pin || current["route"] != route(new_pin))) {
        require(old_pin && current["route"] == route(old_pin));
        const auto removed = effect("remove");
        transition(current, removed, 0);
        auto neutral = run("status");
        transition(current, neutral, 0);
        require(current["pair"] == neutral["pair"] && current["outputInhibited"] == neutral["outputInhibited"]);
        current = neutral;
    }
    const auto selected = new_pin ? select(new_pin, current) : current;
    try { save(); }
    catch (...) {
        if (new_pin && current.at("route") == 0 && run("status") == selected)
            transition(selected, effect("remove"), 0);
        throw;
    }
}

Json Rp1GpclkRouteService::observe(int pin, bool ordinary_wspr) {
    std::lock_guard lock(mutex_);
    invalidateRp1WsprFrame();
    const auto expected = route(pin);
    const auto state = run("status");
    require(state.at("route") == expected && state.at("outputInhibited") == "N");
    require(frame_ < std::numeric_limits<std::uint64_t>::max());
#if defined(__linux__) && WSPRRYPI_BACKEND_RP1_GPCLK && !defined(WSPRRYPI_ROUTE_SERVICE_TEST)
    Rp1GpclkPosixIo io;
    Rp1GpclkLinuxProvider provider(io);
    Rp1GpclkPassiveSnapshot s;
    std::string error;
    require(provider.passiveSnapshot(s, error) && s.route == expected &&
            s.owner_present == RP1_GPCLK_OBSERVATION_FALSE &&
            s.lease_present == RP1_GPCLK_OBSERVATION_FALSE &&
            s.cleanup_fault == RP1_GPCLK_OBSERVATION_FALSE &&
            s.output_inhibited == RP1_GPCLK_OBSERVATION_FALSE &&
            s.operational_ready == RP1_GPCLK_OBSERVATION_TRUE &&
            s.stable == RP1_GPCLK_OBSERVATION_TRUE && s.gpio_safe == RP1_GPCLK_OBSERVATION_TRUE &&
            s.clock_quiescent == RP1_GPCLK_OBSERVATION_TRUE && s.dma_quiescent == RP1_GPCLK_OBSERVATION_TRUE);
#endif
    ++frame_;
    if (ordinary_wspr) bindRp1WsprFrame(expected, frame_);
    const auto name = "GPIO" + std::to_string(pin);
    return {{"ok",true},{"persisted",name},{"active",name},{"generation",frame_},
            {"endpointOpen",false},{"endpointOwned",true}};
}

#ifndef WSPRRYPI_ROUTE_SERVICE_TEST
Rp1GpclkRouteService &productionRp1GpclkRouteService() {
    static Rp1GpclkRouteService client([](const std::string &action) -> std::string {
#if defined(__linux__) && WSPRRYPI_BACKEND_RP1_GPCLK
        if (!std::getenv("WSPRRYPI_DISABLE_HARDWARE_ACCESS")) {
            if (action == "status" && ::access("/usr/sbin/rp1-route", F_OK) != 0 && errno == ENOENT &&
                ::access("/dev/rp1-route-admin", F_OK) != 0 && errno == ENOENT)
                throw std::system_error(std::make_error_code(std::errc::no_such_file_or_directory));
            return runRp1ProviderProcess({"/usr/sbin/rp1-route", action}, std::chrono::seconds(15));
        }
#else
        (void)action;
#endif
        throw std::runtime_error("RP1 driver access is unavailable.");
    });
    return client;
}
#endif
}
