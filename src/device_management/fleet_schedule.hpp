// SPDX-License-Identifier: MIT
#pragma once
#include "json.hpp"
#include "WSPR-Transmitter/src/transmission_request.hpp"
#include <cstdint>
namespace wsprrypi {
// Explicit per-output schedule, independent of the host's local configuration.
TransmissionRequest fleet_request(const nlohmann::json& schedule);
void validate_fleet_schedule(const nlohmann::json& schedule);
}
