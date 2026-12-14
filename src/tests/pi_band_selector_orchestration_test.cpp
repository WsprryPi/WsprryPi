// SPDX-License-Identifier: MIT
#include "application_simulation_fixture.hpp"
#include "arg_parser.hpp"
#include "config_handler.hpp"
#include "pi_band_selector_domain.hpp"
#include "pi_band_selector_allocation.hpp"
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
#if defined(__linux__)
    if (scenario=="metadata") {
        const auto tree=std::filesystem::path(root);
        const auto group=tree/"pin-group";
        std::filesystem::create_directory(group);
        const auto cell=[](const auto &path,unsigned v) {
            std::ofstream file(path,std::ios::binary);
            for (int shift : {24,16,8,0}) file.put(static_cast<char>(v>>shift));
        };
        cell(tree/"pinctrl-0",42);cell(group/"phandle",42);
        std::ofstream(group/"pins",std::ios::binary).write("gpio2\0gpio3\0",12);
        config.use_led=true;config.led_pin=3;
        auto rejected=[&] {
            try {check_adapter_node(tree,tree,config);return false;} catch(const std::invalid_argument &) {return true;}
        };
        require(rejected(),"Known SDA/SCL collision must refuse");
        config.led_pin=18;check_adapter_node(tree,tree,config);
        cell(tree/"clock-frequency",400000);
        require(rejected(),"Known excessive clock must refuse");
        return 0;
    }
