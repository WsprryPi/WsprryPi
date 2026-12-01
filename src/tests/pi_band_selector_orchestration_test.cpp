// SPDX-License-Identifier: MIT
#include "application_simulation_fixture.hpp"
#include "arg_parser.hpp"
#include "config_handler.hpp"
#include "pi_band_selector_domain.hpp"
#include "pi_band_selector_hardware.hpp"
#include "scheduling.hpp"
#include "transmitter_runtime_bridge.hpp"
#include <filesystem>
#include <fstream>
#include <future>
#include <iostream>

using namespace wsprrypi::pi_selector;
using namespace std::chrono_literals;
int main(int argc,char **argv) try {
    if (argc != 2) return 2;
    std::string scenario=argv[1];
    const bool missing=scenario=="missing";
    const bool blocked=scenario.ends_with("-blocked");
    char root[]="/tmp/selector-orchestration-XXXXXX";
    if (!mkdtemp(root)) return 2;
    struct Remove {std::string root;~Remove(){std::filesystem::remove_all(root);}} remove{root};
    init_default_config();
    config.simulated_backend_override=true;
    config.transmit_backend=TransmitBackendKind::SIMULATED;
    config.use_system_clock_frequency_estimate=false;
    config.use_led=config.use_shutdown=false;
    config.use_amp=true;config.amp_pin=17;config.amp_pin_active_high=false;
    config.callsign="AA0NT";config.grid_square="EM18";config.power_dbm=20;config.frequencies="20m";
    config.transmit=false;config.use_ini=scenario.starts_with("managed");
    if (config.use_ini) config.ini_filename=std::string(root)+"/managed.ini";
    config.qrss.message="E";config.qrss.dot_seconds=1;config.qrss.frequency_hz=14097100;
    config.schedule_repeat_minutes=0;
    auto profile=draft();
    profile.update(Json{{"route","i2c"},{"board","relay"},{"mode","binary"},{"address",32},{"adapter",{{"bus",999}}},
        {"speed",{{"adapter",{{"bus",999}}},{"hz",100000},{"source","declared"}}},{"idle",0},{"inversion_mask",255},
        {"release_ms",0},{"settle_ms",0},{"lead_ms",2},{"tail_ms",2}});
    profile["binary"]["20m"]=5;
    profile["confirmation"]=confirmation_for(profile,{{"enabled",true},{"pin",17},{"active_high",false}});
    config.native_selector_enabled=false;config.band_selector_profile=profile.dump();
    require(set_frequencies(config),"WSPR dial plan");
    config_to_json();
    if (config.use_ini) {std::ofstream(config.ini_filename).close();iniFile.set_filename(config.ini_filename);json_to_ini();}
    WsprTransmitter::SimulatedRuntimeConfig rf;
    rf.trace_path=std::string(root)+"/transmission.json";
    wsprrypi::testing::set_application_simulation_fixture(rf);
    std::mutex log_mutex;
    std::vector<int> events;
    auto record=[&](int event){std::lock_guard lock(log_mutex); events.push_back(event);};
    std::promise<void> reached,release;
    auto gate=release.get_future();
    if (!missing) set_selector_simulation_fixture({
        [&](auto byte,auto,const auto &) {
            record(byte);
            if (blocked && byte==250) { reached.set_value();(void)gate.wait_for(5s); }
            return true;
        },[&](bool asserted){record(asserted?-1:-2);return true;},true});
    apply_runtime_config_side_effects();
    if (missing) {
        require(!run_startup_quiesce_gate_for_test(config),"Missing fake owners must inhibit");
        require(!std::filesystem::exists(rf.trace_path),"Missing fake owners reached the RF backend");
        return 0;
    }
    require(run_startup_quiesce_gate_for_test(config),"Startup quiesce before selector idle");
    require(events==std::vector<int>{-2,255},"Startup completed exactly one idle write");
    if (scenario.starts_with("direct")) {
        WsprFrequencyEntry entry;entry.token="14097100";entry.dial_frequency_hz=14097100;
        std::string error;
        if (!start_direct_tone_execution_for_test(config,entry,14097100,&error)) throw std::runtime_error(error);
    } else if (scenario.starts_with("managed")) {
        TestToneRequest request;request.source=TestToneRequestSource::CustomRf;request.frequency_hz=14097100;
        const auto result=start_test_tone(request);
        if (!result.started) throw std::runtime_error(result.message);
    } else {
        config.mode=ModeType::QRSS;config.transmit=true;
        require(start_non_wspr_transmission_now_for_test(config),"Scheduled QRSS refused");
    }
    if (blocked) {
        require(reached.get_future().wait_for(2s)==std::future_status::ready,"Missing target dispatch");
        const auto deadline=Clock::now()+2s;
        while (Clock::now()<deadline && selector_status()["output"]["fault"]=="") std::this_thread::sleep_for(2ms);
        const auto state=selector_status()["output"];
        const bool held=state["owned"]==true && state["commanded_state_known"]==false && state["fault"]!="";
        release.set_value();
        require(held,"Expired transfer released ownership or retained a receipt");
    }
    const auto deadline=Clock::now()+3s;
    while(Clock::now()<deadline && selector_status()["output"]["owned"]==true) std::this_thread::sleep_for(2ms);
    require(selector_status()["output"]["owned"]==false,"Selector cleanup did not retire");
    auto cleanup=transmitter_stop_and_join();
    require(cleanup.ok,"Backend cleanup unconfirmed");
    {
        std::lock_guard lock(log_mutex);
        if (blocked) require(events==std::vector<int>{-2,255,-2,250,255},"Late transfer asserted PTT or ran stale work");
        else require(events==std::vector<int>{-2,255,-2,250,-1,-2,255},"Unexpected selector and PTT order");
    }
    transmitter_shutdown_for_process_exit();
    std::cout << "PASS selector startup, " << scenario << ", and teardown\n";
    return 0;
} catch(const std::exception &error) {std::cerr<<error.what()<<'\n';return 1;}
