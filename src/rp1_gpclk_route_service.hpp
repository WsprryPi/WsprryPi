// SPDX-License-Identifier: MIT
#pragma once
#include "json.hpp"
#include <functional>
#include <mutex>
#include <string>

namespace wsprrypi {
class Rp1GpclkRouteService {
public:
    using Command = std::function<std::string(const std::string &)>;
    explicit Rp1GpclkRouteService(Command command) : command_(std::move(command)) {}
    const char *driverStatus() noexcept;
    bool start(int pin);
    // Called under the settings and tone locks, after output has stopped.
    void change(int old_pin, int new_pin, const std::function<void()> &save);
    nlohmann::json observe(int pin, bool ordinary_wspr);
private:
    nlohmann::json effect(const std::string &command);
    nlohmann::json run(const std::string &command);
    nlohmann::json select(int pin, const nlohmann::json &before);
    Command command_;
    std::mutex mutex_;
    std::uint64_t frame_ = 0;
};
Rp1GpclkRouteService &productionRp1GpclkRouteService();
}
