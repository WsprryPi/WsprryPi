// SPDX-License-Identifier: MIT
#pragma once

#include <memory>
#include <functional>
#include "history_udp/receipts.hpp"
#include <optional>
#include <string>
#include <string_view>

namespace wsprrypi::history_udp {

class Receipts;
class Server {
public:
    explicit Server(std::string pi);
    Server(std::string pi, Receipts::Retention retention);
    ~Server();
    Server(const Server&) = delete;
    Server& operator=(const Server&) = delete;
    void stop();
    bool when_initialized(std::function<void(std::shared_ptr<Receipts>)>);
    std::string observe(std::optional<std::string_view>);
private:
    class Impl;
    std::unique_ptr<Impl> impl_;
};

std::optional<int> command(int argc, char* argv[]);

} // namespace wsprrypi::history_udp
