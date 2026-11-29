// SPDX-License-Identifier: MIT
#pragma once

#include "history_udp/wire.hpp"
#include <memory>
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
class Receipts {
public:
    enum class Open { Initialize, Existing };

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
    struct Close { void operator()(sqlite3*) const; };
    std::unique_ptr<sqlite3, Close> db_;
    std::mutex mutex_;
    std::string pi_, incarnation_, path_;
    bool held_ = false;

    bool checkpoint();
};

} // namespace wsprrypi::history_udp
