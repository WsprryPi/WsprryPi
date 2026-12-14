// SPDX-License-Identifier: MIT
#pragma once

#ifdef __linux__
#include "history_observation_protocol.hpp"
#include <memory>
#include <stdexcept>
#include <string>

namespace wsprrypi::history {
inline constexpr auto observation_directory = "wsprrypi-observation";
inline constexpr auto observation_socket = "producer.sock";

class StartupError final : public std::runtime_error {
public:
    explicit StartupError(const char *reason) : std::runtime_error(reason) {}
};

// Nondefault roots are for typed, disposable process fixtures. The application
// always uses the compiled paths, independently of its control/runtime options.
struct ObservationPaths {
    std::string run = "/run";
    std::string accounts = "/etc";
};

class ObservationServer {
public:
    explicit ObservationServer(Store &, const ObservationPaths & = {}, wire::PicoReader = {});
    ~ObservationServer();
    ObservationServer(const ObservationServer &) = delete;
    ObservationServer &operator=(const ObservationServer &) = delete;
    void stop() noexcept;
private:
    class Impl;
    std::unique_ptr<Impl> impl_;
};
}
#endif
