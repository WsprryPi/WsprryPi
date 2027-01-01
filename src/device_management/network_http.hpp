// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#pragma once
#include "tls.hpp"
#include "json.hpp"
#include "device_connection.hpp"
#include <string>
namespace wsprrypi {
// Local transport evidence only. A peer's HTTP status or JSON error must
// never authorize a second request.
enum class HttpLoss { None, BeforeSend, AwaitingReply };
// Local observations only. Never serialize these with a controller reply.
struct HttpTrace {
  const char *stage{"none"}; // fixed local labels, never peer strings
  std::size_t sent{}, received{}, expected{};
  unsigned wire_status{};
  int socket_error{};
  std::uint64_t elapsed_ms{}, budget_ms{};
};
struct PicoHttpResponse {
  unsigned status{503};
  std::string body{R"({"error":{"code":"network_unavailable"}})"}, etag;
  std::string media_type{"application/json"};
  HttpLoss loss{HttpLoss::None};
  HttpTrace trace{};
};
PicoHttpResponse json_http_exchange(byte_stream::ByteStream&, TlsStream::Clock,
    const std::string& request, std::uint64_t deadline, bool mutation, bool consumer = false);
// One bounded request, already authorized/serialized by the application owner.
// Only standalone management resources; never forwards browser job operations.
PicoHttpResponse pico_http_request(TlsStream &, const TlsSelection &,
    std::shared_ptr<TlsCredentials>, TlsStream::Clock,
    const std::string &resource, const std::string &method,
    const std::string &body = {}, const std::string &revision = {},
    std::optional<std::uint64_t> operation_deadline = {});
} // namespace wsprrypi
