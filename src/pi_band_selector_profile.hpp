// SPDX-License-Identifier: MIT
#pragma once

#include "Band-Lookup/include/amateur_band_catalog.hpp"
#include "WSPR-Transmitter/src/usb_adapter_identity.hpp"
#include "json.hpp"

#include <array>
#include <cstdint>
#include <limits>
#include <optional>
#include <span>
#include <stdexcept>
#include <string>

namespace wsprrypi::pi_selector {
using Json = nlohmann::json;
enum class Route { Manual, Native, I2c };
enum class Mode { Simple, Binary };
enum class Board { Logic, Relay };
enum class Chip { Pcf8574, Pcf8574a };

struct Profile {
    Route route;
    Mode mode;
    Board board;
    Chip chip;
    std::optional<int> bus;
    std::string identity;
    std::optional<int> address, speed_hz;
    std::array<std::optional<int>, bands::catalog.size()> simple{}, binary{};
    int inversion_mask, release_ms, dwell_ms, settle_ms, lead_ms, tail_ms;
    std::optional<int> idle, intermediate;
    bool hold_between_jobs, confirmed;

    int preparation_ms() const { return release_ms + dwell_ms + settle_ms + lead_ms + 500; }
    std::uint8_t port_byte(std::uint8_t logical) const { return logical ^ inversion_mask; }

