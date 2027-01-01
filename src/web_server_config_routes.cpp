/**
 * @file web_server_config_routes.cpp
 * @brief Registers configuration HTTP routes.
 */

#include "firmware_mutation.hpp"
#include "web_server_routes.hpp"

#include "httplib.hpp"
#include "device_management/browser_api.hpp"
#include "config_handler.hpp"
#include "web_server_config_http.hpp"
#include "pi_managed_host_runtime.hpp"
#include "device_management/controller_contract.hpp"

#include <utility>

namespace web_server_routes
{
void write_route_response(
    httplib::Response &response,
    RouteResponse result,
    const CorsHeaderSetter &set_cors_headers)
{
    if (result.allow_cors)
        set_cors_headers(response);
    else
        response.headers.erase("Access-Control-Allow-Origin");
    response.status = result.status;
    response.set_content(std::move(result.body), result.content_type);
}

void register_config(
    httplib::Server &server,
    CorsHeaderSetter set_cors_headers)
{
    server.Options(
        R"(/(.*))",
        [set_cors_headers](
            const httplib::Request &, httplib::Response &response)
        {
            set_cors_headers(response);
            response.set_content("", "text/plain");
        });

    server.Get(
        "/",
        [set_cors_headers](
            const httplib::Request &, httplib::Response &response)
        {
            set_cors_headers(response);
            response.set_content(
                "Wsprry Pi webserver is running.", "text/plain");
        });

    server.Get(
        "/config",
        [set_cors_headers](
            const httplib::Request &, httplib::Response &response)
        {
            std::lock_guard lock(config_update_mutex());
            // Admission may have observed a ready host before its saved
            // history changed. Do not publish a stale ordinary snapshot or
            // disclose a protected draft through this read-only handler.
            if(wsprrypi::pi_managed_host_held()) {
                response.status=503;
                response.set_header("Cache-Control","no-store");
                response.set_content(wsprrypi::controller_target_error(503,"authority_pending").body,"application/json");
                return;
            }
            auto [config, revision] = get_public_config_snapshot();
            response.set_header("Cache-Control","no-store");
            response.set_header("ETag", revision);
            write_route_response(response, {200, config.dump(4), "application/json", false}, set_cors_headers);
        });

    server.Get(
        "/config/si5351-addresses",
        [set_cors_headers](
            const httplib::Request &request, httplib::Response &response)
        {
            const std::string bus = request.has_param("bus")
                ? request.get_param_value("bus")
                : std::string();
            write_route_response(
                response,
                build_si5351_addresses_response(bus,
                    request.get_param_value("identity"),
                    request.get_param_value("address")),
                set_cors_headers);
        });

#if !WSPRRYPI_CONTROLLER_ONLY
    const auto selector = [](const httplib::Request &request, httplib::Response &response) {
        response.set_header("Cache-Control","no-store");
        try {
            if (request.method == "POST") {
                if (request.body.size() > 32768) { response.status = 413; return; }
                const auto revision = persist_owned_band_selector(wsprrypi::strict_browser_json(request.body, 8));
                response.set_content(nlohmann::json{{"revision",revision}}.dump(),"application/json");
            } else {
                response.set_content(local_band_selector_settings().dump(),"application/json");
            }
        } catch (const std::exception &error) {
            const std::string message = error.what();
            response.status = message == "revision_conflict" ? 412 : (message == "pico_firmware_maintenance" || message == "output_busy" || message == "Disable transmissions to edit band selection.") ? 409 : 400;
            response.set_content(nlohmann::json{{"message",message == "output_busy" ? "Wait for local output and cleanup to finish." : message}}.dump(),"application/json");
        }
    };
    server.Get("/config/band-selector", selector);
    server.Post("/config/band-selector", selector);
#endif

    const auto handle_put_patch =
        [set_cors_headers](
            const httplib::Request &request, httplib::Response &response)
        {
            if (request.has_header("If-Match")) {
                if (request.get_header_value("If-Match").empty()) {
                    response.status = 428;
                    response.set_content(R"({"error":"revision_required"})", "application/json");
                    return;
                }
                try {
                    const auto revision = patch_all_from_web_revision(nlohmann::json::parse(request.body), request.get_header_value("If-Match"));
                    response.set_header("ETag", revision);
                    response.set_content("Ok", "text/plain");
                } catch (const wsprrypi::FirmwareMaintenance &) {
                    response.status = 409;
                    response.set_content(R"({"error":"pico_firmware_maintenance"})", "application/json");
                } catch (const std::exception &error) {
                    const bool conflict = std::string(error.what()) == "revision_conflict";
                    response.status = conflict ? 412 : 400;
                    response.set_content(nlohmann::json{{"error", conflict ? "revision_conflict" : "invalid_config"},
                        {"message", conflict ? "Settings changed elsewhere. Your draft is preserved; reload saved settings before retrying." : error.what()}}.dump(), "application/json");
                }
            } else write_route_response(response, apply_config_update(request.body), set_cors_headers);
        };
    server.Put("/config", handle_put_patch);
    server.Patch("/config", handle_put_patch);

    server.Post(
        "/config/repair",
        [set_cors_headers](
            const httplib::Request &request, httplib::Response &response)
        {
            write_route_response(
                response, apply_config_repair(request.body), set_cors_headers);
        });
}
} // namespace web_server_routes
