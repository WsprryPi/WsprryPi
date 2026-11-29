// SPDX-License-Identifier: MIT
#include "history_udp/ingress.hpp"

#include <algorithm>
#include <cerrno>
#include <cstring>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

namespace wsprrypi::history_udp {
namespace {

void put16(unsigned char* p, std::uint16_t n) {
    p[0] = static_cast<unsigned char>(n >> 8);
    p[1] = static_cast<unsigned char>(n);
}
bool root_peer(int fd) {
    ucred peer{};
    socklen_t bytes = sizeof(peer);
    return !getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &peer, &bytes) && bytes == sizeof(peer) &&
           peer.uid == 0;
}

} // namespace

IngressClient::~IngressClient() { reset(); }
void IngressClient::reset() {
    if (fd_ >= 0)
        close(fd_);
    fd_ = -1;
}

void IngressClient::submit(const PacketRoute& route, std::string_view datagram, std::uint64_t now) {
    if (fd_ >= 0 || datagram.empty() || datagram.size() > 480 || !route.ifindex ||
        !route.source_port || !route.destination_port)
        return;
    sockaddr_un local{};
    local.sun_family = AF_UNIX;
    if (std::strlen(socket_path_) >= sizeof(local.sun_path))
        return;
    std::strcpy(local.sun_path, socket_path_);
    fd_ = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (fd_ < 0)
        return;
    if (connect(fd_, reinterpret_cast<sockaddr*>(&local), sizeof(local)) || !root_peer(fd_)) {
        reset();
        return;
    }
    std::array<unsigned char, 502> payload{'P', 'H', 'I', '1'};
    for (unsigned i = 0; i < 4; ++i)
        payload[4 + i] = static_cast<unsigned char>(route.ifindex >> (8 * (3 - i)));
    std::copy(route.source.begin(), route.source.end(), payload.begin() + 8);
    std::copy(route.destination.begin(), route.destination.end(), payload.begin() + 12);
    put16(payload.data() + 16, route.source_port);
    put16(payload.data() + 18, route.destination_port);
    put16(payload.data() + 20, static_cast<std::uint16_t>(datagram.size()));
    std::copy(datagram.begin(), datagram.end(), payload.begin() + 22);
    const auto count = datagram.size() + 22;
    if (send(fd_, payload.data(), count, MSG_NOSIGNAL | MSG_DONTWAIT) != static_cast<ssize_t>(count)) {
        reset();
        return;
    }
    deadline_ = now + 1'000'000'000;
    route_ = route;
}

std::optional<IngressClient::Reply> IngressClient::reply(std::uint64_t now) {
    if (fd_ < 0)
        return {};
    if (now >= deadline_) {
        reset();
        return {};
    }
    std::array<char, 486> bytes{};
    const auto size = recv(fd_, bytes.data(), bytes.size(), MSG_TRUNC | MSG_DONTWAIT);
    if (size < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR))
        return {};
    reset();
    if (size < 6 || size > static_cast<ssize_t>(bytes.size()) ||
        std::string_view(bytes.data(), 4) != "PHR1")
        return {};
    const auto length = static_cast<unsigned>(static_cast<unsigned char>(bytes[4])) << 8 |
                        static_cast<unsigned char>(bytes[5]);
    if (!length || length > 480 || length != static_cast<unsigned>(size - 6))
        return {};
    return Reply{route_, std::string(bytes.data() + 6, length)};
}

} // namespace wsprrypi::history_udp
