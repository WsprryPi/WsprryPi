// SPDX-License-Identifier: MIT
#pragma once
#include "ByteStream/include/byte_stream/transport.hpp"
#include "native_socket.hpp"
#include <chrono>
#include <functional>
#include <memory>
#include <string>
namespace wsprrypi {
struct PiPairEndpoint {std::string host;unsigned port{31418};};
// One admitted worker's pinned private connection. The owner reserves its
// shared connection/mutation slot before opening. TLS and public bootstrap
// are separate callers; this helper never chooses between them or retries.
class PiPairSocket final:public byte_stream::ByteStream {
public:
    enum class Access {PrivateLan,LoopbackTest};
    using Time=std::chrono::steady_clock::time_point;
    static std::unique_ptr<PiPairSocket> open(const PiPairEndpoint &,Access,Time whole_deadline,std::function<bool()> cancelled);
    ~PiPairSocket() override;
    PiPairSocket(const PiPairSocket &)=delete;
    const std::string &address() const noexcept{return address_;}
    native_socket::Handle release_fd() noexcept;
    byte_stream::IoResult read(std::span<std::uint8_t>) override;
    byte_stream::IoResult write(std::span<const std::uint8_t>) override;
    void close() noexcept override;
private:
    PiPairSocket(native_socket::Handle,std::string,Time,std::function<bool()>);
    bool live() const;
    native_socket::Handle fd_;
    std::string address_;
    Time deadline_;
    std::function<bool()> cancelled_;
};
} // namespace wsprrypi
