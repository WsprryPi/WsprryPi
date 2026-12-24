#include <cassert>
#include "../rp1_startup_diagnostic.hpp"
#include <cctype>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>

namespace {
std::string read_file(const std::filesystem::path& path) {
    std::ifstream input(path);
    assert(input.is_open());
    return {std::istreambuf_iterator<char>(input), {}};
}
}

int main() {
    using wsprrypi::rp1RebootDiagnostic;
    assert(wsprrypi::rp1StartupCancelled(SIGTERM));
    assert(!wsprrypi::rp1StartupCancelled(0));
    assert(!wsprrypi::rp1StartupCancelled(SIGINT));
    const std::string missing = std::string("Could not open canonical RP1 GPCLK provider: ") +
                                std::strerror(ENOENT);
    assert(rp1RebootDiagnostic("removed", nullptr, "1", "upgrade-pending", missing));
    assert(!rp1RebootDiagnostic("removed", nullptr, "1", "runtime_recovery", missing));
    assert(!rp1RebootDiagnostic("removed", nullptr, "1", "upgrade-pending", "Permission denied"));
    for (bool activation : {true, false}) {
        const auto phase = activation ? "activation" : "route";
        const auto reboot = activation ? "1" : nullptr;
        const auto upgrade = activation ? nullptr : "1";
        const auto domain = activation ? "manager-socket-absent" : "upgrade-pending";
        const auto message = rp1RebootDiagnostic(phase, reboot, upgrade, domain, missing);
        assert(message && std::string(message).find("after reboot") != std::string::npos);
        assert(!rp1RebootDiagnostic(nullptr, reboot, upgrade, domain, missing));
        assert(!rp1RebootDiagnostic("other", reboot, upgrade, domain, missing));
        assert(!rp1RebootDiagnostic(phase, "1", "1", domain, missing));
        assert(!rp1RebootDiagnostic(phase, nullptr, nullptr, domain, missing));
        assert(!rp1RebootDiagnostic(phase, upgrade, reboot, domain, missing));
        assert(!rp1RebootDiagnostic(phase, reboot, upgrade, "runtime_recovery", missing));
        assert(!rp1RebootDiagnostic(phase, reboot, upgrade, domain, missing + " (unexpected)"));
        assert(!rp1RebootDiagnostic(phase, reboot, upgrade, domain, "Permission denied"));
    }
    const auto root = std::filesystem::current_path();
    const auto service = read_file(root / "rp1_gpclk_route_service.cpp");
    const auto service_header = read_file(root / "rp1_gpclk_route_service.hpp");
    const auto http = read_file(root / "web_server.cpp") +
                      read_file(root / "web_server_admin_routes.cpp");
    const auto scheduling = read_file(root / "scheduling.cpp") +
                            read_file(root / "scheduling_config.cpp") +
                            read_file(root / "scheduling_test_tone.cpp") +
                            read_file(root / "scheduling_runtime.cpp") +
                            read_file(root / "non_wspr_request_builder.cpp") +
                            read_file(root / "rp1_route_bridge.cpp");
    const auto arg_parser = read_file(root / "arg_parser.cpp");
    const auto transmit = read_file(
        root / "WSPR-Transmitter/src/rp1_gpclk_transmit_backend.cpp");
    const auto development_contract = read_file(
        root / "WSPR-Transmitter/src/rp1_gpclk_development_policy.hpp");
    const auto installer = read_file(root / "../scripts/install.sh");
    assert(service.find("/run/rp1-gpclk-dkms/route-manager.sock") != std::string::npos);
    assert(service.find("/usr/bin/systemd-run") != std::string::npos);
    assert(service.find("\"--no-block\"") != std::string::npos);
    assert(service.find("\"--collect\"") != std::string::npos);
    assert(service.find("RuntimeMaxSec=90s") != std::string::npos);
    assert(service.find("rp1-gpclk-route-manager") != std::string::npos);
    assert(service.find("SOCK_STREAM") != std::string::npos && service.find("FD_CLOEXEC") != std::string::npos);
    assert(service.find("{\"eligible\", false}") != std::string::npos);
    assert(service.find("apply-and-reboot") != std::string::npos);
    assert(service.find("packageIdentity") == std::string::npos);
    assert(development_contract.find("kRp1GpclkDevelopmentSourceRevision") == std::string::npos);
    assert(service.find("642793e04268ddb06e35f16249d09c98e4067acef93c62620307bbea50033f5a") == std::string::npos);
    assert(service.find("/boot/firmware/config.txt") == std::string::npos);
    assert(service.find("atomic_write_owned_fragment") == std::string::npos);
    assert(service.find("reboot_system()") == std::string::npos);
    assert(http.find("server.Get(") != std::string::npos);
    assert(http.find("server.Post(") != std::string::npos);
    assert(http.find("\"/api/rp1-gpclk-route\"") != std::string::npos);
    const auto idle_startup = scheduling.find("reconcile_rp1_idle_startup(");
    const auto package_start = scheduling.find("WSPRRYPI_RP1_PACKAGE_IDLE");
    assert(package_start < idle_startup);
    const auto held = scheduling.substr(package_start, idle_startup - package_start);
    for (const auto *condition : {"config.use_ini && !config.transmit && !startup_quiesced",
            "WSPRRYPI_RP1_REBOOT_IDLE\") != nullptr",
            "rp1_route_transaction_inhibited_state()", "upgrade_route_failed = true",
            "else if (config.transmit_backend == TransmitBackendKind::RP1_GPCLK)"})
        assert(held.find(condition) != std::string::npos);
    const auto package_branch = held.substr(0, held.find("else if"));
    assert(package_branch.find("WSPRRYPI_ROUTE_RESTORE_IDLE") == std::string::npos);
    const auto upgrade_check = scheduling.find("upgrade_route_failed = upgrading && !reconciliation.ok", idle_startup);
    const auto endpoint_gate = scheduling.find("!upgrade_route_failed && !startup_quiesce_inhibited_state()", upgrade_check);
    const auto endpoint_open = scheduling.find("wsprrypi::start_pi_output_runtime(", idle_startup);
    assert(upgrade_check < endpoint_gate && endpoint_gate < endpoint_open && endpoint_open != std::string::npos);
    const auto bounded_request = scheduling.find("if (tone_request.rp1_development.enabled)");
    const auto development_reconciliation =
        scheduling.find("apply_test_tone_rp1_development_confirmation_bridge(", bounded_request);
    const auto request_commit =
        scheduling.find("commit_execution_request(request)", bounded_request);
    const auto listener_start =
        scheduling.find("const bool start_web =", idle_startup);
    assert(idle_startup != std::string::npos);
    assert(bounded_request != std::string::npos);
    assert(development_reconciliation != std::string::npos);
    assert(request_commit != std::string::npos);
    assert(listener_start != std::string::npos);
    assert(idle_startup < listener_start);
    const auto restoration_ack = scheduling.find("acknowledge_rp1_restoration(");
    // A cancelled startup must clean up without falling through to output
    // activation. A missing acknowledgment alone must still fail startup.
    assert(read_file(root / "main.cpp").find("wspr_loop(g_shutdown_exit_signal)") != std::string::npos);
    const auto cancelled = scheduling.find("rp1StartupCancelled(shutdown_signal.load(", restoration_ack);
    const auto stop_cleanup = scheduling.find("stop_runtime_components_for_process_exit();", cancelled);
    const auto stopped = scheduling.find("return true;", stop_cleanup);
    const auto fault_cleanup = scheduling.find("stop_runtime_components_for_process_exit();", stopped);
    const auto refused = scheduling.find("return false;", fault_cleanup);
    const auto activate = scheduling.find("activate_pi_output_runtime();", restoration_ack);
    assert(cancelled < stop_cleanup && stop_cleanup < stopped && stopped < fault_cleanup);
    assert(fault_cleanup < refused && refused < activate && activate != std::string::npos);
    const auto endpoint_required = scheduling.find("config.use_ini && !endpoint_ready", endpoint_open);
    assert(endpoint_open < endpoint_required && endpoint_required < restoration_ack);
    const auto listener_ready = scheduling.find("!webServer.isListening()");
    assert(restoration_ack != std::string::npos && listener_ready > listener_start && listener_ready < restoration_ack);
    assert(http.find("return svr && svr->is_running();") != std::string::npos);
    assert(bounded_request < development_reconciliation);
    assert(development_reconciliation < request_commit);
    const auto direct_confirmation = scheduling.find(
        "apply_direct_rp1_development_confirmation(");
    const auto tone_request_builder = scheduling.find(
        "TransmissionRequest make_tone_request(");
    const auto direct_tone_start = scheduling.find(
        "bool start_direct_tone_execution(", tone_request_builder);
    const auto direct_tone_confirmation = scheduling.find(
        "apply_direct_rp1_development_confirmation(", direct_tone_start);
    const auto direct_tone_gate = scheduling.find(
        "direct_tone_inhibition_reason(cfg)", direct_tone_confirmation);
    const auto direct_tone_commit = scheduling.find(
        "commit_execution_request(request)", direct_tone_gate);
    const auto direct_start = scheduling.find(
        "bool start_non_wspr_transmission_now(");
    const auto direct_reconciliation = scheduling.find(
        "apply_direct_rp1_development_confirmation(", direct_start);
    const auto direct_runtime_gate = scheduling.find(
        "runtime_transmit_enabled(cfg)", direct_reconciliation);
    const auto direct_commit = scheduling.find(
        "prepare_and_commit_non_wspr_request(", direct_runtime_gate);
    const auto wspr_request = scheduling.find(
        "request_out = make_wspr_request(");
    const auto wspr_confirmation = scheduling.find(
        "apply_direct_rp1_development_confirmation(", wspr_request);
    const auto wspr_request_return = scheduling.find(
        "return true;", wspr_confirmation);
    const auto scheduler_set_config = scheduling.find(
        "bool set_config(bool force)");
    const auto native_wspr_branch = scheduling.find(
        "std::shared_ptr<wsprrypi::NativeOccurrence> native_plan;", scheduler_set_config);
    const auto native_wspr_preparation_gate = scheduling.find(
        "if(!runtime_transmit_preparation_enabled(working_config))return true;", native_wspr_branch);
    const auto native_wspr_configuration = scheduling.find(
        "if(!configure_current_wspr_transmission(", native_wspr_preparation_gate);
    const auto native_wspr_reservation = scheduling.find(
        "if(!wsprrypi::reserve_native_occurrence(native_plan", native_wspr_configuration);
    const auto wspr_preparation_gate = scheduling.find(
        "if (!runtime_transmit_preparation_enabled(working_config))",
        native_wspr_reservation);
    const auto scheduler_wspr_configuration = scheduling.find(
        "if (!native_request_prepared&&!configure_current_wspr_transmission(", wspr_preparation_gate);
    const auto wspr_post_confirmation_gate = scheduling.find(
        "if (!runtime_transmit_enabled(working_config))",
        scheduler_wspr_configuration);
    assert(arg_parser.find("rp1-development-confirmation-json") != std::string::npos);
    assert(direct_confirmation != std::string::npos);
    assert(tone_request_builder != std::string::npos);
    assert(direct_tone_start != std::string::npos);
    assert(direct_tone_confirmation != std::string::npos);
    assert(direct_tone_gate != std::string::npos);
    assert(direct_tone_commit != std::string::npos);
    assert(direct_tone_start < direct_tone_confirmation);
    assert(direct_tone_confirmation < direct_tone_gate);
    assert(direct_tone_gate < direct_tone_commit);
    assert(direct_start != std::string::npos);
    assert(direct_reconciliation != std::string::npos);
    assert(direct_runtime_gate != std::string::npos);
    assert(direct_commit != std::string::npos);
    assert(direct_start < direct_reconciliation);
    assert(direct_reconciliation < direct_runtime_gate);
    assert(direct_runtime_gate < direct_commit);
    assert(wspr_request != std::string::npos);
    assert(wspr_confirmation != std::string::npos);
    assert(wspr_request_return != std::string::npos);
    assert(wspr_request < wspr_confirmation);
    assert(wspr_confirmation < wspr_request_return);
    assert(scheduler_set_config != std::string::npos);
    assert(native_wspr_branch != std::string::npos);
    assert(native_wspr_preparation_gate != std::string::npos);
    assert(native_wspr_configuration != std::string::npos);
    assert(native_wspr_reservation != std::string::npos);
    assert(native_wspr_branch < native_wspr_preparation_gate);
    assert(native_wspr_preparation_gate < native_wspr_configuration);
    assert(native_wspr_configuration < native_wspr_reservation);
    assert(native_wspr_reservation < wspr_preparation_gate);
    assert(wspr_preparation_gate != std::string::npos);
    assert(scheduler_wspr_configuration != std::string::npos);
    assert(wspr_post_confirmation_gate != std::string::npos);
    assert(wspr_preparation_gate < scheduler_wspr_configuration);
    assert(scheduler_wspr_configuration < wspr_post_confirmation_gate);

    // The commits must sit between route confirmation and plan publication.
    // Ignore formatting and the trailing observation argument in that section.
    const auto admitted_wspr_path = scheduling.find(
        "BandGPIOResolution selector_resolution;", wspr_post_confirmation_gate);
    const auto scheduler_plan_publication = scheduling.find(
        "current_dial_frequency = next_current_dial_frequency;", wspr_post_confirmation_gate);
    assert(admitted_wspr_path != std::string::npos);
    assert(scheduler_plan_publication != std::string::npos);
    assert(admitted_wspr_path < scheduler_plan_publication);
    auto commit_source = scheduling.substr(
        admitted_wspr_path, scheduler_plan_publication - admitted_wspr_path);
    std::erase_if(commit_source, [](unsigned char ch) { return std::isspace(ch); });

    const auto scheduler_wspr_commit = commit_source.find(
        "commit_execution_request(next_transmission_request,{},{},{},");
    const auto native_wspr_commit = commit_source.find(
        "commit_execution_request(next_transmission_request,native_start,");
    const auto native_wspr_launch_guard = commit_source.find(
        "[native_plan]{returnwsprrypi::native_launch_current(native_plan);},", native_wspr_commit);
    const auto native_wspr_callback = commit_source.find(
        "wsprrypi::native_execution_callback(native_plan)", native_wspr_commit);
    const auto native_wspr_acceptance = commit_source.find(
        "wsprrypi::accept_native_occurrence(native_plan,commit)", native_wspr_callback);
    assert(scheduler_wspr_commit != std::string::npos);
    assert(native_wspr_commit != std::string::npos);
    assert(native_wspr_launch_guard != std::string::npos);
    assert(native_wspr_callback != std::string::npos);
    assert(native_wspr_acceptance != std::string::npos);
    assert(native_wspr_commit < native_wspr_launch_guard);
    assert(native_wspr_launch_guard < native_wspr_callback);
    assert(native_wspr_callback < native_wspr_acceptance);
    assert(native_wspr_acceptance < scheduler_wspr_commit);
    assert(scheduling.find("physical_connection_confirmed") != std::string::npos);
    assert(scheduling.find("confirmation_operation_id") != std::string::npos);
    assert(scheduling.find("? cfg.rp1_gpio_drive_ma") != std::string::npos);
    assert(scheduling.find("rp1GpclkDevelopmentOperationArmedForRoute(route)") == std::string::npos);
    assert(scheduling.find("Legacy transmission output") == std::string::npos);
    assert(scheduling.find("rp1_gpclk_application_idle_state") != std::string::npos);
    assert(scheduling.find("rp1_live_qualification_inhibited") == std::string::npos);
    assert(transmit.find("decideRp1GpclkDevelopmentUse(current_policy)") != std::string::npos);
    assert(scheduling.find("productionRp1GpclkRouteService().query(false)") != std::string::npos);
    assert(scheduling.find("route.eligible ? \"eligible\" : \"unavailable\"") == std::string::npos);
    const std::string stock_vhost = read_file("../config/wsprrypi.conf");
    assert(stock_vhost.find("ProxyPass        /wsprrypi/api/rp1-gpclk-route") != std::string::npos);
    assert(installer.find("ProxyPass        /wsprrypi/api/rp1-gpclk-route") != std::string::npos);
    assert(service.find("std::system(") == std::string::npos && service.find("popen(") == std::string::npos);
    std::cout << "rp1_gpclk_route_runtime_wiring_test: PASS\n";
}
