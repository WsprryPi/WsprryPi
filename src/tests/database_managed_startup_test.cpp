// SPDX-License-Identifier: MIT
#include "runtime_config_bridge.hpp"
#include "firmware_mutation.hpp"
#include "firmware_hold.hpp"
#include "application_control/advanced_runtime.hpp"
#include "application_storage/application_state.hpp"
#include "application_storage/sqlite_catalog.hpp"
#include "config_handler.hpp"
#include "pi_band_selector_domain.hpp"
#include "local_output/runtime.hpp"
#include "pi_band_selector_hardware.hpp"
#include "wspr_transmit.hpp"
#include "config_handler_serialization.hpp"
#include "scheduling.hpp"
#include "privileged_network_managed_ini.hpp"
#include "privileged_network_runtime.hpp"
#include "device_management/pi_managed_startup.hpp"
#include "software_child_process.hpp"
#include <atomic>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
using namespace wsprrypi;
namespace {
void check(bool value,const char *message){if(!value)throw std::runtime_error(message);}
template<class F>void refuses(F action){bool rejected=false;try{action();}catch(...){rejected=true;}check(rejected,"Expected startup refusal");}
void put(const std::string &path,const std::string &bytes){std::ofstream out(path);out<<bytes;out.close();check(bool(out)&&!chmod(path.c_str(),0600),"Private source fixture");}
}
int main(int argc,char **argv){
    try {
        if(argc==5&&std::string(argv[1])=="--crash-native-migration") {
            const std::string source=argv[2],destination=argv[3],self(32,'a');
            nlohmann::json internal;std::ifstream input(argv[4]);input>>internal;
            init_default_config();config.simulated_backend_override=true;config.transmit_backend=TransmitBackendKind::SIMULATED;
            config.use_ini=true;config.ini_filename=source;config.transmit=false;
            const auto capture=[&]{
                DeviceCatalog catalog(source+".devices.json");PiManagedStore owner(source,self,catalog.pi_management_anchor(self,{}));
                owner.recover();return owner.database_import_image(internal,{});
            };
            const auto validate=[&](std::shared_ptr<SqliteStateStore> candidate){
                DeviceCatalog catalog(sqlite_catalog_storage(candidate));PiManagedStore owner(candidate,catalog.pi_management_anchor(self,{}));
                owner.bind_recurrence_storage({},true);owner.recover();
                check(owner.settings()["configuration"]==config_handler_serialization::saved_configuration_from_internal_json(internal),"Native child candidate validates");
            };
            migrate_application_state(destination,self,StateRole::Pi,source,capture,validate,
                [](auto point){if(point==StateMigrationPoint::SourceRetired)_exit(73);});
            return 75;
        }
        if(argc!=2&&!(argc==3&&std::string(argv[2])=="--native"))return 2;
        const bool native=argc==3;
        char pattern[]="/tmp/database-managed-startup-XXXXXX";
        const auto temporary=mkdtemp(pattern);check(temporary,"Private fixture root");
        const auto root=std::filesystem::canonical(temporary).string();
        struct Remove{std::string path;~Remove(){std::filesystem::remove_all(path);}}remove{root};
        const auto source=root+"/source.ini";const std::string self(32,'a');
        init_default_config();set_scheduler_execution_suppressed_for_test(true);
        set_patch_all_from_web_runtime_apply_suppressed_for_test(true);
        config.use_ini=true;config.ini_filename=source;config.transmit=false;
        config.simulated_backend_override=true;config.transmit_backend=TransmitBackendKind::SIMULATED;
        config.callsign="AA0NT";config.grid_square=native?"EM18":"ZZ99";config.power_dbm=20;config.frequencies="20m";
        resolve_backend_specific_config(config);config_to_json();
        jConfig["CW Profiles"]={{"Last","QRSS"},{"FSKCW",jConfig.at("CW")},{"DFCW",jConfig.at("CW")}};
        jConfig["CW Profiles"]["FSKCW"]["Message"]="FSK STORED";
        jConfig["CW Profiles"]["DFCW"]["Message"]="DF STORED";
        const auto internal=jConfig;
        const auto profiles=internal.at("CW Profiles");
        const auto bytes=serialize_config_ini_projection_for_management(internal);
        put(source,bytes);put(source+".stock",bytes);
        PiManagedStore::DatabaseImportImage image;
        {
            DeviceCatalog catalog(source+".devices.json");
            PiManagedStore owner(source,self,catalog.pi_management_anchor(self,{}));
            owner.recover();owner.prepare_installation(false);
            nlohmann::json vectors;std::ifstream input(argv[1]);input>>vectors;
            nlohmann::json request;
            for(const auto &entry:vectors.at("cases"))
                if(entry.at("name")=="P209 complete recovery save")request=entry.at("value");
            check(request.is_object(),"Current complete recovery fixture");
            request["binding"]["device_id"]=self;
            request["configuration"]=config_handler_serialization::saved_configuration_from_internal_json(internal);
            request["expected_revision"]=owner.recovery_revision();
            PiManagedStore::Operation setup{self,"1","/api/control/v1/host/configuration-recovery",request};
            owner.persist_recovery(internal,[]{},setup);
            if(native) {
                nlohmann::json enable;
                for(const auto &entry:vectors.at("cases"))
                    if(entry.value("family",std::string{})=="target-enable"&&entry.value("valid",false)) {enable=entry.at("value");break;}
                check(enable.is_object(),"Current enable fixture");
                enable["binding"]["device_id"]=self;enable["operation_id"]=std::string(32,'8');
                enable["expected_revision"]=owner.settings()["revision"];
                enable["candidate_digest"]=owner.settings()["candidate_digest"];
                owner.persist_scheduling({self,"1","/api/control/v1/targets/"+self+"/enable",enable},true);
                check(owner.recurrence_authority()["state"]=="native"&&owner.recurrence_progress()&&!config.transmit,
                    "Source native progress initialized through real owner without output permission");
            }
            image=owner.database_import_image(internal,{});
        }
        const auto destination=root+"/database";
        const auto capture=[&]{
            DeviceCatalog catalog(source+".devices.json");
            PiManagedStore owner(source,self,catalog.pi_management_anchor(self,{}));
            owner.recover();return owner.database_import_image(internal,{});
        };
        const auto validate=[&](std::shared_ptr<SqliteStateStore> candidate){
            DeviceCatalog catalog(sqlite_catalog_storage(candidate));
            PiManagedStore owner(candidate,catalog.pi_management_anchor(self,{}));
            owner.bind_recurrence_storage({},true);owner.recover();
            check(owner.settings()["configuration"]==config_handler_serialization::saved_configuration_from_internal_json(internal),
                "Actual native owner validates the migrated complete settings/receipt/authority image");
        };
        if(native) {
            const auto input_file=root+"/native-input.json";put(input_file,internal.dump());
            const auto child=testing::launch_software_child(argv[0],{"--crash-native-migration",source,destination,input_file});
            check(testing::wait_software_child(child)==73,
                "Native migration interrupted after retiring INI and copying real execution progress");
            refuses([&]{open_application_state(destination,self,StateRole::Pi);});
        }
        auto database=migrate_application_state(destination,self,StateRole::Pi,source,capture,validate);
        check(bool(image.progress_bytes)==native&&
            std::filesystem::exists(database->directory()+"/configuration.recurrence-progress.json")==native,
            "Independent native execution progress relocates only when present in the admitted source");
        check(!std::filesystem::exists(source)&&!std::filesystem::exists(source+".sqlite-migrated")&&
            !std::filesystem::exists(destination+"/source-configuration"),"Real native migration retires active INI without a backup");
        ApplicationStateSelection selected(database);
        if(!native){
            DeviceCatalog catalog(sqlite_catalog_storage(database));
            PiManagedStore old(database,catalog.pi_management_anchor(self,{}));
            old.bind_recurrence_storage({},true);old.recover();
            auto previous=internal;
            previous["Operation"]["Transmit"]=true;
            previous["Operation"]["Enable on Boot"]="Always";
            old.persist(previous,[]{});
            check(old.settings().at("scheduling").at("enabled")==false,"Pre-change 4.x fixture has an independently disabled schedule");
        }
        const auto name=application_configuration_namespace();
        {
            PiManagedStartup owner(database);owner.prepare();
            check(!owner.admission_ready()&&!owner.configuration_validated(),"Recovery alone does not admit local output");
            refuses([&]{owner.activate([](const auto &action){action();});});
            std::string error;
            check(load_json(name,&error,nullptr),error.c_str());
            if(!native){
                const auto saved=owner.store().settings();
                check(!config.transmit&&saved["configuration"]["Operation"]["Transmit"]==false&&
                    saved["configuration"]["Operation"]["Enable on Boot"]==(std::getenv("WSPRRYPI_UPGRADE_IDLE")?"Always":"Follow")&&saved["scheduling"]["enabled"]==true,
                    "Disabled 4.x schedule converts to Transmit off before startup policy or output admission");
            }
            check(owner.configuration_validated()&&!owner.admission_ready(),"Validation remains separate from activation");
            check(owner.draft().has_value(),"Saved database draft is observed without file parsing");
            bool interrupt_save=false;
            std::optional<wsprrypi::testing::FirmwareHold> late_hold;
            unsigned gates=0;
            bool refuse_before_save=false, lose_response=false;
            owner.activate([&](const auto &action){
                ++gates;
                if(interrupt_save)late_hold.emplace();
                if (refuse_before_save) throw std::runtime_error("Fixture refused admission");
                action();
                if (lose_response) throw std::runtime_error("Fixture lost save acknowledgement");
            });
            check(owner.admission_ready(),"Explicit startup activation opens only owner readiness");
            const auto check_profiles=[&] {
                const auto saved=database_configuration_input().settings;
                check(saved.private_settings.cw_profiles==profiles &&
                      saved.configuration.at("Operation").at("Mode")==internal.at("Operation").at("Mode"),
                      "Shared writes preserve the migrated profile bank and selected mode");
            };
            check_profiles();
            if (!native) {
                const auto saved=database_configuration_input().settings.configuration;
                check(saved["WSPR"]["Grid Square"]=="ZZ99" && !config.transmit,
                    "Disabled migrated station retains its original grid until edited");
                patch_all_from_web({{"WSPR",{{"Grid Square","EM18"}}}});
                const auto edited=database_configuration_input().settings.configuration;
                check(edited["WSPR"]["Grid Square"]=="EM18" && edited["Operation"]["Transmit"]==false,
                    "Operator can save a valid grid while remaining idle");
            }
            const auto before_patch=database->snapshot();
            interrupt_save=true;
            refuses([&]{patch_all_from_web({{"CW",{{"Message","HYBRID SQL SETTINGS"}}}});});
            check(late_hold && database->snapshot()==before_patch && owner.admission_ready(),
                  "Firmware hold after validation preserves SQLite records and owner readiness");
            late_hold.reset();
            interrupt_save=false;
            patch_all_from_web({{"CW",{{"Message","HYBRID SQL SETTINGS"}}}});
            check(gates>0&&owner.store().settings()["configuration"]["CW"]["Message"]=="HYBRID SQL SETTINGS",
                "Production local save uses the native lifecycle gate and SQL owner");
            check(database_configuration_input().settings.configuration["CW"]["Message"]=="HYBRID SQL SETTINGS",
                "Runtime, saved configuration and managed settings agree");
            check(!owner.draft(),"Successful save retires earlier draft observation");
            const auto debug=database_configuration_input().settings.private_settings.debug_logging;
            const auto before_write=database_configuration_input().record_revision;
            const LocalRequest write{LocalOperation::SettingsWrite,{{"expected_revision",before_write},
                {"changes",{{"Meta.debug_logging",!debug}}}}};
            {
                wsprrypi::testing::FirmwareHold hold;
                bool busy=false;
                try{backend_local_request(database,LocalPeer::Administrator,write,{});}
                catch(const LocalCommandRefused &error){busy=error.reason()==LocalRefusal::Busy;}
                check(busy && database_configuration_input().record_revision==before_write &&
                      database_configuration_input().settings.private_settings.debug_logging==debug,
                      "Firmware hold blocks the administrator before publication");
            }
            {
                interrupt_save=true;
                bool busy=false;
                try{backend_local_request(database,LocalPeer::Administrator,write,{});}
                catch(const LocalCommandRefused &error){busy=error.reason()==LocalRefusal::Busy;}
                check(late_hold && busy && database_configuration_input().record_revision==before_write,
                      "Late maintenance refuses validated administrator settings");
                late_hold.reset();
                interrupt_save=false;
            }
            backend_local_request(database,LocalPeer::Administrator,write,{});
            check(database_configuration_input().settings.private_settings.debug_logging!=debug,
                  "Advanced logging change committed");
            check_profiles();
            persist_owned_advanced_settings(database_configuration_input().record_revision,
                                            {{"Meta.debug_logging",debug}});
            const auto policy_file=root+"/apache-policy.conf";put(policy_file,"previous policy\n");
            initialize_privileged_network_runtime("enforced");
            const auto gates_before=gates;
            unsigned reloads=0;bool fail_next_reload=false;
            PrivilegedNetworkAdmin admin({name,policy_file,"/fixture/apache","/fixture/systemctl"},
                [&](const auto &arguments){
                    if(arguments.at(0)=="/fixture/apache")return true;
                    check(arguments==std::vector<std::string>{"/fixture/systemctl","reload","apache2"},"Only mocked service operations");
                    ++reloads;if(fail_next_reload){fail_next_reload=false;return false;}return true;
                },{},managed_network_settings_io());
            check(admin.apply("insecure-disabled").applied()&&
                database_configuration_input().settings.private_settings.network_safety==SavedNetworkSafety::InsecureDisabled&&
                gates==gates_before,"Typed private policy save bypasses RF reservation and creates no INI");
            const auto stable_revision=database_configuration_input().record_revision;
            check(admin.apply("insecure-disabled").applied()&&database_configuration_input().record_revision==stable_revision,
                "Reapplying the same policy needs no database write");
            fail_next_reload=true;
            check(admin.apply("enforced").status==PrivilegedNetworkTransactionStatus::reload_failed_rolled_back&&
                database_configuration_input().settings.private_settings.network_safety==SavedNetworkSafety::InsecureDisabled&&
                gates==gates_before&&reloads==4,"Reload failure restores the prior SQL policy through its owner");
            refuses([&]{persist_owned_network_safety_setting(stable_revision,false);});
            const auto runtime=jConfig;jConfig["CW"]["Message"]="UNSAVED RUNTIME";
            {
                FirmwareMutation late(+[]() noexcept{return true;});
                const auto before_stop=database->record(StateRecord::ManagedSettings).record_revision;
                persist_runtime_transmit_disabled();
                check(database->record(StateRecord::ManagedSettings).record_revision!=before_stop &&
                      database_configuration_input().settings.configuration["Operation"]["Transmit"]==false &&
                      FirmwareMutation::blocked(),"An accepted Stop still persists disable during maintenance");
            }
            check_profiles();
            jConfig=runtime;
            check(database_configuration_input().settings.configuration["CW"]["Message"]=="HYBRID SQL SETTINGS"&&
                database_configuration_input().settings.private_settings.network_safety==SavedNetworkSafety::InsecureDisabled,
                "Stop excludes transient runtime edits and preserves private policy");
            // A failed activation can leave a cleanup write running after this scope exits.
            struct SelectorFixture {
                std::atomic<unsigned> writes{0};
                std::atomic<bool> reject_next_write{false};
            };
            const auto fixture = std::make_shared<SelectorFixture>();
            pi_selector::set_selector_simulation_fixture({
                [fixture](std::uint8_t,auto,const auto &) {
                    ++fixture->writes;
                    return !fixture->reject_next_write.exchange(false);
                },
                [](bool on) { return !on; },true,{}});
            pi_selector::bind_outputs(config,wsprTransmitter);
            wsprTransmitter.selectBackend(BackendKind::SIMULATED);
            check(run_startup_quiesce_gate_for_test(config),"Simulated backend confirms RF idle");
            auto view = local_band_selector_settings();
            auto selector = view.at("band_selector");
            auto ptt = view.at("ptt");
            const auto save_selector = [&](const auto &revision) {
                return persist_owned_band_selector({{"expected_revision",revision},{"band_selector",selector},{"ptt",ptt}});
            };
            selector["route"]="i2c";
            selector["adapter"]={{"bus",999}};
            selector["address"]=32;selector["speed"]={{"adapter",selector["adapter"]},{"hz",100000},{"source","declared"}};
            selector["idle"]=0;selector["binary"]["20m"]=0;
            ptt={{"enabled",true},{"pin",21},{"active_high",true}};
            selector["confirmation"]=pi_selector::confirmation_for(selector,ptt);
            pi_selector::domain().restart.store(true);
            check(local_band_selector_settings().at("edit_blocked")=="Restart WsprryPi to resolve the existing output hold.",
                  "Restart hold explains the required action");
            pi_selector::domain().restart.store(false);
            pi_selector::domain().rf_quiesced.store(false);
            check(!local_band_selector_settings().at("edit_blocked").get<std::string>().empty(),
                  "Disabled transmission does not prove RF inactivity");
            refuses([&]{save_selector(view.at("revision"));});
            pi_selector::domain().rf_quiesced.store(true);
            config.transmit=true;
            check(local_band_selector_settings().at("edit_blocked")=="Disable transmissions to edit band selection.",
                  "Enabled transmission explains the lock");
            refuses([&]{save_selector(view.at("revision"));});
            check(fixture->writes.load()==0,"Enabled but idle must refuse before output or storage");
            config.transmit=false;
            const auto saved_schedule = owner.store().settings().at("scheduling");
            if (native) check(saved_schedule.at("enabled")==true,"Native fixture retains its enabled schedule");
            check(local_band_selector_settings().at("edit_blocked")=="","Disabled, idle Pi allows editing with its saved schedule intact");
            {
                interrupt_save=true;
                refuses([&]{save_selector(view.at("revision"));});
                check(late_hold && local_band_selector_settings()==view && !fixture->writes.load(),"Selector unchanged on late maintenance");
                late_hold.reset();
                interrupt_save=false;
            }
            refuse_before_save=true;
            refuses([&]{save_selector(view.at("revision"));});
            refuse_before_save=false;
            check(local_band_selector_settings()==view && !pi_selector::domain().restart.load(),
                "Pre-admission refusal leaves both settings and the gate unchanged");
            lose_response=true;
            refuses([&]{save_selector(view.at("revision"));});
            lose_response=false;
            const auto committed=local_band_selector_settings();
            const auto revision=committed.at("revision").get<std::string>();
            check(committed.at("band_selector")==selector && committed.at("ptt")==ptt &&
                revision!=view.at("revision").get<std::string>(),"After a lost acknowledgement both fields read back at the new revision");
            check(committed["status"]["active"]==selector && committed["status"]["active_ptt"]==ptt &&
                !pi_selector::domain().restart.load() && fixture->writes.load()==1,"Lost response leaves one confirmed activation");
            check(save_selector(revision)==revision,"Identical save preserves record revision");
            check(owner.store().settings().at("scheduling")==saved_schedule && !config.transmit,
                "Applying band selection preserves the saved schedule and leaves Transmit off");
            refuses([&]{save_selector(view.at("revision"));});
            check(local_band_selector_settings().at("ptt")==ptt,"PTT and selector committed together");
            check(!owner.store().settings()["configuration"].contains("band_selector"),"Private selector never enters the shared contract");
            patch_all_from_web({{"CW",{{"Message","UNRELATED"}}}});
            check(database_configuration_input().settings.private_settings.band_selector==selector,"Unrelated save preserves the selector");
            check_profiles();
            refuses([&]{patch_all_from_web({{"Operation",{{"Amp Pin",22}}}});});
            view=local_band_selector_settings();
            selector["route"]="native";ptt["enabled"]=false;selector["confirmation"]=nullptr;
            save_selector(view.at("revision"));
            check(!pi_selector::domain().restart.load() && pi_selector::uses_native() &&
                !config.transmit,"Returning to native activates the saved route with output disabled");
            for (const auto *route : {"manual","i2c","manual","native","i2c","native"}) {
                selector["route"]=route;
                selector["confirmation"]=selector["route"]=="i2c" ? pi_selector::confirmation_for(selector,ptt) : nlohmann::json(nullptr);
                save_selector(local_band_selector_settings()["revision"]);
                check(local_band_selector_settings()["status"]["active"]==selector && !config.transmit,"Live transition readback");
            }
            selector["route"]="i2c";
            selector["confirmation"]=pi_selector::confirmation_for(selector,ptt);
            fixture->reject_next_write=true;
            refuses([&]{save_selector(local_band_selector_settings()["revision"]);});
            auto failed=local_band_selector_settings();
            check(failed["band_selector"]==selector && failed["status"]["active_route"].is_null() &&
                failed["status"]["activation_held"]==true,"Failed activation distinguishes durable and active profiles");
            const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(2);
            while (local_band_selector_settings()["status"]["output"].value("owned",false) &&
                   std::chrono::steady_clock::now()<deadline) std::this_thread::yield();
            check(save_selector(failed["revision"])==failed["revision"].get<std::string>() && !config.transmit &&
                local_band_selector_settings()["status"]["active"]==selector,"Retry reinitializes the exact committed candidate");
            selector["route"]="native"; selector["confirmation"]=nullptr;
            save_selector(local_band_selector_settings()["revision"]);
            const auto repaired=database_configuration_input().settings;
            persist_stock_configuration(true);
            check_profiles();
            check(database_configuration_input().settings==repaired,"Repair preserves every current supported saved field");
            persist_stock_configuration(false);
            const auto reset=database_configuration_input().settings;
            check(reset.configuration["CW"]["Message"]=="HELLO"&&reset.configuration["CW"]["Fade Shape"]=="raised_cosine"&&
                reset.configuration["CW"]["Fade In Ms"]==20&&reset.configuration["CW"]["Fade Out Ms"]==20&&
                reset.configuration["CW"]["Fade Slice Ms"]==2&&reset.configuration["Operation"]["Transmit"]==false&&
                reset.private_settings==PrivateConfiguration{},"Reset uses installed stock defaults and private policy without a stock INI");
        }
        check(!std::filesystem::exists(name)&&!config.transmit,"No INI projection or output was created");
        {
            PiManagedStartup restarted(database);restarted.prepare();std::string error;
            check(load_json(name,&error,nullptr),error.c_str());
            check(restarted.store().settings()["configuration"]["CW"]["Message"]=="HELLO"&&
                !restarted.admission_ready(),"Restart restores exact saved state without activating output");
            if (!native) {
                testing::set_pi_private_state_path(root + "/enable-ledger");
                check(config.transmit_backend == TransmitBackendKind::SIMULATED, "Explicit simulated runtime");
                std::string start_error;
                if (!start_pi_output_runtime(config, &start_error)) throw std::runtime_error(start_error);
                struct StopRuntime { ~StopRuntime() { stop_pi_output_runtime(); } } stop_runtime;
                restarted.activate(pi_with_configuration);
                {
                    const auto saved = native_output_status_json();
                    static thread_local unsigned probes;
                    probes = 0;
                    FirmwareMutation late(+[]() noexcept { ++probes; return true; });
                    check(!reconcile_native_output() && probes == 1 &&
                          native_output_status_json() == saved, "Late hold prevents local output reconciliation");
                }
                ::alarm(15); // Bound a regression that wedges inside a synchronous managed save.
                patch_all_from_web({{"WSPR", {{"Call Sign", "AA0NT"}, {"Grid Square", "EM18"}, {"TX Power", 20}}}});
                const auto before = get_public_config_snapshot();
                const auto durable = database_configuration_input().record_revision;
                const auto prior_settings = database_configuration_input().settings;
                const auto check_permission = [&](bool enabled) {
                    const auto saved = database_configuration_input().settings;
                    check(saved.private_settings.cw_profiles == prior_settings.private_settings.cw_profiles &&
                          saved.configuration.at("Operation").at("Mode") == prior_settings.configuration.at("Operation").at("Mode") &&
                          saved.configuration.at("CW") == prior_settings.configuration.at("CW") &&
                          saved.configuration.at("Operation").at("Transmit") == enabled && config.transmit == enabled,
                          "Permission changes preserve mode and all CW records");
                };
                const auto output = native_output_status_json();
                const nlohmann::json enable{{"Operation", {{"Transmit", true}}}};
                pi_selector::domain().activation_held = true;
                try {
                    patch_all_from_web_revision(enable, before.second, LocalEnableAction::EndNow);
                    throw std::logic_error("Enable ignored selector persistence hold");
                } catch (const std::runtime_error &failure) {
                    check(std::string(failure.what()) == "Band selection activation is incomplete.",
                          failure.what());
                }
                pi_selector::domain().activation_held = false;
                check(database_configuration_input().record_revision == durable &&
                      get_public_config_snapshot() == before && !config.transmit &&
                      native_output_status_json() == output, "Pre-commit refusal preserves saved and live state");
                patch_all_from_web_revision(enable, before.second, LocalEnableAction::EndNow);
                check(config.transmit && database_configuration_input().settings.configuration["Operation"]["Transmit"] == true,
                      "The same managed save succeeds after the hold clears");
                check_permission(true);
                patch_all_from_web({{"Operation", {{"Transmit", false}}}});
                check_permission(false);
                ::alarm(0);
            }
        }
        std::cout<<"PASS: real native startup recovery, SQL parsing, activation gate, hybrid local save and restart without INI\n";
        return 0;
    }catch(const std::exception &error){std::cerr<<error.what()<<'\n';return 1;}
}
