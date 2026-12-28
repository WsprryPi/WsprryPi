// SPDX-License-Identifier: MIT
#include "application_storage/application_state.hpp"
#include "pi_managed_host_runtime.hpp"
#include "pi_recovery_runtime.hpp"
#include <future>
#include <thread>
#include "application_storage/state_migration.hpp"
#include "application_storage/sqlite_catalog.hpp"
#include "config_handler.hpp"
#include "application_storage/state_entry.hpp"
#include "application_storage/migration_source.hpp"
#include "local_output/identity.hpp"
#include "version.hpp"
#include "rp1_output_status.hpp"
#include "web_server_config_http.hpp"
#include "device_management/pi_recovery_service.hpp"
#include "config_handler_serialization.hpp"
#include "recurrence_authority.hpp"
#include "scheduling.hpp"
#include "local_output/runtime.hpp"
#include "device_management/pi_managed_startup.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <unistd.h>
using namespace wsprrypi;
namespace {
void check(bool value,const char *message){if(!value)throw std::runtime_error(message);}
void check_rp1_diagnostics(const std::filesystem::path &root)
{
    auto write = [&](const std::string &name, const std::string &value) {
        std::filesystem::create_directories((root / name).parent_path());
        std::ofstream(root / name) << value << '\n';
    };
    auto reason = [&](int pin = 4, bool available = false, bool blocked = false) {
        return rp1_output_error(root, "test", pin, available, blocked);
    };
    const auto modules = [&] {
        Rp1Modules state;
        rp1_module_error(root, "test", state);
        return state;
    };
    check(modules() == Rp1Modules::missing, "No RP1 installation");
    check(reason().find("not detected") != std::string::npos, "Missing RP1 driver");
    write("var/lib/dpkg/info/rp1-gpclk-dkms.list", "installed");
    write("lib/modules/test/updates/dkms/rp1_gpclk_dkms.ko.xz", "");
    check(modules() == Rp1Modules::incomplete, "Missing module build");
    check(reason().find("DKMS") != std::string::npos, "Incomplete module build");
    write("lib/modules/test/updates/dkms/rp1_route_controller.ko.zst", "");
    check(modules() == Rp1Modules::restart, "Both installed but unloaded");
    check(reason(4,false,true).find("Restart") != std::string::npos, "Installed but unloaded driver");
    const std::string driver = "sys/module/rp1_gpclk_dkms/", controller = "sys/module/rp1_route_controller/";
    write(driver + "initstate", "live");
    check(!reason(4,true).empty(), "Incomplete loaded pair");
    write(controller + "initstate", "live");
    const auto id = "v1-" + std::string(64, 'a');
    write(driver + "parameters/pair_id", id);
    write(controller + "parameters/pair_id", id);
    write(controller + "parameters/active_route", "1");
    write(driver + "parameters/output_inhibit", "Y");
    check(modules() == Rp1Modules::inhibited, "Driver interlock");
    check(reason(4,true,true).find("driver configuration") != std::string::npos, "Inhibited despite accessible device");
    write(driver + "parameters/output_inhibit", "?");
    check(!reason(4,true).empty(), "Unknown output interlock");
    write(driver + "parameters/output_inhibit", "N");
    check(reason(4,true).empty() && !reason().empty(), "Provider access required");
    check(!reason(4,true,true).empty(), "Controller inhibition takes precedence over accessible device");
    check(reason(20,true).find("GPIO20") != std::string::npos, "Wrong active pin");
    write(controller + "parameters/active_route", "2");
    check(reason(20,true).empty(), "GPIO20 route");
    write(controller + "parameters/active_route", "0");
    check(modules() == Rp1Modules::live, "Neutral driver can be checked without a pin");
    check(!reason(4,true).empty(), "Neutral route");
    write(controller + "parameters/pair_id", "v1-" + std::string(64, 'b'));
    check(modules() == Rp1Modules::unknown, "Mismatched pair is never healthy");
    check(reason(4,true).find("incompatible") != std::string::npos, "Mismatched driver pair");
}
template<class F>void refuses(F action){bool rejected=false;try{action();}catch(...){rejected=true;}check(rejected,"Expected first-install refusal");}
}
int main(int argc,char **argv){
    try {
        if(argc!=2 && argc!=4 && argc!=5)return 2;
        const int generation = argc >= 4 ? std::stoi(argv[2]) : 4;
        const int pin = argc >= 4 ? std::stoi(argv[3]) : 4;
        set_raspberry_pi_generation_override_for_test(generation);
        set_rp1_gpclk_provider_available_override_for_test(false);
        const bool rp1 = generation == 5 && transmit_backend_is_compiled(TransmitBackendKind::RP1_GPCLK);
        const std::string onboard = rp1 ? "rp1-gpclk" : "gpio";
        const auto output_status = [] {return std::string_view(web_server_routes::recovery_onboard_output());};
        if (rp1) {
            check(output_status()=="rp1-unconfirmed","Initial draft does not probe a driver");
            if (std::getenv("WSPRRYPI_DISABLE_HARDWARE_ACCESS"))
                check(std::string_view(web_server_routes::local_rp1_driver_status())=="unknown",
                      "Hardware-disabled diagnostics never confirm a driver");
            set_rp1_route_transaction_inhibited(true);
            check(output_status()=="rp1-inhibited","Confirmed route inhibition reported beside the backend choice");
            set_rp1_route_transaction_inhibited(false);
            set_rp1_gpclk_provider_available_override_for_test(false);
        } else if (generation==5) {
            check(output_status()=="rp1-unsupported","No legacy onboard choice on a Pi 5 build without RP1");
        } else if (transmit_backend_is_compiled(TransmitBackendKind::GPIO)) {
            check(output_status()=="gpio","Pi 4 advertises its native clock");
        }
        char pattern[]="/tmp/database-fresh-startup-XXXXXX";const auto temporary=mkdtemp(pattern);check(temporary,"Private fixture root");
        const auto root=std::filesystem::canonical(temporary).string();
        struct Remove{std::string path;~Remove(){std::filesystem::remove_all(path);}}remove{root};
        check_rp1_diagnostics(root + "/rp1");
        const std::string self(32,'a');
        testing::select_pi_device_identity(self);
        testing::set_pi_private_state_path(root+"/never-used-output");
        init_default_config();set_scheduler_execution_suppressed_for_test(true);set_patch_all_from_web_runtime_apply_suppressed_for_test(true);
        std::string directory = root + "/state";
        char exe[]="wsprrypi", initialize[]="--initialize-state", directory_option[]="--state-directory";
        char *command[]{exe,initialize,directory_option,directory.data()};
        const bool old_seed = argc == 5 && std::string_view(argv[4]) == "pending";
        if (old_seed) {
            // A different, otherwise valid stock variant must not pass the
            // first-use proof for an installation bound to the RP1 seed.
            auto altered=initialize_application_state(root+"/altered",self,StateRole::Pi,
                [&](const auto &name,const auto &id){return initial_application_records(name,self,StateRole::Pi,id,true);},
                validate_application_storage);
            const auto wrong=encode_persistent_configuration(installed_configuration_draft(false),{},StateRole::Pi);
            altered->commit(altered->snapshot().revision,{{StateRecord::Configuration,wrong}});
            DeviceCatalog catalog(sqlite_catalog_storage(altered));
            PiManagedStore unverified(altered,catalog.pi_management_anchor(self,{}));
            unverified.bind_recurrence_storage({},true);unverified.recover();
            refuses([&]{unverified.prepare_installation();});
            check(!unverified.installation_pending(),"Changing only the seed backend invalidates first-use proof");
            bool interrupted = false;
            try {
                (void)initialize_application_state(directory,self,StateRole::Pi,[&](const auto &name,const auto &installation) {
                    return initial_application_records(name,self,StateRole::Pi,installation,false);
                },[](const auto &) {},[&](StateMigrationPoint point) {
                    if (point == StateMigrationPoint::DatabaseCommitted) throw std::runtime_error("interrupt initial seed");
                });
            } catch (const std::exception &error) { interrupted = std::string(error.what()) == "interrupt initial seed"; }
            check(interrupted,"Interrupted a genuine earlier seed after database commit");
        }
        check(state_command_main(4,command,0)==0,"Production Pi state initialization");
        auto database=open_application_state(directory,self,StateRole::Pi);
        const auto read = [&] {
            const auto bytes=database->record(StateRecord::Configuration).bytes;
            check(bytes.has_value(),"SQLite settings bytes exist");
            return nlohmann::json::parse(*bytes);
        };
        const auto revision = [&] { return database->record(StateRecord::Configuration).record_revision; };
        const auto expect = [&](std::string_view backend, int expected_pin) {
            const auto saved=read().at("configuration");
            check(saved.at("Operation").at("Transmit Backend")==backend &&
                saved.at("GPIO").at("Transmit Pin")==expected_pin && saved.at("Operation").at("Transmit")==false,
                "Independent SQLite backend, pin, and disabled readback");
        };
        expect(old_seed ? "gpio" : onboard,4);
        ApplicationStateSelection selected(database);
        const auto name=application_configuration_namespace();
        config.use_ini=true;config.ini_filename=name;config.simulated_backend_override=!transmit_backend_is_compiled(TransmitBackendKind::GPIO) && !rp1;
        if (config.simulated_backend_override) config.transmit_backend=TransmitBackendKind::SIMULATED;
        if (old_seed) {
            // Match installed --backend simulated. Drop the typed runtime host
            // after capture to prove the write rule survives suppressed probing.
            set_hardware_platform_detection_enabled(false,true);
            clear_raspberry_pi_generation_override_for_test();
            config.simulated_backend_override=true;
            config.transmit_backend=TransmitBackendKind::SIMULATED;
            check(get_raspberry_pi_generation()==-1 && !operator_exposes_rp1_gpio() && output_status()=="rp1-unconfirmed" &&
                std::string_view(web_server_routes::local_rp1_driver_status())=="unknown",
                "Simulated runtime retains host settings identity without claiming provider status");
        }
        config_to_json();
        if (argc == 5 && !old_seed) {
            check(std::string_view(argv[4]) == "first-save","Known initial save test mode");
            check(rp1 && std::getenv("WSPRRYPI_DISABLE_HARDWARE_ACCESS") &&
                std::string_view(std::getenv("WSPRRYPI_DISABLE_HARDWARE_ACCESS")) == "1",
                "RP1 first-save fixture requires disabled hardware");
            auto host = prepare_pi_managed_host(database);
            check(host && host->began_initial_setup(), "Real first-install owner");
            std::string error;
            bool loaded = false;
            try { loaded = load_json(name,&error,nullptr); }
            catch (const std::exception &e) { check(std::string_view(e.what()) == "pi_management_storage_hold","Expected held initial parse"); }
            check(!loaded, "Initial settings require a save");
            host->parsed();
            const std::string route = "/api/control/v1/host/configuration-recovery";
            const auto initial = host->recovery({"GET",route},true);
            const auto doc = nlohmann::json::parse(initial.body);
            auto desired = doc.at("draft");
            desired["GPIO"]["Transmit Pin"] = pin;
            desired["WSPR"]["Call Sign"] = "AA0NT"; desired["WSPR"]["Grid Square"] = "EM18";
            nlohmann::json command = {{"contract",doc.at("contract")},{"schema","configuration-recovery-save"},
                {"operation_id",std::string(32,'e')},{"binding",doc.at("binding")},{"expected_revision",doc.at("revision")},
                {"capability_revision",doc.at("capability_revision")},{"configuration",desired}};
            check(host->recovery({"PUT",route,command.dump(),initial.etag,true},true).status == 200,
                "First-save committed");
            PiRecoveryRuntime recovery;
            auto startup = std::async(std::launch::async,[&]{return recovery.await_configuration();});
            if (startup.wait_for(std::chrono::seconds(5)) != std::future_status::ready)
                request_wspr_shutdown("Initial configuration timed out");
            check(startup.get() && !config.transmit && config.gpio_tx_pin == pin,
                  "Saved pin reaches normal startup with output off");
            expect("rp1-gpclk",pin);
            std::cout << "PASS: initial RP1 configuration on GPIO" << pin << ", Transmit off\n";
            return 0;
        }
        unsigned events=0;
        const auto provision=[&](PiPairInitializationProof proof){++events;check(proof.valid()&&proof.device_id()==self,
            "Explicit first-install authority issues the existing device-bound move-only proof");};
        nlohmann::json preserved, scheduling;
        {
            PiManagedStartup owner(database,provision);owner.prepare();
            check(events==1&&owner.store().installation_pending()&&!owner.admission_ready(),"Fresh startup remains held pending operator setup");
            bool loaded=false;try{loaded=load_json(name);}catch(...){}
            check(!loaded&&!owner.configuration_validated()&&!owner.store().initialized(),"Parser defaults cannot approve first setup");
            const auto draft=owner.draft();check(draft.has_value(),"Setup draft comes from persisted SQL seed");
            refuses([&]{owner.activate([](const auto &action){action();});});
            nlohmann::json vectors;std::ifstream input(argv[1]);input>>vectors;nlohmann::json request;
            for(const auto &entry:vectors.at("cases"))if(entry.at("name")=="P209 complete recovery save")request=entry.at("value");
            request["binding"]["device_id"]=self;request["expected_revision"]=owner.store().recovery_revision();
            const std::string route="/api/control/v1/host/configuration-recovery";
            PiRecoveryService service(owner,self,std::string(32,'b'),[]{return PiHostReadiness::ConfigurationRecovery;});
            const auto initial=service.handle({"GET",route,{},{}},true);
            check(initial.status==200,"Protected first setup read");
            const auto document=nlohmann::json::parse(initial.body);
            auto desired=document.at("draft");
            check(desired.at("Operation").at("Transmit Backend")==onboard,"Initial GET backend");
            desired["GPIO"]["Transmit Pin"]=pin;
            request["binding"]=document.at("binding");
            request["capability_revision"]=document.at("capability_revision");
            desired["WSPR"]["Call Sign"]="AA0NT";desired["WSPR"]["Grid Square"]="EM18";request["configuration"]=desired;
            PiManagedStore::Operation setup{self,"1","/api/control/v1/host/configuration-recovery",request};
            auto invalid=request;invalid["operation_id"]=std::string(32,'e');
            invalid["configuration"]["Operation"]["Transmit"]=true;
            const auto before_rejection=revision();
            check(service.handle({"PUT",route,invalid.dump(),initial.etag,true},true).status==400 &&
                revision()==before_rejection,"Refused setup leaves the previous settings decision intact");
            if (rp1 || generation == 4) {
                auto mismatch=request;
                mismatch["operation_id"]=std::string(32,'f');
                mismatch["configuration"]["Operation"]["Transmit Backend"]=rp1 ? "gpio" : "rp1-gpclk";
                check(service.handle({"PUT",route,mismatch.dump(),initial.etag,true},true).status==400 &&
                    revision()==before_rejection,"Wrong generation or noncanonical protected save refused before mutation");
            }
            if (generation == 5 && !rp1) {
                check(service.handle({"PUT",route,request.dump(),initial.etag,true},true).status==400 &&
                    revision()==before_rejection,"Pi 5 without RP1 cannot save a usable legacy onboard route");
                std::cout<<"PASS: Pi 5 without compiled RP1 refuses legacy onboard output\n";
                return 0;
            }
            const auto committed=service.handle({"PUT",route,request.dump(),initial.etag,true},true);
            if(committed.status!=200)throw std::runtime_error("Setup save: "+committed.body);
            const auto receipt=nlohmann::json::parse(committed.body);
            expect(onboard,pin);
            check(receipt["state"]=="committed"&&owner.store().recurrence_authority()["state"]=="staged"&&
                owner.store().settings()["scheduling"]["enabled"]==false&&!owner.admission_ready(),"Protected operator setup stages disabled native SQL settings and exact receipt");
            unsigned repeated=0;
            check(owner.execute_recovery(setup,[&]{++repeated;})==receipt&&repeated==0,"Setup replay never repeats persistence");
            std::string error;check(load_json(name,&error,nullptr),error.c_str());
            owner.activate([](const auto &action){action();});
            check(owner.admission_ready()&&!config.transmit,"Validated setup and explicit activation remain distinct from Transmit");
            if (rp1 || generation == 4) {
                const nlohmann::json patch={{"Operation",{{"Transmit Backend","gpio"}}},{"GPIO",{{"Transmit Pin",pin}}}};
                check(web_server_routes::apply_config_update(patch.dump()).status==200,"Ordinary Setup backend save");
                expect(onboard,pin);
            }
            if (rp1) {
                // Reproduce the old stock writer with a consistent native owner
                // decision, including nondefault private policy and settings.
                auto older=jConfig;
                older["Operation"]["Transmit Backend"]="gpio";
                older["CW"]["Message"]="PRESERVE ME";
                PrivateConfiguration policy;
                policy.debug_logging=true;
                owner.store().persist_stock(older,encode_persistent_configuration(older,policy,StateRole::Pi));
                preserved=read();
                scheduling=owner.store().settings().at("scheduling");
                expect("gpio",pin);
            }
        }
        {
            PiManagedStartup owner(database,provision);owner.prepare();
            if (old_seed) {
                PreparedConfigCandidate stale;
                prepare_ini_config_candidate(name,stale);
                check(stale.valid,"Prepare upgrade against previous decision");
                auto newer=preserved.at("configuration");
                newer["CW"]["Message"]="NEWER OPERATOR EDIT";
                const auto policy=database_configuration_input().settings.private_settings;
                owner.store().persist_stock(newer,encode_persistent_configuration(newer,policy,StateRole::Pi));
                preserved=read();
                const auto changed=revision();
                refuses([&]{commit_config_candidate(stale);});
                check(revision()==changed && read()==preserved,"A refused upgrade preserves the newer operator edit");
            }
            const auto before=revision();
            validate_application_storage(database); // Same read-only owner check used by --check-state.
            (void)get_public_config_json();
            check(before==revision(),"State inspection and reading Setup leave SQLite untouched");
            std::string error;check(load_json(name,&error,nullptr),error.c_str());
            expect(onboard,pin);
            if (rp1) {
                preserved["configuration"]["Operation"]["Transmit Backend"]="rp1-gpclk";
                check(preserved==read() && scheduling==owner.store().settings().at("scheduling") && before!=revision(),
                    "Startup converts only the backend in saved settings");
            }
            check(events==1&&!owner.admission_ready(),"Restart neither reissues pairing initialization nor activates output");
        }
        const auto stable=revision();
        {
            PiManagedStartup owner(database,provision);owner.prepare();
            std::string error;check(load_json(name,&error,nullptr),error.c_str());
            check(stable==revision(),"Repeat startup is read-only");
            owner.activate([](const auto &action){action();});
            if (transmit_backend_is_compiled(TransmitBackendKind::SI5351)) {
                auto external=jConfig;
                external["Operation"]["Transmit Backend"]="si5351";
                owner.store().persist(external,[]{});
                check(load_json(name,&error,nullptr),error.c_str());
                patch_all_from_web({{"CW",{{"Message","EXPLICIT EXTERNAL"}}}});
                expect("si5351",pin);
                const auto external_saved=read();
                check(web_server_routes::apply_config_repair(R"({"verb":"repair"})").status==200,"Ordinary repair");
                check(external_saved==read(),"Repair preserves compatible public and private values");
            }
        }
        const bool external=transmit_backend_is_compiled(TransmitBackendKind::SI5351);
        if (external) {
            PiManagedStartup owner(database,provision);owner.prepare();
            // Read the actual parser observation in the held interval before
            // normal validation publishes any runtime configuration.
            PreparedConfigCandidate draft;
            prepare_ini_config_candidate(name,draft);
            check(draft.valid && !owner.configuration_validated(),"Held recovery has an observed draft");
            PiRecoveryService service(owner,self,std::string(32,'b'),[]{return PiHostReadiness::ConfigurationRecovery;});
            const std::string route="/api/control/v1/host/configuration-recovery";
            const auto view=service.handle({"GET",route},true);
            const auto doc=nlohmann::json::parse(view.body);
            check(doc.at("writable")==true && doc.at("draft").at("Operation").at("Transmit Backend")=="si5351",
                "Explicit external backend survives a new owner and recovery GET");
            const auto before=read();
            nlohmann::json action={{"contract",doc.at("contract")},{"schema","configuration-recovery-action"},
                {"action","repair"},{"binding",doc.at("binding")},{"capability_revision",doc.at("capability_revision")},
                {"expected_revision",doc.at("revision")},{"operation_id",std::string(32,'7')}};
            check(service.handle({"POST",route,action.dump(),view.etag,true},true).status==200 && read()==before,
                "Protected repair preserves explicit Si5351 and private settings");
            prepare_ini_config_candidate(name,draft);
            const auto current=service.handle({"GET",route},true);
            action["action"]="reset";action["operation_id"]=std::string(32,'8');
            action["expected_revision"]=nlohmann::json::parse(current.body).at("revision");
            check(service.handle({"POST",route,action.dump(),current.etag,true},true).status==200,
                "Protected full stock reset");
            expect(onboard,4);
            check(read().at("configuration").at("CW").at("Message")=="HELLO","Protected reset restores stock message");
        }
        {
            PiManagedStartup owner(database,provision);owner.prepare();
            std::string error;check(load_json(name,&error,nullptr),error.c_str());
            owner.activate([](const auto &action){action();});
            if (external) {
                auto previous=jConfig;
                previous["Operation"]["Transmit Backend"]="si5351";
                previous["CW"]["Message"]="EXPLICIT EXTERNAL";
                previous["GPIO"]["Transmit Pin"]=pin;
                owner.store().persist(previous,[]{});
                check(load_json(name,&error,nullptr),error.c_str());
                expect("si5351",pin);
            }
            check(web_server_routes::apply_config_repair(R"({"verb":"restore"})").status==200,"Ordinary stock restore");
            expect(onboard,4);
            check(read().at("configuration").at("CW").at("Message")=="HELLO","Installed stock values restored");
        }
        {
            PiManagedStartup owner(database,provision);owner.prepare();
            std::string error;check(load_json(name,&error,nullptr),error.c_str());
            expect(onboard,4);
        }
        std::cout<<"SQLite seed/setup/restart/stock: Pi "<<generation<<" backend "<<onboard<<" selected GPIO"<<pin<<" restored GPIO4, Transmit off\n";
        check(!std::filesystem::exists(name),"Fresh installation never creates an INI file or projection");
        std::cout<<"PASS: explicit fresh SQL initialization, real startup/setup gate, first-use proof, exact replay and restart without INI\n";
        return 0;
    }catch(const std::exception &error){std::cerr<<error.what()<<'\n';return 1;}
}
