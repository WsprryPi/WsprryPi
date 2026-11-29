// SPDX-License-Identifier: MIT
#pragma once

#include <memory>
#include <optional>
#include <string>
#include <string_view>

namespace wsprrypi::history_udp {

class Receipts;
class Server {
public:
    explicit Server(std::string pi);
    ~Server();
    Server(const Server&) = delete;
    Server& operator=(const Server&) = delete;
    void stop();
    std::string observe(std::optional<std::string_view>);
private:
    class Impl;
    std::unique_ptr<Impl> impl_;
};

std::optional<int> command(int argc, char* argv[]);

} // namespace wsprrypi::history_udp
