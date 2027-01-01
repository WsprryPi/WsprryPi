/**
 * @file web_server_admin_routes.cpp
 * @brief Registers privileged network administration endpoints.
 */

#include "firmware_mutation.hpp"
#include "web_server_routes.hpp"

#include "httplib.hpp"
#include "web_server_admin_http.hpp"

namespace web_server_routes
{
void register_privileged_admin(
    httplib::Server &server,
    PrivilegedNetworkAdmin &privileged_network_admin)
{
    server.Get(
        "/api/network-safety",
        [&privileged_network_admin](
            const httplib::Request &, httplib::Response &response)
        {
            write_route_response(
                response,
                build_network_safety_status(privileged_network_admin),
                CorsHeaderSetter{});
        });

    server.Post(
        "/api/network-safety",
        [&privileged_network_admin](
            const httplib::Request &request, httplib::Response &response)
        {
            const wsprrypi::FirmwareMutation mutation(runtime_firmware_busy);
            write_route_response(
                response,
                apply_network_safety(
                    request.body, privileged_network_admin),
                CorsHeaderSetter{});
        });
}
} // namespace web_server_routes
