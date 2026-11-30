// SPDX-License-Identifier: MIT
#pragma once

#include "history_udp/wire.hpp"
#include "history_publication.hpp"
#include <memory>
#include <functional>
#include <mutex>

struct sqlite3;

namespace wsprrypi::history_udp {

struct Route {
    std::uint32_t ifindex;
    std::array<unsigned char, 4> source, destination;
    std::uint16_t destination_port;
    bool operator==(const Route&) const = default;
};

struct Candidate {
    std::string pico, pi, assignment, operation;
    std::uint32_t epoch;
    Key key;
    Route route;
    std::string profile, ssid;
};

// One backend owns the store. The USB owner is responsible for verifying
// the physical commissioning proof before calling activate().
class Receipts final : public history::NativeJournal {
public:
    enum class Open { Initialize, Existing };

    struct ClockSample {
        std::string boot;
        std::int64_t realtime, elapsed;
        bool synchronized;
    };
    enum class Write { Migration, Publication, Expiry, AckFence, CleanStop, Retirement };
    enum class Phase { BeforeCommit, AfterCommit };
    struct Retention {
        std::function<ClockSample()> clock;
        bool enabled = false;
        std::int64_t ordinary_pages = 30720;
        std::function<void(Write, Phase)> observe_commit{};
        std::function<void()> observe_checkpoint{};
    };
    Receipts(const std::string& directory, std::string pi, std::string incarnation, Open mode, Retention);
    bool maintain() override;
    std::string_view incarnation() const noexcept override { return incarnation_; }
    history::NativeBounds open_session(std::string_view process) override;
    void close_session(std::string_view process) override;
    void publish(std::string_view process, std::uint64_t previous,
                 std::span<const history::NativePublication>, std::uint64_t loss, bool uncertain) override;
    history::NativeReplay replay(std::optional<std::uint64_t> after) override;
    std::optional<history::NativePublication> terminal_for(std::string_view process, std::uint64_t generation) override;

    Receipts(const std::string& directory, std::string pi, std::string incarnation, Open mode);
    ~Receipts();
    Receipts(const Receipts&) = delete;
    Receipts& operator=(const Receipts&) = delete;

    bool prepare(const Candidate&);
    std::optional<Candidate> pending(std::string_view pico);
    bool activate(const Candidate&, std::string_view boot, std::uint64_t generation);
    bool retire(std::string_view pico, std::string_view assignment, std::uint32_t epoch);
    struct Binding { std::string assignment; std::uint32_t epoch; };
    std::optional<Binding> binding(std::string_view pico);
    std::optional<std::string> receive(std::string_view bytes, const Route& route);
    std::string observation(std::optional<std::string_view> position);

private:
    struct Directory { int fd = -1; ~Directory(); };
    Directory directory_;
    struct Close { void operator()(sqlite3*) const; };
    std::unique_ptr<sqlite3, Close> db_;
    std::mutex mutex_;
    std::string pi_, incarnation_, path_;
    bool held_ = false;
    std::string retirement_intent_;

    Retention retention_;
    bool checkpoint(bool reserved = false);
    bool maintain_locked();
    bool ordinary_room();
};

} // namespace wsprrypi::history_udp
