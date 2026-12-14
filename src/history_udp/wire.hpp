// SPDX-License-Identifier: MIT
#pragma once

#include "json.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <span>
#include <string>
#include <string_view>

namespace wsprrypi::history_udp {

using Json = nlohmann::json;
using Key = std::array<unsigned char, 32>;
inline constexpr std::string_view version = "wsprry-history-udp/1";
inline constexpr std::string_view prefix = "[\"wsprry-history-udp/1\",";
inline constexpr std::size_t datagram_limit = 480;
enum class Kind { Completion, Gap, Ack };

struct Record {
    Kind kind;
    std::string pico, pi, assignment, boot;
    std::uint64_t generation;
    std::uint32_t epoch;
    std::uint64_t sequence;
    Json body, completion;
    std::string unsigned_bytes, digest, tag;
};

std::optional<Record> decode(std::string_view bytes);
std::optional<Record> decode_stored(std::string_view bytes);
bool authenticate(const Record& record, std::span<const unsigned char, 32> key);
std::optional<std::string> acknowledgment(const Record& record, std::span<const unsigned char, 32> key);
std::string digest(std::string_view bytes);
bool id(std::string_view value);
const char* name(Kind kind);

} // namespace wsprrypi::history_udp
