// SPDX-License-Identifier: MIT
#pragma once
#include "json.hpp"
#include "device_connection.hpp"
#include <filesystem>

namespace wsprrypi {
// Metadata only: enumeration never opens a tty or changes configuration.
// Discover the dedicated Pico management interface.
nlohmann::json pico_management_usb_discovery(
    const std::filesystem::path &sysfs_root = "/sys",
    const std::filesystem::path &dev_root = "/dev");
// Resolve a fresh observation and reject changed or disconnected endpoints.
void validate_discovered_usb(const nlohmann::json &snapshot,
                             const std::string &id, const DeviceConnectionSettings &);
} // namespace wsprrypi
