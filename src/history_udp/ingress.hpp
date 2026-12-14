// SPDX-License-Identifier: MIT
#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <string_view>

namespace wsprrypi::history_udp {

inline constexpr auto ingress_directory = "/run/wsprrypi-history-ingress";
inline constexpr auto ingress_socket = "/run/wsprrypi-history-ingress/receive.sock";

struct PacketRoute {
    std::uint32_t ifindex = 0;
    std::array<unsigned char, 4> source{}, destination{};
    std::uint16_t source_port = 0, destination_port = 0;
};

class IngressClient {
public:
    explicit IngressClient(const char* socket_path = ingress_socket) : socket_path_(socket_path) {}
    ~IngressClient();
    IngressClient(const IngressClient&) = delete;
    IngressClient& operator=(const IngressClient&) = delete;
    void submit(const PacketRoute&, std::string_view, std::uint64_t now_ns);
    struct Reply { PacketRoute route; std::string bytes; };
    std::optional<Reply> reply(std::uint64_t now_ns);
    void reset();
private:
    const char* socket_path_;
    PacketRoute route_;
    std::uint64_t deadline_ = 0;
    int fd_ = -1;
};

} // namespace wsprrypi::history_udp
