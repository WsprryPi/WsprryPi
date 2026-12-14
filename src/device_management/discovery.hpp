// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#pragma once
#include "json.hpp"
#include <chrono>
#include <map>
#include <mutex>
#include <optional>
#include <string>
#include <vector>

namespace wsprrypi {
struct DeviceServiceKey {
  int interface_index{}, protocol{};
  std::string instance, domain;
  auto operator<=>(const DeviceServiceKey &) const = default;
};
struct DiscoveredDeviceService {
  DeviceServiceKey key;
  std::string id, target, binding, state{"resolving"}, reason;
  std::vector<std::string> txt;
  unsigned port{};
  std::uint64_t first_seen{}, last_seen{};
  std::uint64_t state_changed_ms{};
};

// TXT strings are length-delimited DNS-SD entries, without the length byte.
// This parser does no I/O and is also the injected test seam.
std::optional<std::string> dns_sd_binding(
    const std::vector<std::string> &entries);

class DeviceDiscovery {
public:
  void available(bool, std::string reason = {});
  void found(const DeviceServiceKey &, std::uint64_t now);
  void resolved(const DeviceServiceKey &, std::string target, unsigned port,
                const std::vector<std::string> &txt, std::uint64_t now);
  void failed(const DeviceServiceKey &, std::string reason, std::uint64_t now);
  void removed(const DeviceServiceKey &, std::uint64_t now);
  void restart(std::uint64_t now);
  nlohmann::json snapshot(std::uint64_t now) const;
  std::optional<DiscoveredDeviceService> candidate(const std::string &id,
                                      std::uint64_t now) const;
private:
  mutable std::mutex mutex_;
  std::map<DeviceServiceKey, DiscoveredDeviceService> records_;
  bool available_{};
  std::string reason_{"Avahi discovery is unavailable"};
  static constexpr std::size_t maximum = 64;
};
DeviceDiscovery &device_discovery();
// Starts the Linux Avahi browser once at backend startup. Snapshot reads never
// start a browser or connect to a peer. Other platforms report unavailable.
void start_device_discovery();
} // namespace wsprrypi
