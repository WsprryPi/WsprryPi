// SPDX-License-Identifier: MIT
#pragma once
#include <filesystem>
#include <fstream>
#include <string>

namespace wsprrypi {
enum class Rp1Modules { unknown, missing, restart, incomplete, inhibited, live };

// Display only. Never open the route admin device, select a pin, or authorize RF.
inline std::string rp1_module_error(const std::filesystem::path &root,
                                    const std::string &kernel, Rp1Modules &state)
{
    state = Rp1Modules::unknown;
    namespace fs = std::filesystem;
    const auto modules = root / "sys/module";
    const auto driver = modules / "rp1_gpclk_dkms";
    const auto controller = modules / "rp1_route_controller";
    constexpr auto unknown = "RP1 output readiness could not be verified.";
    const auto read = [](const fs::path &path) {
        std::ifstream stream(path);
        std::string value;
        std::getline(stream, value);
        return value;
    };
    std::error_code ec;
    const bool loaded = fs::exists(driver, ec);
    if (ec) return unknown;
    const bool routed = fs::exists(controller, ec);
    if (ec) return unknown;
    if (!loaded && !routed) {
        const auto built = [&](const std::string &name) {
            for (const char *suffix : {".ko", ".ko.xz", ".ko.zst", ".ko.gz"}) {
                if (fs::exists(root / "lib/modules" / kernel / "updates/dkms" / (name + suffix), ec))
                    return true;
                if (ec) break;
            }
            return false;
        };
        if (built("rp1_gpclk_dkms") && built("rp1_route_controller")) {
            state = Rp1Modules::restart;
            return "Restart the Raspberry Pi to activate the installed RP1 driver.";
        }
        if (ec) return unknown;
        if (fs::exists(root / "var/lib/dpkg/info/rp1-gpclk-dkms.list", ec)) {
            state = Rp1Modules::incomplete;
            return "RP1 modules are missing for the running kernel. Check the DKMS build.";
        }
        if (ec) return unknown;
        state = Rp1Modules::missing;
        return "RP1 driver not detected. Check the rp1-gpclk-dkms installation.";
    }
    if (!loaded || !routed)
        return "Only one RP1 module is loaded. Check the driver installation and restart the Raspberry Pi.";
    const auto interlock = read(driver / "parameters/output_inhibit");
    if (interlock == "Y") {
        state = Rp1Modules::inhibited;
        return "RP1 output is disabled by the driver configuration.";
    }
    const auto pair = read(driver / "parameters/pair_id");
    const auto other = read(controller / "parameters/pair_id");
    if (pair.empty() || other.empty()) return unknown;
    if (pair != other || pair.compare(0, 3, "v1-") != 0)
        return "The running RP1 modules are incompatible. Check the driver version and restart the Raspberry Pi.";
    if (pair.size() != 67 || pair.find_first_not_of("0123456789abcdef", 3) != std::string::npos ||
        interlock != "N" || read(driver / "initstate") != "live" ||
        read(controller / "initstate") != "live") return unknown;
    state = Rp1Modules::live;
    return {};
}

inline std::string rp1_output_error(const std::filesystem::path &root,
                                    const std::string &kernel, int pin,
                                    bool accessible, bool inhibited)
{
    Rp1Modules state;
    const auto error = rp1_module_error(root, kernel, state);
    if (!error.empty()) return error;
    std::ifstream stream(root / "sys/module/rp1_route_controller/parameters/active_route");
    std::string route;
    std::getline(stream, route);
    constexpr auto unknown = "RP1 output readiness could not be verified.";
    if ((pin != 4 && pin != 20) || (route != "0" && route != "1" && route != "2")) return unknown;
    if (route != (pin == 4 ? "1" : "2"))
        return "RP1 output is unavailable. The saved GPIO" + std::to_string(pin) +
               " route is not active. Check the selected pin.";
    if (!accessible) return "The controller cannot access the RP1 clock device. Check the driver and device permissions.";
    if (inhibited) return "The controller blocked RP1 output. Review the controller log before retrying.";
    return {};
}
}
