#include "privileged_network_policy.hpp"
#include "device_management/pi_pair_local_routes.hpp"
#include "device_management/control_contract.hpp"

#include <algorithm>
#include "device_management/native_socket.hpp"
#include <array>
#include <cctype>

namespace {

bool has_valid_path_syntax(std::string_view path) {
    return !path.empty() && path.front() == '/' &&
           path.find_first_of("?#\r\n") == std::string_view::npos;
}

bool is_support_bundle_path(std::string_view path) {
    constexpr std::string_view root = "/api/support-bundles";
    return path == root ||
           (path.size() > root.size() && path.substr(0, root.size()) == root &&
            path[root.size()] == '/');
}

bool is_usable_address_and_mask(const std::string &address, const std::string &netmask) {
    const auto is_contiguous_mask = [](const unsigned char *bytes, std::size_t size) {
        bool saw_zero = false;
        bool saw_one = false;
        for (std::size_t index = 0; index < size; ++index) {
            for (int bit = 7; bit >= 0; --bit) {
                const bool one = (bytes[index] & (1U << bit)) != 0;
                saw_one = saw_one || one;
                if (!one) saw_zero = true;
                if (one && saw_zero) return false;
            }
        }
        return saw_one;
    };

    in_addr address4{};
    in_addr mask4{};
    if (inet_pton(AF_INET, address.c_str(), &address4) == 1 &&
        inet_pton(AF_INET, netmask.c_str(), &mask4) == 1) {
        const auto host_address = ntohl(address4.s_addr);
        return host_address != INADDR_ANY &&
               (host_address & 0xf0000000U) != 0xe0000000U &&
               (host_address & 0xff000000U) != 0x7f000000U &&
               is_contiguous_mask(reinterpret_cast<const unsigned char *>(&mask4),
                                  sizeof(mask4));
    }

    in6_addr address6{};
    in6_addr mask6{};
    if (inet_pton(AF_INET6, address.c_str(), &address6) != 1 ||
        inet_pton(AF_INET6, netmask.c_str(), &mask6) != 1) {
        return false;
    }

    if (IN6_IS_ADDR_UNSPECIFIED(&address6) || IN6_IS_ADDR_MULTICAST(&address6) ||
        IN6_IS_ADDR_LOOPBACK(&address6)) {
        return false;
    }
    return is_contiguous_mask(mask6.s6_addr, sizeof(mask6.s6_addr));
}

std::string lower_ascii(std::string_view value) {
    std::string result(value);
    std::transform(result.begin(), result.end(), result.begin(),
                   [](unsigned char ch) { return static_cast<char>(std::tolower(ch)); });
    return result;
}

} // namespace

PrivilegedInterfaceKind classify_privileged_interface_link(
    const PrivilegedInterfaceLinkEvidence &evidence) noexcept {
    // Linux ARPHRD_ETHER is 1 for both ordinary Ethernet and Wi-Fi links.
    // Requiring a physical device prevents renamed software links from
    // becoming eligible merely because their names resemble Ethernet.
    if (!evidence.has_physical_device || evidence.link_type != 1U)
        return PrivilegedInterfaceKind::other;
    return evidence.wireless ? PrivilegedInterfaceKind::wifi
                             : PrivilegedInterfaceKind::ethernet;
}

