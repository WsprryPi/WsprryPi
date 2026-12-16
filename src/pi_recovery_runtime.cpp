// SPDX-License-Identifier: MIT
#include "station_prefix.hpp"
#include "pi_recovery_runtime.hpp"
#include "pi_managed_host_runtime.hpp"
#include "application_storage/application_state.hpp"
#include "arg_parser.hpp"
#include "config_handler.hpp"
#include "privileged_network_runtime.hpp"
#include "privileged_network_admin.hpp"
#include "scheduling.hpp"
#include "web_server.hpp"
#include "web_socket.hpp"
#include "logging.hpp"
#ifdef __linux__
#include "rp1_provider_process.hpp"
#endif
#include <cstdlib>
#include <chrono>
#include <thread>
namespace wsprrypi {
namespace {
void restore_initial_rp1_route(const ArgParserConfig &saved){
    if (saved.transmit || (saved.gpio_tx_pin != 4 && saved.gpio_tx_pin != 20))
        throw std::runtime_error("Initial RP1 route restoration requires GPIO4 or GPIO20 with transmission off.");
#ifdef __linux__
    if (const char *disabled = std::getenv("WSPRRYPI_DISABLE_HARDWARE_ACCESS"); disabled && std::string_view(disabled) == "1")
        throw std::runtime_error("Initial RP1 route restoration requires hardware access.");
    // The provider can stop and restart this daemon. The guarded worker must
    // survive that stop in its own unit. An idempotent result returns here.
    runRp1ProviderProcess({"/usr/bin/systemd-run", "--wait", "--collect", "--quiet",
        "--property=Type=exec", "--property=RuntimeMaxSec=180s", "/usr/bin/python3",
        WSPRRYPI_STATION_PREFIX "/lib/wsprrypi/runtime_reconcile.py", "initial-setup",
        std::to_string(::getpid()), "gpio" + std::to_string(saved.gpio_tx_pin)},
        std::chrono::seconds{190}, false, &exiting_wspr);
#else
    throw std::runtime_error("Initial RP1 route restoration requires Linux.");
#endif
}
}
PiRecoveryRuntime::PiRecoveryRuntime() : PiRecoveryRuntime(restore_initial_rp1_route) {}
PiRecoveryRuntime::~PiRecoveryRuntime(){
    if(websocket_)socketServer.stop();
    if(http_)webServer.stop();
}
bool PiRecoveryRuntime::await_configuration(){
    if(entered_)throw std::logic_error("recovery_runtime_already_entered");
    entered_=true;
    if(!pi_managed_host_selected())return true;
    const auto host=pi_managed_host();
    if(host&&host->ready_for_native_startup())return true;
    // A saved preference to disable ordinary network safety cannot relax this
    // exceptional, protected recovery workflow. Do not persist that override.
    set_active_privileged_network_mode(PrivilegedNetworkMode::enforced);
    policy_override_=true;
    try{
        if(web_server_start_enabled(config)&&!application_database_selected()){
            webServer.start(config.web_port);http_=true;
            const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(5);
            while(!webServer.isListening()&&!exiting_wspr.load()&&std::chrono::steady_clock::now()<deadline)
                std::this_thread::sleep_for(std::chrono::milliseconds(20));
            if(!webServer.isListening())throw std::runtime_error("recovery_http_unavailable");
        }
        if(websocket_server_start_enabled(config)&&!application_database_selected()){
            if(config.socket_port<1||config.socket_port>65535||!socketServer.start(static_cast<std::uint16_t>(config.socket_port),SOCKET_KEEPALIVE,config.socket_loopback_only,config.socket_loopback_family))
                throw std::runtime_error("recovery_websocket_unavailable");
            websocket_=true;
        }
        llog.logS(WARN,"Transmitter startup is held. Review the protected configuration recovery page.");
        std::unique_lock lock(exitwspr_mtx);
        while(!exitwspr_ready){
            lock.unlock();
            if(host)host->poll_readiness();
            const bool ready=host&&host->consume_configuration_signal()&&host->retry_saved_configuration();
            lock.lock();
            if(ready){
                lock.unlock();
                if (host->began_initial_setup() && application_database_selected() &&
                    config.transmit_backend == TransmitBackendKind::RP1_GPCLK && !config.simulated_backend_override) {
                    try {
                        restore_initial_route_(config);
                    } catch (const std::exception &error) {
                        if (!exiting_wspr.load()) {
                            llog.logS(ERROR,"Initial RP1 route restoration failed: ",error.what());
                            host->hold_output();
                        }
                        // Keep the local recovery API available, with all native
                        // workers stopped, until the guarded recovery restarts us.
                        lock.lock();
                        exitwspr_cv.wait(lock,[]{return exitwspr_ready;});
                        return false;
                    }
                }
                return !exiting_wspr.load();
            }
            exitwspr_cv.wait_for(lock,std::chrono::milliseconds(100));
        }
    }catch(const std::exception &){
        llog.logS(ERROR,"Protected configuration recovery could not start or continue. Output remains closed.");
        return false;
    }
    return false;
}
void PiRecoveryRuntime::finish_native_startup(){
    if(!policy_override_)return;
    std::lock_guard lock(config_update_mutex());
    if(pi_managed_host_state()!=PiHostReadiness::Ready)return;
    if(application_database_selected()){
        const auto saved=database_configuration_input().settings;
        initialize_privileged_network_runtime(saved.private_settings.network_safety==SavedNetworkSafety::Enforced?
            "enforced":"insecure-disabled");
        policy_override_=false;return;
    }
    // Ordinary JSON persistence preserves private raw lines without retaining
    // them in the component's data map. Read the verified saved bytes instead
    // of accidentally replacing a deliberate Off preference with a default.
    std::optional<std::string> saved;
    const bool owned=read_owned_ini_snapshot(config.ini_filename,saved);
    const auto state=pi_managed_host_state();
    if(!owned||!saved||state!=PiHostReadiness::Ready)return;
    initialize_privileged_network_runtime(read_privileged_network_ini_value(*saved));policy_override_=false;
}
} // namespace wsprrypi
