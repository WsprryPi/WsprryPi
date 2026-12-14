// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#pragma once
#include "json.hpp"
#include "device_connection.hpp"
namespace wsprrypi {
// Explicit read-only HTTPS management identification; no execution session.
nlohmann::json probe_network_identity(const DeviceConnectionSettings &);
// Explicit interface-4 management identification. No clock or execution writes.
nlohmann::json probe_usb_identity(const DeviceConnectionSettings &);
}
