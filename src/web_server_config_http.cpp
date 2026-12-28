/**
 * @file web_server_config_http.cpp
 * @brief Builds configuration and control responses without HTTP transport templates.
 */

#include "web_server_config_http.hpp"

#include "version.hpp"
#include "backend_capabilities.hpp"
#if defined(__linux__) && WSPRRYPI_BACKEND_RP1_GPCLK
#include "rp1_gpclk_route_service.hpp"
#include "rp1_output_status.hpp"
#include <sys/utsname.h>
#include <cstdlib>
#endif
#include "config_handler.hpp"
#include "config_handler_serialization.hpp"
#include "json.hpp"
#include "logging.hpp"
#include "scheduling.hpp"

#include <charconv>
#include <string>

namespace web_server_routes
{
const char *recovery_onboard_output() {
    const int generation = pi_saved_settings_generation();
    if (generation == 5) {
        if (!pi_settings_use_rp1_gpio()) return "rp1-unsupported";
        if (rp1_route_transaction_inhibited_state()) return "rp1-inhibited";
        return "rp1-unconfirmed";
    }
    if (generation >= 1 && generation <= 4 && transmit_backend_is_compiled(TransmitBackendKind::GPIO))
        return "gpio";
    return generation < 1 ? "unknown" : "unsupported";
}

const char *local_rp1_driver_status() {
#if defined(__linux__) && WSPRRYPI_BACKEND_RP1_GPCLK
    // Simulation can retain a Pi 5 settings identity without access to hardware.
    if (std::getenv("WSPRRYPI_DISABLE_HARDWARE_ACCESS") || !operator_exposes_rp1_gpio()) return "unknown";
    struct utsname host{};
    if (::uname(&host) != 0) return "unknown";
    using wsprrypi::Rp1Modules;
    Rp1Modules modules;
    wsprrypi::rp1_module_error("/", host.release, modules);
    switch (modules) {
    case Rp1Modules::missing: return "missing";
    case Rp1Modules::restart: return "restart";
    case Rp1Modules::incomplete: return "incomplete";
    case Rp1Modules::inhibited: return "inhibited";
    case Rp1Modules::live: {
        if (rp1_route_transaction_inhibited_state()) return "inhibited";
        // Leave scheduled output and Test Tone alone. Never hold settings or
        // tone locks while waiting for the provider subprocess.
        {
            std::unique_lock tone(test_tone_lifecycle_mutex(), std::try_to_lock);
            std::unique_lock settings(config_update_mutex(), std::try_to_lock);
            if (!tone || !settings || !rp1_gpclk_application_idle_state().complete()) return "busy";
        }
        const auto status = wsprrypi::productionRp1GpclkRouteService().driverStatus();
        return rp1_route_transaction_inhibited_state() ? "inhibited" : status;
    }
    default: break;
    }
#endif
    return "unknown";
}

RouteResponse build_config_response()
{
    return {200, get_public_config_json().dump(4), "application/json", true};
}

RouteResponse build_si5351_addresses_response(const std::string &i2c_bus,
    const std::string &adapter_identity, const std::string &address)
{
    int bus = -1;
    const auto parsed = std::from_chars(
        i2c_bus.data(), i2c_bus.data() + i2c_bus.size(), bus);
    if (i2c_bus.empty() || parsed.ec != std::errc{} ||
        parsed.ptr != i2c_bus.data() + i2c_bus.size() || bus < 0)
    {
        const nlohmann::json body = {
            {"error", "invalid_i2c_bus"},
            {"message", "I2C bus must be a non-negative integer."}};
        return {400, body.dump(4), "application/json", true};
    }

    int reference_hz;
    {
        std::lock_guard lock(config_update_mutex());
        reference_hz = config.si5351_reference_hz;
    }
    int selected = -1;
    if (!adapter_identity.empty()) {
        const auto parsed_address = std::from_chars(address.data(), address.data() + address.size(), selected);
        if (parsed_address.ec != std::errc{} || parsed_address.ptr != address.data() + address.size() || selected < 0x60 || selected > 0x6f)
            return {400, "Invalid Si5351 address.", "text/plain", true};
    }
    const auto inventory = discover_si5351_addresses(bus, reference_hz, selected, adapter_identity);
    auto addresses = nlohmann::json::array();
    for (const int address : inventory.addresses)
        addresses.push_back(
            config_handler_serialization::config_serialization_si5351_i2c_address(address));
    const nlohmann::json body = {
        {"I2C Bus", inventory.i2c_bus},
        {"Adapter Identity", adapter_identity},
#ifdef WSPRRYPI_SI5351_TRANSPORT
        {"Transport", WSPRRYPI_SI5351_TRANSPORT},
#else
        {"Transport", "unavailable"},
#endif
        {"Addresses", addresses},
        {"Discovery Error", inventory.error}};
    return {200, body.dump(4), "application/json", true};
}

RouteResponse apply_config_update(const std::string &request_body)
{
    try
    {
        nlohmann::json request = nlohmann::json::parse(request_body);
        patch_all_from_web(request);
        return {200, "Ok", "text/plain", false};
    }
    catch (const nlohmann::json::parse_error &error)
    {
        llog.logE(WARN, "Error parsing JSON: ", std::string(error.what()));
        const nlohmann::json body = {
            {"error", "invalid_json"}, {"message", error.what()}};
        return {400, body.dump(4), "application/json", false};
    }
    catch (const ConfigValidationError &error)
    {
        llog.logE(
            WARN, "Configuration update rejected: ",
            std::string(error.what()));
        nlohmann::json body = error.details();
        if (!body.is_object())
            body = nlohmann::json::object();
        body["error"] = "invalid_config";
        body["message"] = error.what();
        return {400, body.dump(4), "application/json", false};
    }
    catch (const std::exception &error)
    {
        llog.logE(
            WARN, "Configuration update rejected: ",
            std::string(error.what()));
        const nlohmann::json body = {
            {"error", "invalid_config"}, {"message", error.what()}};
        return {400, body.dump(4), "application/json", false};
    }
}

RouteResponse apply_config_repair(const std::string &request_body)
{
    try
    {
        const nlohmann::json request = nlohmann::json::parse(request_body);
        if (!request.contains("verb") || !request["verb"].is_string())
        {
            const nlohmann::json body = {
                {"error", "invalid_request"},
                {"message", "Missing or invalid 'verb'."}};
            return {400, body.dump(4), "application/json", true};
        }

        const std::string verb = request["verb"].get<std::string>();
        if (verb == "repair")
            repair_from_web(true);
        else if (verb == "restore")
            repair_from_web(false);
        else
        {
            const nlohmann::json body = {
                {"error", "invalid_verb"},
                {"message", "Verb must be 'repair' or 'restore'."}};
            return {400, body.dump(4), "application/json", true};
        }

        const nlohmann::json body = {
            {"status", "ok"},
            {"message", "Configuration operation completed."}};
        return {200, body.dump(4), "application/json", true};
    }
    catch (const nlohmann::json::parse_error &error)
    {
        llog.logE(WARN, "Error parsing JSON: ", std::string(error.what()));
        const nlohmann::json body = {
            {"error", "invalid_json"}, {"message", error.what()}};
        return {400, body.dump(4), "application/json", true};
    }
}

RouteResponse stop_transmission(const std::string &request_body)
{
    if (request_body.empty())
    {
        const nlohmann::json body = {
            {"error", "invalid_request"},
            {"message", "Request body must explicitly contain {\"command\":\"stop\"}."}};
        return {400, body.dump(4), "application/json", true};
    }

    try
    {
        const nlohmann::json request = nlohmann::json::parse(request_body);
        if (!request.contains("command") ||
            !request["command"].is_string() ||
            request["command"].get<std::string>() != "stop")
        {
            const nlohmann::json body = {
                {"error", "invalid_request"},
                {"message", "Request body must explicitly contain {\"command\":\"stop\"}."}};
            return {400, body.dump(4), "application/json", true};
        }

        const StopTransmissionResult stop_result =
            stop_transmission_by_user_request();
        const bool succeeded = stop_result.transmit_disabled;
        const nlohmann::json body = {
            {"command", "stop"},
            {"status", succeeded ? "ok" : "error"},
            {"transmission_active", stop_result.transmission_active},
            {"stop_performed", stop_result.stop_performed},
            {"transmit_disabled", stop_result.transmit_disabled},
            {"persisted", stop_result.persisted},
            {"message", stop_result.message}};
        return {succeeded ? 200 : 500, body.dump(4), "application/json", true};
    }
    catch (const nlohmann::json::parse_error &error)
    {
        const nlohmann::json body = {
            {"error", "invalid_json"}, {"message", error.what()}};
        return {400, body.dump(4), "application/json", true};
    }
}
} // namespace web_server_routes