PrivilegedOperationClass classify_privileged_http_operation(
    std::string_view method, std::string_view path) {
    if (!has_valid_path_syntax(path) || method.empty() ||
        std::any_of(method.begin(), method.end(), [](unsigned char ch) {
            return ch < 'A' || ch > 'Z';
        })) {
        return PrivilegedOperationClass::reject;
    }

    if (path.starts_with("/api/recovery/"))
        return method=="GET"||method=="HEAD"||method=="POST"
            ?PrivilegedOperationClass::protected_operation:PrivilegedOperationClass::reject;

    if (path.starts_with("/api/control/v1/")) {
        if((wsprrypi::local_pairing_read_path(path)&&method=="GET")||
            (wsprrypi::local_pairing_mutation_path(path)&&method=="POST"))
            return PrivilegedOperationClass::protected_operation;
        if((path=="/api/control/v1/host/readiness"&&method=="GET")||
            (path=="/api/control/v1/host/retirements"&&(method=="GET"||method=="POST"))||
            (path=="/api/control/v1/host/configuration-recovery"&&(method=="GET"||method=="PUT"||method=="POST")))
            return PrivilegedOperationClass::protected_operation;
        if((path=="/api/control/v1/targets"&&method=="GET")||
            (path=="/api/control/v1/host/management-session"&&method=="POST"))return PrivilegedOperationClass::protected_operation;
        constexpr std::string_view targets="/api/control/v1/targets/";
        if(path.starts_with(targets)) {
            auto relative=path.substr(targets.size());
            if(relative.size()<34||relative[32]!='/'||relative.substr(0,32).find_first_not_of("0123456789abcdef")!=std::string_view::npos)
                return PrivilegedOperationClass::reject;
            relative.remove_prefix(33);
            if((relative=="insights"&&(method=="GET"||method=="PUT"))||(relative=="insights-presence"&&method=="GET"))
                return PrivilegedOperationClass::protected_operation;
            if((method=="GET"&&(relative=="context"||relative=="settings"||relative=="status"||relative=="migration"))||
                (method=="PUT"&&relative=="settings")||(method=="POST"&&(relative=="stop"||relative=="enable"||relative=="disable"||relative=="migration"||relative=="migration/rollback")))
                return PrivilegedOperationClass::protected_operation;
            if(relative.starts_with("pico/")&&wsprrypi::controller_pico_route(relative.substr(5),method))
                return PrivilegedOperationClass::protected_operation;
            if(method=="GET"&&relative.starts_with("operations/")&&relative.size()==43&&
                relative.substr(11).find_first_not_of("0123456789abcdef")==std::string_view::npos)
                return PrivilegedOperationClass::protected_operation;
            return PrivilegedOperationClass::reject;
        }
        if(path=="/api/control/v1/host/udp-logging/installation" && method=="GET")return PrivilegedOperationClass::protected_operation;
        if (((path == "/api/control/v1/member/udp-logging/test/capabilities" || path == "/api/control/v1/host/udp-logging/test/capabilities") && method == "GET") ||
            ((path == "/api/control/v1/member/udp-logging/test" || path == "/api/control/v1/host/udp-logging/test") && method == "POST"))
            return PrivilegedOperationClass::protected_operation;
        if ((path == "/api/control/v1/host/logging" || path == "/api/control/v1/member/logging" || path == "/api/control/v1/member/udp-logging" || path == "/api/control/v1/member/udp-logging/capabilities" || path == "/api/control/v1/host/udp-logging" || path == "/api/control/v1/udp-logging/capabilities") &&
            (method == "GET" || method == "PUT"))
            return PrivilegedOperationClass::protected_operation;
        if (path == "/api/control/v1/member/firmware" && (method == "GET" || method == "POST"))
            return PrivilegedOperationClass::protected_operation;
        if (((method == "GET" || method == "PUT") &&
             (path == "/api/control/v1/member/wifi" || path == "/api/control/v1/member/hostname")) ||
            (method == "DELETE" && path == "/api/control/v1/member/wifi") ||
            (method == "GET" && path == "/api/control/v1/member/progress") ||
            (method == "POST" && (path == "/api/control/v1/member/restart" || path == "/api/control/v1/member/ap" ||
              path == "/api/control/v1/member/gpio-drive-progress" || path == "/api/control/v1/member/progress/update" || path == "/api/control/v1/member/progress/apply")))
            return PrivilegedOperationClass::protected_operation;
        if ((method == "GET" && (path == "/api/control/v1/member/gps" || path == "/api/control/v1/member/si5351" || path == "/api/control/v1/member/application" || path == "/api/control/v1/member/station" ||
              (path == "/api/control/v1/member/gpio-drive" || path == "/api/control/v1/member/amplifier-timing" || path == "/api/control/v1/member/filter-selector" || path == "/api/control/v1/member/gray-line") || path == "/api/control/v1/member/gpio-drive-progress" || path == "/api/control/v1/member/hardware" || path == "/api/control/v1/member/pins")) ||
            (method == "PUT" && (path == "/api/control/v1/member/station" || (path == "/api/control/v1/member/gpio-drive" || path == "/api/control/v1/member/amplifier-timing" || path == "/api/control/v1/member/filter-selector" || path == "/api/control/v1/member/gray-line") || path == "/api/control/v1/member/gpio-drive-progress" || path == "/api/control/v1/member/hardware")) ||
            (method == "POST" && path == "/api/control/v1/member/pins/validate"))
            return PrivilegedOperationClass::protected_operation;
        if ((path == "/api/control/v1/member/configuration" || path == "/api/control/v1/member/management") && (method == "GET" || method == "POST"))
            return PrivilegedOperationClass::protected_operation;
        if((path=="/api/control/v1/member/status" && method=="GET") ||
           (path=="/api/control/v1/member/schedules/stop" && (method=="GET"||method=="POST")))
            return PrivilegedOperationClass::protected_operation;
        if (method == "GET" && (path == "/api/control/v1/status" || path == "/api/control/v1/capabilities"))
            return PrivilegedOperationClass::read_only;
        // Remote management reads consume the sole TLS slot and host config
        // reveals local administrator-managed references: protect these too.
        if ((method == "GET" || method == "PUT") &&
            (path == "/api/control/v1/config" || path == "/api/control/v1/schedules" || path == "/api/control/v1/network" || path == "/api/control/v1/host/config"))
            return PrivilegedOperationClass::protected_operation;
        if ((method == "GET" && (path == "/api/control/v1/host/devices" ||
                                 path == "/api/control/v1/host/discovery" ||
                                 path == "/api/control/v1/host/fleet" ||
                                 path == "/api/control/v1/host/fleet/operations" ||
                                 path == "/api/control/v1/host/fleet/actions" ||
                                 path == "/api/control/v1/host/local-output")) ||
            (method == "POST" && (path == "/api/control/v1/host/devices" ||
                                  path == "/api/control/v1/host/devices/use" ||
                                  path == "/api/control/v1/host/fleet" ||
                                  path == "/api/control/v1/host/local-output/enable" ||
                                  path == "/api/control/v1/host/local-output/recover" ||
                                  path == "/api/control/v1/host/discovery/identify")))
            return PrivilegedOperationClass::protected_operation;

        return PrivilegedOperationClass::reject;
    }
    if (is_support_bundle_path(path)) {
        return PrivilegedOperationClass::protected_operation;
    }
    if ((method == "GET" || method == "POST") && path == "/config/band-selector")
        return PrivilegedOperationClass::protected_operation;
    if ((method == "PUT" || method == "PATCH") && path == "/config") {
        return PrivilegedOperationClass::protected_operation;
    }
    if (method == "POST" &&
        (path == "/config/repair" || path == "/control/stop" ||
         path == "/api/network-safety" ||
         path == "/api/rp1-gpclk-route")) {
        return PrivilegedOperationClass::protected_operation;
    }
    if (method == "GET" &&
        (path == "/config" || path == "/config/si5351-addresses" ||
         path == "/version" || path == "/status" ||
         path == "/telemetry" || path == "/api/support-intake")) {
        return PrivilegedOperationClass::read_only;
    }
    if (method == "GET" && path == "/api/network-safety") {
        return PrivilegedOperationClass::read_only;
    }
    if ((method == "GET" || method == "POST") && path == "/api/rp1-gpclk-route/handback")
        return PrivilegedOperationClass::protected_operation;
    if (method == "GET" && (path == "/api/rp1-gpclk-route")) {
        return PrivilegedOperationClass::read_only;
    }
    return PrivilegedOperationClass::reject;
}

