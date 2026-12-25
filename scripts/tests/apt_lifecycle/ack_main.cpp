// SPDX-License-Identifier: MIT
// Disposable guest only. Model the physical startup quiesce through the
// existing test seam. Route reconciliation and acknowledgement stay real.
#include "scheduling.hpp"
#include "local_output/runtime.hpp"
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string_view>

int pi_managed_production_main(int, char **);

// Only the disposable fixture renames the endpoint implementation.
// Keep the configured RP1 backend for the real route and socket checks.
namespace wsprrypi {
bool guest_start_pi_output_runtime(const ArgParserConfig&, std::string*);

bool start_pi_output_runtime(const ArgParserConfig& config, std::string* error)
{
    if (!config.transmit && config.transmit_backend == TransmitBackendKind::SIMULATED)
        return guest_start_pi_output_runtime(config, error);
    if (config.transmit || !std::getenv("WSPRRYPI_ROUTE_RESTORE_IDLE") ||
        config.transmit_backend != TransmitBackendKind::RP1_GPCLK)
        return false;
    if (std::filesystem::exists("/fixture/refuse-endpoint")) {
        if (error) *error = "Injected local endpoint refusal";
        return false;
    }
    auto simulated = config;
    simulated.transmit_backend = TransmitBackendKind::SIMULATED;
    return guest_start_pi_output_runtime(simulated, error);
}
}

int main(int argc, char **argv)
{
    std::string command;
    std::getline(std::ifstream("/proc/cmdline"), command);
    if (command.find("systemd.unit=phase1-guest.target") == std::string::npos)
        return 2;
    const char *disabled = std::getenv("WSPRRYPI_DISABLE_HARDWARE_ACCESS");
    if (!disabled || std::string_view(disabled) != "1" ||
        !std::filesystem::is_regular_file("/fixture/populated-test-only"))
        return 2;
    if (std::getenv("WSPRRYPI_ROUTE_RESTORE_IDLE")) {
        if (std::filesystem::exists("/dev/gpiomem") || std::filesystem::exists("/dev/gpiochip0"))
            return 2;
        set_startup_quiesce_invoker_for_test([] {
            return wsprrypi::StartupQuiesceResult{true, {}};
        });
    } else {
        const std::string_view mode = argc > 1 ? argv[1] : "";
        if (mode != "--settings" && mode != "--route-observation" &&
            mode != "--maintenance" && mode != "--maintenance-worker" &&
            !(mode == "-J" && argc == 7 && std::string_view(argv[4]) == "--backend" &&
              std::string_view(argv[5]) == "simulated" && std::string_view(argv[6]) == "--no-web"))
            return 2;
    }
    return pi_managed_production_main(argc, argv);
}
