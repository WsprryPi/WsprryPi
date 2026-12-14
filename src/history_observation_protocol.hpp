// SPDX-License-Identifier: MIT
#pragma once
#include "history_observation.hpp"
#include <functional>
#include <string>
#include <string_view>

namespace wsprrypi::history::wire {
inline constexpr std::size_t header_bytes = 4, request_wire_bytes = 8 * 1024;
inline constexpr std::size_t record_json_bytes = 16 * 1024, response_wire_bytes = 128 * 1024;
inline constexpr std::size_t position_bytes = 4 * 1024;
inline constexpr unsigned json_depth = 16, deadline_ms = 5000;
using PicoReader = std::function<std::string(std::optional<std::string_view>)>;
struct Encoded {
    std::string payload;
    std::optional<Loss> replacement;
};
Encoded encode(const Record &, std::string_view process);
std::string conflict(std::string_view prior, std::uint64_t sequence, SourceOutcome, const Time &);
std::string dispatch(Store &, std::string_view, const PicoReader & = {});
std::string error(std::string_view);
}
