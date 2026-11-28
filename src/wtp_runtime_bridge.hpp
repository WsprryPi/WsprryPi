// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#pragma once
#include "wtp_settings.hpp"
#include "wtp_integration/network_http.hpp"
#include "WSPR-Transmitter/src/transmission_backend.hpp"
#include <chrono>
#include <functional>
#include <optional>
std::string management_configuration_error();
bool wtp_runtime_firmware_busy() noexcept;
std::string wtp_runtime_json();
wsprrypi::PicoHttpResponse wtp_runtime_management(const std::string &, const std::string &,
    const std::string &, const std::string &, const std::string & = {});
wsprrypi::PicoHttpResponse wtp_runtime_firmware(const std::string &, const std::string &);
nlohmann::json wtp_runtime_safe_probe(const std::function<nlohmann::json()> &);
bool management_reservation_clear() noexcept;
