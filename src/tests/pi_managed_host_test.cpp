// SPDX-License-Identifier: MIT
#include "pi_managed_host.hpp"
#include "pi_board_guard.hpp"
#include "arg_parser.hpp"
#include "local_output/runtime.hpp"
#include "config_handler.hpp"
#include "config_handler_serialization.hpp"
#include "controller_runtime.hpp"
#include "scheduling.hpp"
#include "recurrence_admission.hpp"
#include "pi_output_control.hpp"
#include "NativeExecution/include/native_execution/inhibited_rf_engine.hpp"
#include <filesystem>
#include <fstream>
#include <future>
#include <iostream>
#include <thread>
#include <sys/stat.h>
#include <unistd.h>
using namespace wsprrypi;
using namespace wsprrypico::native_execution;
using Json=nlohmann::json;
namespace {
void check(bool value,const char *message){if(!value)throw std::runtime_error(message);}
template<class F>void refuses(F action){bool denied=false;try{action();}catch(...){denied=true;}check(denied,"Expected lifecycle refusal");}
void put(const std::string &path,const std::string &value){std::ofstream file(path);file<<value;file.close();check(bool(file)&&!chmod(path.c_str(),0600),"Private fixture file");}
std::string bytes(const std::string &path){std::ifstream file(path);return {std::istreambuf_iterator<char>(file),{}};}
Json fixture(const std::string &ini){
    testing::set_pi_private_state_path(ini+".ledger");
    init_default_config();set_scheduler_execution_suppressed_for_test(true);set_patch_all_from_web_runtime_apply_suppressed_for_test(true);
    config.use_ini=true;config.ini_filename=ini;config.transmit=false;config.simulated_backend_override=true;config.transmit_backend=TransmitBackendKind::SIMULATED;
    config.callsign="AA0NT";config.grid_square="EM18";config.power_dbm=20;config.frequencies="20m";
    config.wspr.callsign=config.callsign;config.wspr.grid_square=config.grid_square;config.wspr.power_dbm=config.power_dbm;config.wspr.frequencies=config.frequencies;
    resolve_backend_specific_config(config);config_to_json();jConfig["Operation"]["Transmit Backend"]="gpio";
    put(ini,"; host fixture\n[Security]\nPrivileged Network Safety = enforced\n");iniFile.set_filename(ini);
    iniFile.set_raw_passthrough_keys({{"Security","Privileged Network Safety"}});json_to_ini();return jConfig;
}
class TestClock final:public Clock {public:ClockSnapshot snapshot() const override{return {ClockState::Synchronized,1000000000000ULL,10000000000ULL,1000,0,LeapState::Normal,std::nullopt};}};
class TestIdentity final:public IdentitySource {public:std::string new_boot_id() override{return std::string(32,'1');}};
Json view(PiManagedHost &host){const auto result=host.recovery({"GET","/api/control/v1/host/configuration-recovery"},true);check(result.status==200,"Closed recovery view");return Json::parse(result.body);}
BrowserRequest save(const Json &current,Json configuration){
    check(!configuration.contains("Unknown Section")&&!configuration.contains("Unknown Server"),"Recovery uses only the current settings projection");
    Json command{{"contract","Wsprry-Control/1"},{"schema","configuration-recovery-save"},{"binding",current["binding"]},
        {"capability_revision",current["capability_revision"]},{"operation_id",std::string(32,'e')},
        {"expected_revision",current["revision"]},{"configuration",configuration}};
    return {"PUT","/api/control/v1/host/configuration-recovery",command.dump(),"\""+current["revision"].get<std::string>()+"\"",true};
}
}
int main(){
 try{
    char pattern[]="/tmp/pi-managed-host-XXXXXX";const auto directory=mkdtemp(pattern);check(directory,"Private fixture directory");const std::string root=directory;
    struct Remove{std::string path;~Remove(){std::filesystem::remove_all(path);}} remove{root};
    const std::string self(32,'a'),boot(32,'c');const auto ini=root+"/host.ini";const auto valid=fixture(ini);
    TestClock clock;TestIdentity identity;InhibitedRfEngine engine;JobService jobs(clock,engine,identity);PiOutputAuthority authority(jobs,false);
    const auto observe=[&]()->std::optional<PiManagementObservation>{const auto current=authority.management_snapshot(self);return PiManagementObservation{
        self,current.first,current.second,[&]{return authority.begin_configuration();},[&]{authority.end_configuration();}};};
    auto invalid=valid;invalid["CW"]["Fade Shape"]="invalid";
    invalid["CW Profiles"]={{"Last","QRSS"},{"FSKCW",valid.at("CW")},{"DFCW",valid.at("CW")}};
    invalid["CW Profiles"]["FSKCW"]["Message"]="RECOVER FSK";
    invalid["CW Profiles"]["DFCW"]["Message"]="RECOVER DF";
    invalid["Operation"]["Web Port"]=32123;invalid["Operation"]["Socket Port"]=32124;
    put(ini,serialize_config_ini_projection_for_management(invalid));
    {
        PiManagedHost host(ini,self,boot,observe);host.prepare();
        refuses([&]{host.prepare();});refuses([&]{host.hold_output();});
        std::string error;check(!load_json(ini,&error,nullptr),"Invalid input does not publish configuration");
        config.web_port=31415;config.socket_port=31416;host.restore_recovery_listener_ports();
        check(config.web_port==32123&&config.socket_port==32124&&!config.transmit,"Only valid saved listener ports survive rejected transmitter configuration");
        host.parsed();
        check(host.state()==PiHostReadiness::ConfigurationRecovery&&!pi_management_ready()&&!controller_only_mode(),"Recovery remains the transmitter role with closed admission");
        check(!host.retry_saved_configuration()&&host.management({"GET","/api/control/v1/targets/"+self+"/context"},true).status==503,
            "Unchanged failed input is not retried and an idle fixture authority cannot bypass startup");
        const BrowserRequest readiness{"GET","/api/control/v1/host/readiness"};
        std::vector<std::future<PicoHttpResponse>> polls;
        bool completed = true;
        {
            std::scoped_lock held(test_tone_lifecycle_mutex(), config_update_mutex());
            for (int i = 0; i < 8; ++i)
                polls.push_back(std::async(std::launch::async, [&]{ return host.recovery(readiness,true); }));
            const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(5);
            for (auto &poll : polls)
                completed = (poll.wait_until(deadline) == std::future_status::ready) && completed;
        }
        check(completed,"Readers finish while recovery writer locks remain held");
        for (auto &poll : polls) {
            const auto response = poll.get();
            const auto doc = Json::parse(response.body);
            check(response.status==200 && doc["boot_id"]==boot && doc["device_id"]==self &&
                doc["state"]=="configuration_recovery" && doc["recovery_editable"]==true,
                "Concurrent reads share the current boot-bound recovery observation");
        }
        check(!host.consume_configuration_signal(),"Recovery signal begins clear");
        const auto before=get_public_config_snapshot();const auto request=save(view(host),config_handler_serialization::saved_configuration_from_internal_json(valid));
        const auto unchanged=bytes(ini);
        board::state=board::State::Changed;
        check(host.recovery(request,true).status==400 && !host.consume_configuration_signal() &&
            !host.retry_saved_configuration() && bytes(ini)==unchanged,
            "Ordinary recovery cannot accept a changed Pi");
        board::state=board::State::Unavailable;
        check(host.recovery(request,true,true).status==400 && bytes(ini)==unchanged,
            "Explicit confirmation cannot override an unavailable board identity");
        board::state=board::State::Normal;
        const auto response=host.recovery(request,true);check(response.status==200&&get_public_config_snapshot()==before&&!pi_management_ready(),
            "Explicit recovery save persists without activating runtime or output");
        check(host.consume_configuration_signal()&&!host.consume_configuration_signal(),"Accepted recovery signals one saved readback without polling");
        const auto saved_bytes=bytes(ini);
        check(saved_bytes.find("RECOVER FSK")!=std::string::npos &&
              saved_bytes.find("RECOVER DF")!=std::string::npos,
              "Recovery must retain the on-disk inactive profiles even before runtime adoption");
        for(auto *gate:{&test_tone_lifecycle_mutex(),&config_update_mutex()}){
            std::unique_lock held(*gate);
            bool adopted=true;
            std::thread retry([&]{adopted=host.retry_saved_configuration();});retry.join();
            held.unlock();
            check(!adopted&&host.state()==PiHostReadiness::ConfigurationRecovery&&!pi_management_ready()&&bytes(ini)==saved_bytes,
                "Contended automatic readback neither adopts nor writes saved configuration");
            check(host.consume_configuration_signal()&&!host.consume_configuration_signal(),
                "Each contended readback retains exactly one notification for the next recovery poll");
        }
        check(host.retry_saved_configuration()&&host.state()==PiHostReadiness::Starting&&!pi_management_ready(),
            "One new saved revision automatically passes owning-parser readback while native admission stays closed");
        check(!host.retry_saved_configuration(),"Saved readback is not a poll-write or repeated startup loop");
        check(jConfig.at("CW Profiles")==invalid.at("CW Profiles")&&!config.transmit,
              "Recovered inactive profiles survive runtime readback without enablement");
        host.activate([&](const auto &action){check(authority.begin_configuration(),"Native fixture configuration reservation");struct End{PiOutputAuthority &authority;~End(){authority.end_configuration();}} end{authority};action();});
        check(host.state()==PiHostReadiness::Ready&&pi_management_ready()&&host.recovery(request,true).body==response.body,
            "Explicit native activation opens readiness and retains the exact earlier save receipt");
        check(host.management({"GET","/api/control/v1/targets/"+self+"/context"},true).status==200,
            "Native management becomes available only after readiness");
        const auto rejected=host.recovery(save(view(host),config_handler_serialization::saved_configuration_from_internal_json(valid)),false);
        check(rejected.status==403&&!host.consume_configuration_signal(),"Rejected recovery cannot signal a parser retry");
        check(host.management({"GET","/api/control/v1/targets/"+self+"/operations/"+std::string(32,'e')},true).body==response.body,
            "A fresh management context can retrieve the earlier recovery receipt");
        put(ini+".replacement",bytes(ini));check(!rename((ini+".replacement").c_str(),ini.c_str()),"External equal-byte replacement");
        host.poll_readiness();
        const auto after_failure = Json::parse(host.recovery(readiness,true).body);
        check(after_failure["state"]=="storage_recovery" && after_failure["recovery_editable"]==false,
            "An owner health check withdraws published readiness after external storage replacement");
        check(host.state()==PiHostReadiness::StorageRecovery&&!pi_management_ready()&&!host.retry_saved_configuration(),
            "Unverifiable initialized input is a storage hold, never another automatic adoption");
    }
    const auto blocked=root+"/output.ini";const auto blocked_config=fixture(blocked);
    {
        PiManagedHost host(blocked,self,boot,observe);host.prepare();std::string error;check(load_json(blocked,&error,nullptr),"Valid output-hold fixture");host.parsed();host.hold_output();
        check(host.state()==PiHostReadiness::OutputRecovery&&!pi_management_ready()&&!controller_only_mode(),"Output failure cannot select controller-only or open admission");
        refuses([&]{host.activate([](const auto &action){action();});});
        check(host.recovery(save(view(host),config_handler_serialization::saved_configuration_from_internal_json(blocked_config)),true).status==503,
            "A configuration save cannot clear native output uncertainty");
    }
    put(blocked+".managed-settings.json","{corrupt initialized history");
    {
        PiManagedHost host(blocked,self,boot,observe);host.prepare();host.parsed();
        check(host.state()==PiHostReadiness::StorageRecovery&&!pi_management_ready()&&!view(host)["writable"].get<bool>(),"Corrupt history keeps protected read-only recovery available");
        refuses([&]{validate_config_ini_input(blocked);});
    }
    const auto policy_ini=root+"/policy.ini";fixture(policy_ini);
    bool uncertain=true;Json installed;
    const auto policy_observe=[&]()->std::optional<PiManagementObservation>{
        auto current=observe();current->authority.output_unknown=uncertain;return current;
    };
    {
        PiManagedHost host(policy_ini,self,boot,policy_observe);host.prepare();std::string error;
        check(load_json(policy_ini,&error,nullptr),"Saved local policy is valid");host.parsed();
        check(legacy_recurrence_admission()==LegacyRecurrenceAdmission::Held,"First native policy cannot run the old scheduler before handover");
        host.activate([](const auto &action){action();});
        const auto reply=host.management({"GET","/api/control/v1/targets/"+self+"/migration"},true);
        check(reply.status==200&&Json::parse(reply.body)["state"]=="legacy"&&legacy_recurrence_admission()==LegacyRecurrenceAdmission::Held,
            "Unknown output preserves authority while mandatory migration stays held");
    }
    uncertain=false;
    const auto original_policy=bytes(policy_ini);
    {
        PiManagedHost host(policy_ini,self,boot,policy_observe);host.prepare();std::string error;
        check(load_json(policy_ini,&error,nullptr),"Held policy can be read on a safe restart");host.parsed();host.activate([](const auto &action){action();});
        const auto prefix="/api/control/v1/targets/"+self+"/";
        const auto read=[&](const char *resource){const auto reply=host.management({"GET",prefix+resource},true);check(reply.status==200,"Policy resource read");return Json::parse(reply.body);};
        installed=read("settings");
        check(read("migration")["state"]=="staged"&&legacy_recurrence_admission()==LegacyRecurrenceAdmission::Held,
            "An INI migration source stays held until SQLite owns the schedule");
        check(!config.transmit&&installed["saved"]["configuration"]["Operation"]["Transmit"]==false&&
            !installed["saved"]["scheduling"].contains("enabled")&&bytes(policy_ini)==original_policy,
            "Inspecting the migration source preserves the idle transmitter and the saved INI");
    }
    {
        PiManagedHost host(policy_ini,self,boot,policy_observe);host.prepare();std::string error;
        check(load_json(policy_ini,&error,nullptr),"Enabled native policy survives restart");host.parsed();host.activate([](const auto &action){action();});
        const auto reply=host.management({"GET","/api/control/v1/targets/"+self+"/settings"},true);
        const auto saved=Json::parse(reply.body);
        check(reply.status==200&&saved["saved"]==installed["saved"]&&saved["revision"]==installed["revision"]&&
            legacy_recurrence_admission()==LegacyRecurrenceAdmission::Held,
            "Reopening the migration source retains its saved settings, revision, and output hold");
    }
    check(!config.transmit&&!authority.snapshot().remote.owner_id&&!authority.snapshot().remote.output_active,"Fixture never enabled or acquired RF");
    std::cout<<"PASS: process-owned protected recovery, staged save, automatic saved readback, explicit native readiness, durable receipt continuity, unchanged-input retry bound, output/storage holds, and no controller-role fallback\n";
 }catch(const std::exception &error){std::cerr<<error.what()<<'\n';return 1;}
}
