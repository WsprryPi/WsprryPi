// SPDX-License-Identifier: MIT
// Actual production main with private ledger and loopback-only HTTP seams.
// Simulation must still be explicitly requested through the production CLI.
#include "software_control_runtime.hpp"
#include "local_output/runtime.hpp"
#include "web_server.hpp"
#include "application_simulation_fixture.hpp"
#ifdef WSPRRYPI_NATIVE_RECURRENCE_FIXTURE
#include "simulated_launch_latch.hpp"
#endif
#include <string_view>
#ifdef __APPLE__
#include <pthread/qos.h>
#include <cstdio>
#endif
#ifdef WSPRRYPI_FIRMWARE_RESUME_FIXTURE
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>

// Only the upgrade-idle child inherits the private socket as stdin. A broken
// test handshake must abort the write even if the Python process disappears.
void pause_before_resume_recheck(){
    pollfd peer{STDIN_FILENO, POLLIN, 0};
    char ack{};
    if (::send(peer.fd, "R", 1, MSG_NOSIGNAL) != 1 || ::poll(&peer, 1, 5000) != 1 ||
        ::recv(peer.fd, &ack, 1, 0) != 1 || ack != 'C')
        throw std::runtime_error("Missing schedule resume fixture acknowledgement");
}
#endif
int pi_managed_production_main(int,char **);
int main(int argc,char **argv){
    if(argc<4 && !(argc==3 && std::string_view(argv[2])=="--diagnostic-export"))return 2;
#ifdef __APPLE__
    // This fixture verifies a strict 50 ms realtime launch boundary. Request
    // latency-sensitive scheduling before creating the simulated workers so
    // hosted macOS timer coalescing does not turn every slot into a late refusal.
    // No production thread policy or admission tolerance is changed.
    const int qos_error=pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE,0);
    if(qos_error){std::fprintf(stderr,"Fixture QoS request failed: %d\n",qos_error);return 2;}
#endif
    bool simulated=false,state_command=false,web=false;
    for(int i=2;i<argc;++i){
        const std::string_view option(argv[i]);
        if(option=="--web-service"){state_command=true;web=true;}
        if(argc==4 && i==2 && ((option=="--route-observation" && std::string_view(argv[3])=="--scheduling-intent") ||
           option=="--resume-scheduling"))state_command=true;
        if(option=="--diagnostic-export"||option=="--initialize-state"||option=="--migrate-state"||option=="--check-state"||option=="--route-maintenance")state_command=true;
        if(option=="--backend"){
            if(simulated||i+1>=argc||std::string_view(argv[++i])!="simulated")return 2;
            simulated=true;
        }else if(option.starts_with("--backend=")){
            if(simulated||option!="--backend=simulated")return 2;
            simulated=true;
        }
    }
    if(!simulated&&!state_command)return 2;
    wsprrypi::testing::SoftwareControlRuntime control_runtime(argv[1],argc,argv);
    if(web)return pi_managed_production_main(argc-1,argv+1);
    try{
        wsprrypi::testing::set_pi_private_state_path(argv[1]);
        WsprTransmitter::SimulatedRuntimeConfig simulation;
        simulation.trace_path=std::string(argv[1])+".simulated-trace.json";
#ifdef WSPRRYPI_NATIVE_RECURRENCE_FIXTURE
        if (simulated)
        {
            auto launch = std::make_shared<wsprrypi::testing::SimulatedLaunchLatch>(argv[1]);
            simulation.launch_clock = launch;
            wsprrypi::testing::set_application_simulation_fixture(simulation, [launch] {
                launch->release_at_owner_idle();
            });
        }
#else
        if (simulated)
            wsprrypi::testing::set_application_simulation_fixture(simulation);
#endif
        webServer.bind_loopback_for_test();
    }catch(...){return 2;}
    return pi_managed_production_main(argc-1,argv+1);
}