PrivilegedOperationClass classify_privileged_websocket_command(std::string_view command) {
    if (command == "shutdown" || command == "reboot" || command == "stop" ||
        command == "tone_start" || command == "tone_end" || command == "bounded_tone") {
        return PrivilegedOperationClass::protected_operation;
    }
    if (command == "get_tx_state" || command == "wspr_band_catalog" || command == "echo") {
        return PrivilegedOperationClass::read_only;
    }
    return PrivilegedOperationClass::reject;
}

PrivilegedOperationClass classify_privileged_websocket_protocol_operation(
    std::string_view operation) {
    if (operation == "ping" || operation == "pong" || operation == "server_broadcast") {
        return PrivilegedOperationClass::read_only;
    }
    return PrivilegedOperationClass::reject;
}

PrivilegedNetworkModeParseResult parse_privileged_network_mode(
    const std::optional<std::string> &value) {
    if (!value.has_value()) {
        return {PrivilegedNetworkMode::enforced, false, true};
    }
    if (*value == "enforced") {
        return {PrivilegedNetworkMode::enforced, true, false};
    }
    if (*value == "insecure-disabled") {
        return {PrivilegedNetworkMode::insecure_disabled, true, false};
    }
    return {PrivilegedNetworkMode::enforced, false, false};
}

bool is_eligible_privileged_interface(const PrivilegedInterfaceCandidate &candidate) {
    const bool physical = candidate.kind == PrivilegedInterfaceKind::ethernet ||
                          candidate.kind == PrivilegedInterfaceKind::wifi;
    return candidate.active && physical && !candidate.loopback &&
           !candidate.point_to_point && !candidate.tunnel && !candidate.vpn &&
           !candidate.container && !candidate.software_bridge &&
           is_usable_address_and_mask(candidate.address, candidate.netmask);
}

bool has_eligible_privileged_subnet(
    const std::vector<PrivilegedInterfaceCandidate> &candidates) {
    return std::any_of(candidates.begin(), candidates.end(),
                       is_eligible_privileged_interface);
}

bool is_forwarded_client_identity_header(std::string_view name) {
    const std::string normalized = lower_ascii(name);
    constexpr std::array<std::string_view, 6> distrusted = {
        "forwarded", "x-forwarded-for", "x-real-ip", "x-client-ip",
        "true-client-ip", "cf-connecting-ip"};
    return std::find(distrusted.begin(), distrusted.end(), normalized) != distrusted.end();
}
