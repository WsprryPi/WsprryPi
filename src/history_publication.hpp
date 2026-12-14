// SPDX-License-Identifier: MIT
#pragma once

#include <cstdint>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace wsprrypi::history {

struct NativeBounds {
    std::uint64_t head{}, floor{}, loss{};
    bool uncertain{};
};

struct NativePublication {
    std::uint64_t generation{};
    bool terminal{};
    int source{}, cleanup{};
    std::string payload;
};

struct NativeReplay {
    NativeBounds window;
    std::vector<std::string> records;
};

// Calls are confined to startup, the publisher, and the read-only socket worker.
class NativeJournal {
public:
    virtual ~NativeJournal() = default;
    virtual std::string_view incarnation() const noexcept = 0;
    virtual NativeBounds open_session(std::string_view process) = 0;
    virtual void close_session(std::string_view process) = 0;
    virtual void publish(std::string_view process, std::uint64_t previous,
                         std::span<const NativePublication>, std::uint64_t loss, bool uncertain) = 0;
    virtual NativeReplay replay(std::optional<std::uint64_t> after) = 0;
    virtual std::optional<NativePublication> terminal_for(std::string_view process, std::uint64_t generation) = 0;
    virtual bool maintain() = 0;
};

} // namespace wsprrypi::history