    // The caller supplies only RF-on event frequencies from the realized plan.
    // An empty list denotes an RF-off-only timeline.
    std::optional<std::uint8_t> resolve(std::span<const double> frequencies) const {
        std::optional<std::uint8_t> pattern;
        for (auto hz : frequencies) {
            const auto index = bands::find_index(hz);
            if (!index) throw std::invalid_argument("No selector band covers the realized RF frequency.");
            const auto assignment = (mode == Mode::Simple ? simple : binary)[*index];
            if (!assignment) throw std::invalid_argument("Assign the RF band before transmitting.");
            const auto value = mode == Mode::Simple ? 1U << *assignment : unsigned(*assignment);
            if (pattern && *pattern != value)
                throw std::invalid_argument("The job requires different band selector patterns.");
            pattern = static_cast<std::uint8_t>(value);
        }
        return pattern;
    }
};

inline void require(bool condition, const std::string &message) {
    if (!condition) throw std::invalid_argument(message);
}
inline void fields(const Json &value, std::initializer_list<const char *> names) {
    require(value.is_object() && value.size() == names.size(), "Unexpected band selector fields.");
    for (const auto *name : names)
        require(value.contains(name), std::string("Missing band selector field: ") + name);
}
inline int integer(const Json &value, int low, int high, const char *name) {
    // Check the unsigned domain before narrowing. A large unsigned integer
    // cannot be represented by int64_t.
    bool valid = false;
    if (value.is_number_unsigned())
        valid = value.get<std::uint64_t>() <= static_cast<std::uint64_t>(high) &&
            (low <= 0 || value.get<std::uint64_t>() >= static_cast<std::uint64_t>(low));
    else if (value.is_number_integer()) {
        const auto n = value.get<std::int64_t>();
        valid = n >= low && n <= high;
    }
    require(valid, std::string("Invalid band selector integer: ") + name);
    return value.get<int>();
}
inline std::optional<int> optional_integer(const Json &value, int low, int high, const char *name) {
    if (value.is_null()) return std::nullopt;
    return integer(value, low, high, name);
}
inline std::string choice(const Json &value, std::initializer_list<const char *> choices, const char *name) {
    for (auto token : choices) if (value == token) return token;
    throw std::invalid_argument(std::string("Unsupported band selector ") + name);
}
inline Json confirmation_for(const Json &profile, const Json &ptt) {
    fields(ptt, {"enabled", "pin", "active_high"});
    require(ptt.at("enabled").is_boolean() && ptt.at("active_high").is_boolean(), "Invalid Amp Control flags.");
    integer(ptt.at("pin"), ptt.at("enabled").get<bool>() ? 0 : -1, 27, "Amp Pin");
    Json binding = {{"ptt", ptt}};
    for (auto key : {"board","chip","mapping","adapter","address","speed","inversion_mask","idle",
                     "intermediate","release_ms","dwell_ms","settle_ms","lead_ms","tail_ms"})
        binding[key] = profile.at(key);
    return binding;
}
inline Json saved_ptt(const Json &configuration) {
    const auto &operation = configuration.at("Operation");
    return {{"enabled", operation.at("Use Amp")}, {"pin", operation.at("Amp Pin")},
            {"active_high", operation.at("Amp Pin Active High")}};
}

inline Profile decode(const Json &v, const Json &ptt) {
    fields(v, {"route","mode","board","chip","mapping","adapter","address","speed","simple","binary",
               "inversion_mask","idle","intermediate","between_jobs","release_ms","dwell_ms","settle_ms",
               "lead_ms","tail_ms","confirmation"});
    Profile p{};
    const auto route = choice(v.at("route"), {"manual","native","i2c"}, "route");
    p.route = route == "i2c" ? Route::I2c : route == "native" ? Route::Native : Route::Manual;
    p.mode = choice(v.at("mode"), {"simple","binary"}, "mode") == "simple" ? Mode::Simple : Mode::Binary;
    p.board = choice(v.at("board"), {"logic","relay"}, "board") == "logic" ? Board::Logic : Board::Relay;
    p.chip = choice(v.at("chip"), {"pcf8574","pcf8574a"}, "chip") == "pcf8574" ? Chip::Pcf8574 : Chip::Pcf8574a;
    choice(v.at("mapping"), {"identity"}, "channel mapping");
    const auto &adapter = v.at("adapter");
    if (!adapter.is_null()) {
        if (adapter.contains("bus")) {
            fields(adapter, {"bus"});
            p.bus = integer(adapter.at("bus"), 0, std::numeric_limits<int>::max(), "bus");
        } else {
            fields(adapter, {"identity"});
            require(adapter.at("identity").is_string(), "Invalid I²C adapter identity.");
            p.identity = adapter.at("identity").get<std::string>();
            require(!p.identity.empty() && usb_adapter_identity::valid(p.identity), "Invalid I²C adapter identity.");
        }
    }
    const int base = p.chip == Chip::Pcf8574 ? 0x20 : 0x38;
    p.address = optional_integer(v.at("address"), base, base + 7, "address");
    const auto &speed = v.at("speed");
    if (!speed.is_null()) {
        fields(speed, {"source","adapter","hz"});
        require(speed.at("source") == "declared" && !adapter.is_null() && speed.at("adapter").dump() == adapter.dump(),
                "Declare the bus speed for the selected adapter.");
        p.speed_hz = integer(speed.at("hz"), 1, 100000, "bus speed in Hz");
    }
    for (const auto *key : {"simple", "binary"}) {
        const auto &map = v.at(key);
        require(map.is_object() && map.size() == bands::catalog.size(), "Invalid selector band map.");
        const bool simple = std::string_view(key) == "simple";
        for (std::size_t i = 0; i < bands::catalog.size(); ++i) {
            const auto name = std::string(bands::catalog[i].canonical_name);
            require(map.contains(name), "Missing selector assignment for " + name);
            (simple ? p.simple : p.binary)[i] = optional_integer(map.at(name), 0, simple ? 7 : 255, key);
        }
    }
    p.inversion_mask = integer(v.at("inversion_mask"), 0, 255, "inversion_mask");
    p.idle = optional_integer(v.at("idle"), 0, 255, "idle");
    p.intermediate = optional_integer(v.at("intermediate"), 0, 255, "intermediate");
    p.hold_between_jobs = choice(v.at("between_jobs"), {"hold","idle"}, "between-job policy") == "hold";
    p.release_ms = integer(v.at("release_ms"), 0, 1000, "release_ms");
    p.dwell_ms = integer(v.at("dwell_ms"), 0, 1000, "dwell_ms");
    p.settle_ms = integer(v.at("settle_ms"), 0, 1000, "settle_ms");
    p.lead_ms = integer(v.at("lead_ms"), 0, 1000, "lead_ms");
    p.tail_ms = integer(v.at("tail_ms"), 0, 1000, "tail_ms");
    require(p.intermediate || !p.dwell_ms, "Set intermediate dwell to zero when the step is disabled.");
    require(p.preparation_ms() <= 2000, "Release, intermediate dwell, settling, and lead exceed 1500 ms.");
    p.confirmed = !v.at("confirmation").is_null();
    if (p.confirmed)
        require(v.at("confirmation").dump() == confirmation_for(v, ptt).dump(), "Reconfirm idle and timing for this circuit.");
    if (p.route == Route::I2c)
        require(!adapter.is_null() && p.address && p.speed_hz && p.idle && p.confirmed,
                "Select an adapter, address, bus speed, and idle pattern, then confirm idle and timing.");
    return p;
}
inline Json draft() {
    Json assignments = Json::object();
    for (const auto &band : bands::catalog) assignments[std::string(band.canonical_name)] = nullptr;
    return {{"route","manual"},{"mode","simple"},{"board","logic"},{"chip","pcf8574"},{"mapping","identity"},
            {"adapter",nullptr},{"address",nullptr},{"speed",nullptr},{"simple",assignments},{"binary",assignments},
            {"inversion_mask",0},{"idle",nullptr},{"intermediate",nullptr},{"between_jobs","idle"},
            {"release_ms",50},{"dwell_ms",0},{"settle_ms",50},{"lead_ms",200},{"tail_ms",200},{"confirmation",nullptr}};
}
} // namespace wsprrypi::pi_selector
