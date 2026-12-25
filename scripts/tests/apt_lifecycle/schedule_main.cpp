// SPDX-License-Identifier: MIT
// Guest-only scheduling driver for the explicit simulator.
#include "application_simulation_fixture.hpp"
#include <unistd.h>
#include "simulated_launch_latch.hpp"
#include "scheduling.hpp"
#include "local_output/runtime.hpp"
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string_view>

int pi_managed_production_main(int, char **);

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

    if (std::filesystem::exists("/dev/gpiomem") || std::filesystem::exists("/dev/gpiochip0")) return 2;
    if (argc>1 && std::string_view(argv[1])=="-J"){
        if(argc!=7 || std::string_view(argv[4])!="--backend" || std::string_view(argv[5])!="simulated" ||
           std::string_view(argv[6])!="--no-web")return 2;
        WsprTransmitter::SimulatedRuntimeConfig sim;
        sim.virtual_time = false;
        sim.configure_hook = std::make_shared<std::function<void()>>([] {
            std::ofstream("/fixture/configured-" + std::to_string(getpid()), std::ios::app)
                << std::chrono::system_clock::now().time_since_epoch().count() << std::endl;
        });
        sim.trace_path="/fixture/trace-"+std::to_string(getpid())+".json";
        auto launch = std::make_shared<wsprrypi::testing::SimulatedLaunchLatch>("/fixture/" + std::to_string(getpid()));
        sim.launch_clock = launch;
        wsprrypi::testing::set_application_simulation_fixture(sim, [launch] { launch->release_at_owner_idle(); });
    } else {
        const std::string_view option = argc > 1 ? argv[1] : "";
        if (option != "--settings" && option != "--route-observation" &&
            option != "--maintenance" && option != "--maintenance-worker" &&
            option != "--resume-scheduling" && option != "--route-maintenance") return 2;
        for (int i=1; i<argc; ++i) if (std::string_view(argv[i]).starts_with("--backend")) return 2;
    }
    return pi_managed_production_main(argc,argv);
}
