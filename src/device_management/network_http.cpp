// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#include "firmware_mutation.hpp"
#include "network_http.hpp"
#include "control_contract.hpp"
#include "json.hpp"
#include <array>
#include <charconv>
#include <chrono>
#include <map>
#include <thread>
namespace wsprrypi {
PicoHttpResponse json_http_exchange(byte_stream::ByteStream& stream, TlsStream::Clock clock,
    const std::string& request, std::uint64_t deadline, bool mutation, bool consumer) {
  std::size_t sent = 0;
  std::string response;
  HttpTrace trace;
  trace.stage = "admission";
  const auto observed = [&](PicoHttpResponse result) {
    if (consumer) {
      trace.sent = sent;
      trace.received = response.size();
      result.trace = trace;
    }
    return result;
  };
  const auto error = [&](unsigned status, const char *code) {
    return observed({status, nlohmann::json{{"error", {{"code", code}}}}.dump(), {}});
  };
  // Connection setup may have taken seconds. Once a TLS write has begun
  // (including WouldBlock) its outcome must follow normal transport rules.
  if (mutation && FirmwareMutation::blocked()) return error(409, "authority_pending");
  const auto interrupted = [&](const char *code) {
    auto failure = error(503, code);
    if (consumer) {
      if (!sent) failure.loss = HttpLoss::BeforeSend;
      else if (sent == request.size() && (response.empty() || response.starts_with("HTTP/1.1 200 ")))
        failure.loss = HttpLoss::AwaitingReply;
    }
    return failure;
  };
  while (clock() < deadline) {
    if (sent < request.size()) {
      auto result = stream.write(std::span(reinterpret_cast<const std::uint8_t *>(request.data() + sent), request.size() - sent));
      if (result.state == byte_stream::IoState::Progress) sent += result.count;
      else if (result.state != byte_stream::IoState::WouldBlock) {
        trace.stage = "send_failed";
        return interrupted("management_outcome_unknown");
      }
    }
    std::array<std::uint8_t, 4096> bytes{};
    auto result = stream.read(bytes);
    if (result.state == byte_stream::IoState::Progress) response.append(reinterpret_cast<const char *>(bytes.data()), result.count);
    trace.stage = "response_limit";
    if (response.size() > 36864) return error(502, "invalid_remote_response");
    const auto boundary = response.find("\r\n\r\n");
    if (boundary != std::string::npos) {
      trace.stage = "status_line";
      if (boundary < 13 || boundary > 4096 || !response.starts_with("HTTP/1.1 ") || response[12] != ' ')
        return error(502, "invalid_remote_response");
      unsigned status{};
      auto parsed = std::from_chars(response.data() + 9, response.data() + 12, status);
      if (parsed.ec != std::errc() || parsed.ptr != response.data() + 12 || status < 200 || status > 599)
        return error(502, "invalid_remote_response");
      trace.wire_status = status;
      trace.stage = "headers";
      std::map<std::string, std::string> headers;
      auto pos = response.find("\r\n") + 2;
      while (pos < boundary) {
        const auto end = response.find("\r\n", pos), colon = response.find(':', pos);
        if (colon >= end) return error(502, "invalid_remote_response");
        auto name = response.substr(pos, colon - pos);
        std::transform(name.begin(), name.end(), name.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
        auto value = response.substr(colon + 1, end - colon - 1);
        if (value.starts_with(' ')) value.erase(0, 1);
        if (!headers.emplace(name, value).second) return error(502, "invalid_remote_response");
        pos = end + 2;
      }
      trace.stage = "framing";
      std::size_t length{};
      const auto &size = headers["content-length"];
      auto number = std::from_chars(size.data(), size.data() + size.size(), length);
      if (size.empty() || number.ec != std::errc() || number.ptr != size.data() + size.size() ||
          length > 32768 || headers.contains("transfer-encoding") || (headers["content-type"] != "application/json" &&
           !(consumer && status == 200 && headers["content-type"] == "application/octet-stream")))
        return error(502, "invalid_remote_response");
      trace.expected = boundary + 4 + length;
      trace.stage = "excess_bytes";
      const auto received = response.size() - boundary - 4;
      if (received > length) return error(502, "invalid_remote_response");
      if (received == length) {
        trace.stage = "json";
        auto payload = response.substr(boundary + 4);
        if (headers["content-type"] == "application/json" && nlohmann::json::parse(payload, nullptr, false).is_discarded()) return error(502, "invalid_remote_response");
        // Consumer HTTP uses one connection per request. Pico releases the
        // transaction on TCP acknowledgement, before the next connection is
        // serviced. Wait for its FIN so a fast readback cannot race that ACK.
        // A missing FIN cannot invalidate an already complete response.
        if (consumer) {
          trace.stage = "tail_timeout";
          const auto until = std::min<std::uint64_t>(deadline, clock() + 1000);
          while (clock() < until) {
            const auto tail = stream.read(bytes);
            if (tail.state == byte_stream::IoState::Progress) {
              trace.stage = "trailing_bytes";
              return error(502, "invalid_remote_response");
            }
            if (tail.state != byte_stream::IoState::WouldBlock) {
              trace.stage = tail.state == byte_stream::IoState::Closed ? "complete" : "tail_failed";
              break;
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
          }
        }
        return observed({status, std::move(payload), headers["etag"], headers["content-type"]});
      }
    }
    if (result.state == byte_stream::IoState::Closed || result.state == byte_stream::IoState::Failed) {
      trace.stage = result.state == byte_stream::IoState::Closed ? "receive_eof" : "receive_failed";
      return interrupted(mutation ? "management_outcome_unknown" : "network_unavailable");
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(2));
  }
  trace.stage = "exchange_deadline";
  return interrupted(mutation ? "management_outcome_unknown" : "network_deadline");
}

PicoHttpResponse pico_http_request(TlsStream &stream, const TlsSelection &selection,
    std::shared_ptr<TlsCredentials> credentials, TlsStream::Clock clock,
    const std::string &resource, const std::string &method,
    const std::string &body, const std::string &revision, std::optional<std::uint64_t> operation_deadline) {
  const auto error = [](unsigned status, const char *code) {
    return PicoHttpResponse{status, nlohmann::json{{"error", {{"code", code}}}}.dump(), {}};
  };
  const bool mutation = method == "PUT" || method == "POST";
  const bool allowed = pi_management_route(resource, method);
  if (!allowed)
    return error(404, "not_found");
  if (body.size() > 32768 || revision.size() > 128 || revision.find_first_of("\r\n") != std::string::npos)
    return error(400, "invalid_request");
  if (method == "POST" && body.size() > 2048) return error(413, "body_too_large");
  if (method == "PUT" && (resource == "station" || resource == "hardware") && body.size() > 1024)
    return error(413,"body_too_large");
  if (mutation && resource != "pins/validate" && revision.empty()) return error(428, "revision_required");
  if (!stream.begin_open(selection, std::move(credentials), "http/1.1")) return error(503, "network_unavailable");
  struct Close { TlsStream &stream; ~Close() { stream.close(); } } close{stream};
  const auto deadline = std::min(clock() + 20000, operation_deadline.value_or(UINT64_MAX));
  while (stream.opening() && clock() < deadline) {
    stream.poll_open(); std::this_thread::sleep_for(std::chrono::milliseconds(2));
  }
  if (!stream.ready()) return error(503, "tls_authentication_or_connection_failed");
  // The successful handshake authenticated the canonical configured reference
  // identity. Resolution chooses only the TCP address, never HTTP authority.
  auto authority = stream.observation().authenticated_identity;
  if (authority.find(':') != std::string::npos) authority = '[' + authority + ']';
  if (selection.port != 443) authority += ':' + std::to_string(selection.port);
  std::string request = method + " /api/control/v1/" + resource + " HTTP/1.1\r\nHost: " + authority + "\r\n";
  if (mutation) request += "Origin: https://" + authority +
      "\r\nContent-Type: application/json\r\nX-WsprryPico-Request: 1\r\n" + (revision.empty() ? "" : "If-Match: " + revision + "\r\n") +
      "Content-Length: " + std::to_string(body.size()) + "\r\n";
  request += "\r\n" + body;
  return json_http_exchange(stream, clock, request, deadline, mutation);
}

} // namespace wsprrypi
