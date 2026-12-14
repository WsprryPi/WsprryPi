// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#pragma once
#include "device_connection.hpp"
#include "device_management/network_http.hpp"
#include "WSPR-Transmitter/src/transmission_backend.hpp"
#include <chrono>
#include <functional>
#include <optional>
std::string management_configuration_error();
bool runtime_firmware_busy() noexcept;
std::string runtime_json();
wsprrypi::PicoHttpResponse runtime_management(const std::string &, const std::string &,
    const std::string &, const std::string &, const std::string & = {});
wsprrypi::PicoHttpResponse runtime_firmware(const std::string &, const std::string &);
nlohmann::json runtime_safe_probe(const std::function<nlohmann::json()> &);
bool management_reservation_clear() noexcept;
