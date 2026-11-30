// SPDX-License-Identifier: MIT
#pragma once

#include "history_udp/wire.hpp"
#include <cassert>
#include <openssl/hmac.h>

namespace wsprrypi::history_udp::fixture {
inline std::string signed_data(Json packet, const Key& key) {
    packet.erase(10);
    auto message = std::string("wsprry-history-udp/1 pico-to-pi");
    message.push_back('\0');
    message += packet.dump();
    Key mac{};
    unsigned count{};
    assert(HMAC(EVP_sha256(), key.data(), key.size(), reinterpret_cast<const unsigned char*>(message.data()),
                message.size(), mac.data(), &count) && count == mac.size());
    std::string tag;
    for (const auto byte : mac) {
        tag += "0123456789abcdef"[byte >> 4];
        tag += "0123456789abcdef"[byte & 15];
    }
    packet.push_back(tag);
    return packet.dump();
}
} // namespace wsprrypi::history_udp::fixture