#endif
    if (scenario=="metadata") return 0;
    config.simulated_backend_override=true;
    config.transmit_backend=TransmitBackendKind::SIMULATED;
    config.use_system_clock_frequency_estimate=false;
    config.use_led=config.use_shutdown=false;
    config.use_amp=true;config.amp_pin=17;config.amp_pin_active_high=false;
    config.callsign="AA0NT";config.grid_square="EM18";config.power_dbm=20;config.frequencies="20m";
    config.transmit=false;config.use_ini=scenario.starts_with("managed") || scenario=="ini-reload";
    if (config.use_ini) config.ini_filename=std::string(root)+"/managed.ini";
    config.qrss.message="E";config.qrss.dot_seconds=1;config.qrss.frequency_hz=14097100;
    config.schedule_repeat_minutes=scenario=="ini-reload" ? 1 : 0;
    auto profile=draft();
    profile.update(Json{{"route","i2c"},{"board","relay"},{"mode","binary"},{"address",32},{"adapter",{{"bus",999}}},
        {"speed",{{"adapter",{{"bus",999}}},{"hz",100000},{"source","declared"}}},{"idle",0},{"inversion_mask",255},
        {"release_ms",0},{"settle_ms",0},{"lead_ms",2},{"tail_ms",2}});
    if (scenario=="tail-stop" || scenario=="tail-shutdown") profile["tail_ms"]=1000;
    profile["binary"]["20m"]=5;
    profile["confirmation"]=confirmation_for(profile,{{"enabled",true},{"pin",17},{"active_high",false}});
    config.native_selector_enabled=false;config.band_selector_profile=profile.dump();
    {
        auto synth = config;
        synth.transmit_backend = TransmitBackendKind::SI5351;
        synth.si5351_i2c_bus = 999;
        set_si5351_detection_override_for_test(false);
        require(backend_ready_for_transmission(synth,nullptr),"Shared adapter preflight must defer to the RF owner");
        synth.si5351_i2c_bus = 998;
        require(!backend_ready_for_transmission(synth,nullptr),"Independent adapter lost its readiness check");
        clear_si5351_detection_override_for_test();
    }
    require(set_frequencies(config),"WSPR dial plan");
    config_to_json();
    if (config.use_ini) {std::ofstream(config.ini_filename).close();iniFile.set_filename(config.ini_filename);json_to_ini();}
    WsprTransmitter::SimulatedRuntimeConfig rf;
    rf.trace_path=std::string(root)+"/transmission.json";
    std::promise<void> configuring,unblock_configure;
    auto config_gate=unblock_configure.get_future();
    if (scenario=="backend-prepare") {
        rf.configure_hook=std::make_shared<std::function<void()>>([&] {
            configuring.set_value();
            (void)config_gate.wait_for(5s);
        });
    }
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
    if (scenario=="live-apply") {
        profile["binary"]["20m"]=9;
        bool committed=false;
        domain().apply(profile,domain().ptt,[&]{
            require(!wsprTransmitter.outputReservationReplaceable(),"Reservation must stay closed during commit");
            bool refused=false;
            try { wsprTransmitter.startAsync(); } catch(const std::runtime_error &) { refused=true; }
            require(refused,"Start admitted during activation");
            committed=true;
        });
        require(committed && !config.transmit && domain().active==profile,"Saved profile did not activate");
        events.clear();
    }
    if (scenario=="backend-prepare") {
        config.mode=ModeType::QRSS;config.transmit=true;
        auto preparing=std::async(std::launch::async,[&] {
            try {return start_non_wspr_transmission_now_for_test(config);}
            catch (const std::exception &error) {
                if (std::string_view(error.what())!="Backend preparation expired or was cancelled.") throw;
                return false;
            }
        });
        const bool entered=configuring.get_future().wait_for(2s)==std::future_status::ready;
        auto stop=std::async(std::launch::async,[]{wsprTransmitter.requestStopTx();});
        const bool independent=stop.wait_for(500ms)==std::future_status::ready;
        require(!wsprTransmitter.outputReservationReplaceable(),"Replacement admitted during backend preparation");
        const bool held=selector_status()["output"]["owned"]==true;
        unblock_configure.set_value();
        stop.get();
        require(entered && independent && held && !preparing.get(),"Stop or ownership failed during backend configure");
        require(selector_status()["output"]["owned"]==false && events==std::vector<int>{-2,255},
                "Late backend preparation admitted RF or switched selector");
        transmitter_shutdown_for_process_exit();
        return 0;
    }
    if (scenario=="ini-reload") {
        std::ifstream input(config.ini_filename);
        const std::string original{std::istreambuf_iterator<char>(input),{}};
        const auto rewrite = [&](const std::string &value) {
            std::ofstream(config.ini_filename) << original << "\n[Band Selector]\nProfile = " << value << "\n";
            PreparedConfigCandidate candidate;
            prepare_ini_config_candidate(config.ini_filename,candidate);
            if (!candidate.valid && value != "{oops") std::cerr << candidate.error_reason << '\n';
            return candidate.valid;
        };
        require(rewrite(profile.dump()) && !domain().restart.load(),"Unchanged external profile inhibited output");
        require(!rewrite("{oops") && domain().restart.load(),"Malformed external profile escaped inhibition");
        require(rewrite(profile.dump()) && domain().restart.load(),"Restoring the original file cleared inhibition");
        require(events==std::vector<int>{-2,255},"Reload switched outputs");
        transmitter_shutdown_for_process_exit();
        return 0;
    }
    if (scenario=="switch-backend") {
        config.transmit_backend = TransmitBackendKind::GPIO;
        WsprTransmitter candidate;
        bind_outputs(config,candidate);
        require(domain().restart.load(),"A simulated selector cannot admit a physical backend");
        require(events==std::vector<int>{-2,255},"Backend change operated the selector");
        transmitter_shutdown_for_process_exit();
        return 0;
    }
    if (scenario=="callback-replacement") {
        std::promise<void> dispatch,unblock;
        auto release_callback=unblock.get_future();
        std::atomic<unsigned> starts{},completions{};
        transmitter_set_callbacks([&](auto event,auto,const auto &,double){
            if (event==WsprTransmissionCallbackEvent::STARTING && ++starts==1) {
                dispatch.set_value();
                (void)release_callback.wait_for(5s);
            }
            if (event==WsprTransmissionCallbackEvent::COMPLETE) ++completions;
        });
        config.mode=ModeType::QRSS;config.transmit=true;
        require(start_non_wspr_transmission_now_for_test(config),"First scheduled epoch refused");
        require(dispatch.get_future().wait_for(2s)==std::future_status::ready,"Missing scheduled callback");
        const auto timeout=Clock::now()+2s;
        while (selector_status()["output"]["owned"]==true && Clock::now()<timeout) std::this_thread::sleep_for(1ms);
        const auto request=current_controller_request_for_test().value();
        const auto legacy=current_transmission_request_for_test();
        wsprTransmitter.configureExecution(request,legacy);
        require(selector_status()["output"]["owned"]==true,"Unlaunched reservation missing");
        wsprTransmitter.configureExecution(request,legacy);
        unblock.set_value();
        wsprTransmitter.startAsync();
        const auto done=Clock::now()+2s;
        while (!completions && Clock::now()<done) std::this_thread::sleep_for(1ms);
        transmitter_shutdown_for_process_exit();
        require(starts==2 && completions==1,"A delayed terminal callback crossed epochs");
        require(std::count(events.begin(),events.end(),250)==2 &&
                std::count(events.begin(),events.end(),-1)==2,"Replacing a staged job switched the circuit");
        return 0;
    }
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
    if (scenario=="tail-stop" || scenario=="tail-shutdown") {
        const auto until=Clock::now()+2s;
        while (Clock::now()<until && selector_status()["output"]["cleanup_pending"]!=true)
            std::this_thread::sleep_for(1ms);
        require(selector_status()["output"]["cleanup_pending"]==true,"No post-RF tail");
        auto replacement=rf;
        replacement.trace_path=std::string(root)+"/replaced.json";
        bool rejected=false;
        try {wsprTransmitter.selectBackend(wsprrypi::BackendKind::SIMULATED,{},replacement);}
        catch(const std::runtime_error &) {rejected=true;}
        require(rejected && selector_status()["output"]["owned"]==true,"Backend replaced during tail");
        const auto start=Clock::now();
        if (scenario=="tail-stop") transmitter_stop_and_join();
        else transmitter_shutdown_for_process_exit();
        std::lock_guard lock(log_mutex);
        const std::vector<int> expected = scenario=="tail-stop" ? std::vector<int>{-2,255,-2,250,-1,-2,255}
            : std::vector<int>{-2,255,-2,250,-1,-2,255,-2,255};
        require(Clock::now()-start<800ms && events==expected,"Tail did not release on Stop or shutdown");
        return 0;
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
        else if (scenario=="live-apply") require(events==std::vector<int>{-2,246,-1,-2,255},"Next job used the wrong filter");
        else require(events==std::vector<int>{-2,255,-2,250,-1,-2,255},"Unexpected selector and PTT order");
    }
    transmitter_shutdown_for_process_exit();
    std::cout << "PASS selector startup, " << scenario << ", and teardown\n";
    return 0;
} catch(const std::exception &error) {std::cerr<<error.what()<<'\n';return 1;}
