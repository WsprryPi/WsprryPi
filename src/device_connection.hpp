// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#pragma once
#include <algorithm>
#include "device_management/identity.hpp"
#include "host_references.hpp"
#include <cstdint>
#include <stdexcept>
#include <string>

inline constexpr std::uint64_t default_start_uncertainty_ns = 100'000'000ULL;

struct DeviceConnectionSettings {
  std::string path, usb_serial, device_id;
  int vendor_id{}, product_id{};
  // Retain stored profile data across upgrades. First-party submissions use
  // the peer's advertised ceiling; this historical value no longer gates UTC.
  std::uint64_t start_uncertainty_ns{default_start_uncertainty_ns};
  bool allow_frequency_adjustment{false};
  std::string transport{"usb"};
  std::string hostname{}, tls_identity{}, tls_ca{}, tls_certificate{}, tls_key{};
  int tcp_port{};
  bool operator==(const DeviceConnectionSettings &) const = default;
};
inline void validate_device_connection_settings(const DeviceConnectionSettings &s, bool selected) {
  const auto text = [](const std::string &v, std::size_t limit) {
    return v.size() <= limit &&
           std::none_of(v.begin(), v.end(),
                        [](unsigned char c) { return c < 32 || c == 127; });
  };
  if (!text(s.path, 512) || !text(s.usb_serial, 128) ||
      !text(s.device_id, 32) || s.vendor_id < 0 || s.vendor_id > 65535 ||
      s.product_id < 0 || s.product_id > 65535 || s.start_uncertainty_ns == 0 ||
      s.start_uncertainty_ns > 1000000000)
    throw std::runtime_error(
        "Invalid device endpoint or start uncertainty (1–1000000000 ns).");
  const auto name = [](const std::string &v) {
    return v.empty() || wsprrypi::canonical_network_identity(v).has_value();
  };
  if ((s.transport != "usb" && s.transport != "network" &&
       s.transport != "network_plain") ||
      !name(s.hostname) || (s.transport == "network" && !name(s.tls_identity)) ||
      !text(s.tls_ca, 512) || !text(s.tls_certificate, 512) || !text(s.tls_key, 512) ||
      s.tcp_port < 0 || s.tcp_port > 65535)
    throw std::runtime_error("Invalid device transport or network settings.");
  if (!selected)
    return;
  if (!((s.transport == "network_plain" || s.transport == "usb") && s.device_id.empty()) &&
      (s.device_id.size() != 32 ||
       !std::all_of(s.device_id.begin(), s.device_id.end(), [](char c) {
        return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
      }))) throw std::runtime_error("Pico requires a 32 lowercase hex device ID.");
  if (s.transport == "network" || s.transport == "network_plain") {
    if (s.hostname.empty() || !s.tcp_port ||
        (s.transport == "network" && (!wsprrypi::host_references::stored_file(s.tls_ca) ||
         !wsprrypi::host_references::stored_file(s.tls_certificate) || !wsprrypi::host_references::stored_file(s.tls_key))))
      throw std::runtime_error(s.transport == "network"
          ? "TLS Pico requires a hostname/IP, TCP port and absolute local CA, client certificate and private-key references."
          : "Plain LAN Pico requires a hostname/IP and TCP port.");
    return;
  }
  if (!wsprrypi::host_references::stored_usb(s.path) || s.usb_serial.empty() ||
      !s.vendor_id || !s.product_id || (!s.device_id.empty() && (s.device_id.size() != 32 ||
      !std::all_of(s.device_id.begin(), s.device_id.end(), [](char c) {
        return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
      }))))
    throw std::runtime_error(
        "Pico requires an explicit host USB interface, USB serial, nonzero "
        "VID/PID and an optional 32 lowercase hex device ID.");
}
inline void validate_native_device_connection_settings(const DeviceConnectionSettings &settings,bool selected){
    validate_device_connection_settings(settings,selected);
    if(!selected)return;
    using namespace wsprrypi::host_references;
    if(settings.transport=="usb"&&!native_usb(settings.path))
        throw std::runtime_error("Select the dedicated management device interface reported by this host.");
    if(settings.transport=="network"&&(!native_file(settings.tls_ca)||!native_file(settings.tls_certificate)||!native_file(settings.tls_key)))
        throw std::runtime_error("TLS credentials require absolute file references on this host.");
}
