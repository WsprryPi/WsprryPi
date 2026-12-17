// SPDX-License-Identifier: MIT
#include "advanced_runtime.hpp"
#ifdef WSPRRYPI_PACKAGED
#include "migration_packages.hpp"
#endif
#include "diagnostic_export.hpp"
#include "application_recovery/capture_request.hpp"
#include "application_recovery/validation_request.hpp"
#include "application_recovery/prepare_request.hpp"
#include "application_recovery/destination_review.hpp"
#include "device_management/pi_management_journal.hpp"
#include "application_recovery/restore_hold.hpp"
#include <filesystem>
#ifdef _WIN32
#include "native_windows_file.hpp"
#else
#include <unistd.h>
#endif
#include "advanced_settings.hpp"
#include "event_feed.hpp"
#include "browser_sessions.hpp"
#include "http_sessions.hpp"
#include "web_presence.hpp"
#include "application_storage/application_state.hpp"
#include "application_storage/route_maintenance.hpp"
#include "config_handler.hpp"
#include "controller_runtime.hpp"
#include "pi_managed_host_runtime.hpp"
#include "web_server.hpp"
#include "web_socket.hpp"
#include "scheduling.hpp"
#if !WSPRRYPI_CONTROLLER_ONLY
#include "scheduling_internal.hpp"
#include "native_recurrence.hpp"
#include "pi_output_control.hpp"
#ifdef __linux__
#include <fcntl.h>
#include <sys/stat.h>
#endif
#endif
#include <algorithm>
#include <cstdlib>
#include <charconv>
namespace wsprrypi {
namespace {
using Json=nlohmann::json;
void require(bool value,LocalRefusal reason=LocalRefusal::InvalidRequest){if(!value)throw LocalCommandRefused(reason);}
bool fields(const Json &value,std::initializer_list<const char *> names){
    if(!value.is_object()||value.size()!=names.size())return false;
    for(const auto *name:names)if(!value.contains(name))return false;
    return true;
}
bool revision(const Json &value){
    if(!value.is_string())return false;
    const auto &text=value.get_ref<const std::string &>();if(text.empty()||text.front()=='0')return false;
    std::uint64_t number{};const auto parsed=std::from_chars(text.data(),text.data()+text.size(),number);
    return parsed.ec==std::errc{}&&parsed.ptr==text.data()+text.size()&&number>0;
}
std::string editing(std::shared_ptr<SqliteStateStore> database){
    if(exiting_wspr.load())return "stopping";
    if(database->role()==StateRole::Controller)return controller_only_ready()?"ready":"starting";
    if(!pi_managed_host_selected())return "ready";
    switch(pi_managed_host_state()){
        case PiHostReadiness::Starting:return "starting";
        case PiHostReadiness::Ready:return "ready";
        case PiHostReadiness::StorageRecovery:return "storage_recovery";
        case PiHostReadiness::OutputRecovery:return "output_recovery";
        case PiHostReadiness::ConfigurationRecovery:return database->record(StateRecord::ManagedSettings).bytes?"configuration_recovery":"setup_required";
    }
    return "storage_recovery";
}
}
Json advanced_settings_view(std::shared_ptr<SqliteStateStore> database){
    require(database&&application_database()==database,LocalRefusal::StorageUnavailable);
    // Observe listener state without reversing the listener/configuration lock
    // order. This is a status observation, not proof of physical output.
    const auto listeners=web_service_listeners();const auto http=listeners.http,websocket=listeners.websocket;
    std::lock_guard lock(config_update_mutex());
    const auto record=database->record(StateRecord::Configuration);
    require(record.bytes&&record.record_revision,LocalRefusal::StorageUnavailable);
    const auto saved=decode_persistent_configuration(*record.bytes,database->role());
    const auto values=advanced_values(saved);const auto state=editing(database);
    Json active{{"Meta.debug_logging",state=="ready"?Json(config.debug_logging):Json(nullptr)},{"Operation.Web Port",http?Json(*http):Json(nullptr)},
        {"Operation.Socket Port",websocket?Json(*websocket):Json(nullptr)}};
    if(database->role()==StateRole::Pi&&state=="ready"){
        active["Experimental.Allow Unqualified Frequency"]=config.allow_unqualified_frequency;
        active["Experimental.Allow Non-Amateur Frequency"]=config.allow_non_amateur_frequency;
        active["Si5351.TX Output"]="CLK"+std::to_string(config.si5351_tx_output);
        active["CW.Fade Shape"]=config.cw_fade_shape;active["CW.Fade In Ms"]=config.cw_fade_in_ms;
        active["CW.Fade Out Ms"]=config.cw_fade_out_ms;active["CW.Fade Slice Ms"]=config.cw_fade_slice_ms;
    }
    for(const auto &[name,value]:values.items()){(void)value;if(!active.contains(name))active[name]=nullptr;}
    Json settings=Json::object();
    for(const auto &[name,value]:values.items()){
        const auto &field=*advanced_field(name);const bool valid=valid_advanced_value(field,value);
        const auto current=active.at(name);const bool port=name=="Operation.Web Port"||name=="Operation.Socket Port";
        const auto activation=!valid?"invalid":value==current?"active":port?(current.is_null()?"inactive":"restart_required"):
            state=="ready"?"startup_override":state=="output_recovery"?"restart_required":"pending";
        // Invalid enum text is not a supported setting value. Bound its
        // diagnostic rendering without silently truncating or rewriting it.
        const auto displayed=value.is_string()&&value.get_ref<const std::string &>().size()>128?Json(nullptr):value;
        settings[name]={{"saved",displayed},{"active",current},{"valid",valid},{"activation",activation}};
    }
    return {{"schema","advanced-settings/1"},{"role",database->role()==StateRole::Pi?"pi":"controller"},
        {"revision",*record.record_revision},{"editing",state},{"settings",settings}};
}
#if defined(__linux__) && !WSPRRYPI_CONTROLLER_ONLY
// The CLI carries only a digest. The privileged enrollment owner supplies
// the one-use decision in its existing private transaction, never via HTTP.
static void check_schedule_grant(const std::shared_ptr<SqliteStateStore> &database,const Json &digest){
    constexpr auto path="/var/lib/wsprrypi-apt/handback/transaction.json";
    struct File {
        int fd;
        ~File(){if(fd>=0)::close(fd);}
    } file{::open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK)};
    struct stat info{};
    require(file.fd>=0 && ::fstat(file.fd,&info)==0 && S_ISREG(info.st_mode) &&
            info.st_uid==0 && info.st_nlink==1 && (info.st_mode&0777)==0600 &&
            info.st_size>0 && info.st_size<=65536,LocalRefusal::Busy);
    std::string bytes(info.st_size,' ');
    require(::read(file.fd,bytes.data(),bytes.size())==info.st_size &&
            PiManagementJournal::digest(bytes)==digest.get_ref<const std::string &>(),LocalRefusal::Busy);
    const auto tx=Json::parse(bytes);
    const auto &grant=tx.at("resumeSchedule"), &idle=tx.at("suspended");
    const auto &original=tx.at("station").at("schedule");
    const auto state=database->snapshot();
    const auto managed=Json::parse(state.records.at(StateRecord::ManagedSettings));
    // Package restarts use the same private, one-shot grant as provider
    // maintenance, but never borrow a driver or takeover authorization.
    bool package=false;
#ifdef WSPRRYPI_PACKAGED
    if(tx.contains("packageSchedule")){
        const auto &targets=tx.at("targets");
        require(tx.at("packageSchedule")==true && !tx.contains("driver") &&
                !tx.contains("applicationMigration") && !tx.contains("predecessor") &&
                !tx.contains("unchanged") && !tx.contains("newStation") &&
                tx.at("phase")=="held" && targets.is_object() && !targets.empty() &&
                tx.at("configured").is_array() && tx.at("unpacked").is_array() &&
                tx.at("configured").size()==targets.size() && tx.at("unpacked").size()==targets.size());
        for(auto it=targets.begin();it!=targets.end();++it){
            const auto &name=it.key();
            require((name=="wsprrypi-core" || name=="wsprrypi-web" || name=="wsprrypi") &&
                    std::count(tx.at("configured").begin(),tx.at("configured").end(),name)==1 &&
                    std::count(tx.at("unpacked").begin(),tx.at("unpacked").end(),name)==1);
        }
        const auto saved=route_maintenance_state(database);
        const auto &backend=saved.at("backend");
        require(backend==original.at("backend") && saved.at("route")==idle.at("route") &&
                saved.at("transmit")==false && original.at("process")!=idle.at("process") &&
                idle.at("process")==grant.at("process") &&
                original.at("generation")==maintenance_suppressed_generation() &&
                std::getenv("WSPRRYPI_UPGRADE_IDLE") && !std::getenv("WSPRRYPI_ROUTE_RESTORE_IDLE") &&
                !std::getenv("WSPRRYPI_RP1_REBOOT_IDLE"),LocalRefusal::RevisionConflict);
        package=(backend=="gpio" && config.transmit_backend==TransmitBackendKind::GPIO) ||
                (backend=="si5351" && config.transmit_backend==TransmitBackendKind::SI5351) ||
                (backend=="rp1-gpclk" && config.transmit_backend==TransmitBackendKind::RP1_GPCLK) ||
                (config.simulated_backend_override && config.transmit_backend==TransmitBackendKind::SIMULATED);
        require(package,LocalRefusal::Busy);
    }
#else
    require(!tx.contains("packageSchedule"));
#endif
    const bool application = !tx.contains("driver") && tx.contains("applicationMigration") &&
        tx.at("applicationMigration")==true && tx.at("predecessor").is_object() &&
#ifdef WSPRRYPI_PACKAGED
        detail::complete_migration_packages(tx) &&
#else
        tx.at("targets").is_object() && tx.at("targets").size()==1 && tx.at("targets").contains("wsprrypi") &&
#endif
        tx.at("installer_provider").at("route")==idle.at("route") &&
        tx.at("installer_provider").at("settings").at("transmit")==true &&
        tx.at("installer_provider").at("settings").at("route")==idle.at("route") &&
        tx.at("installer_provider").at("settings").at("backend")=="rp1-gpclk";
    const bool driver = !tx.contains("applicationMigration") && tx.contains("driver") && tx.at("driver")==true;
    require(fields(grant,{"pid","process","configuration","settings","recurrence"}) &&
            (driver || application || package) && tx.at("restoring")==true &&
            tx.at("station").at("transmit")==true && tx.at("station").at("route")==idle.at("route") &&
            original.at("schema")=="scheduling-intent/1" && idle.at("schema")==original.at("schema") &&
            (package || original.at("backend")=="rp1-gpclk") && idle.at("backend")==original.at("backend") &&
            idle.at("transmit")==false && idle.at("effective")==false &&
            revision(original.at("generation")) && revision(idle.at("generation")) &&
            std::stoull(original.at("generation").get<std::string>())==
                std::stoull(idle.at("generation").get<std::string>())-1 &&
            idle.at("configuration")==grant.at("configuration") && idle.at("settings")==grant.at("settings") &&
            idle.at("recurrence")==grant.at("recurrence") &&
            managed.at("configuration").at("Operation").at("Transmit")==false &&
            managed.at("scheduling").at("enabled")==true &&
            grant.at("process")==pi_managed_host_process_boot() &&
            grant.at("pid").is_number_unsigned() && grant.at("pid")==::getpid() &&
            original.at("station")==database->identity() && original.at("effective")==true &&
            original.at("transmit")==true && original.at("generation")==idle.at("suppressedFrom") &&
            idle.at("station")==original.at("station") && idle.at("route")==original.at("route") &&
            idle.at("generation")==managed.at("configuration_generation") &&
            grant.at("configuration")==state.record_revisions.at(StateRecord::Configuration) &&
            grant.at("settings")==state.record_revisions.at(StateRecord::ManagedSettings) &&
            grant.at("recurrence")==state.record_revisions.at(StateRecord::RecurrenceAuthority),
            LocalRefusal::RevisionConflict);
    require(pi_managed_host_selected() && editing(database)=="ready" && !restore_maintenance_active() &&
            config.use_ini && !config.transmit &&
            ((package && original.at("backend")!="rp1-gpclk") ||
             (config.transmit_backend==TransmitBackendKind::RP1_GPCLK &&
            ((config.gpio_tx_pin==4 && idle.at("route")=="gpio4") ||
             (config.gpio_tx_pin==20 && idle.at("route")=="gpio20")))) &&
            schedule_preparation_allowed(config) && pi_management_ready() &&
            !native_occurrence_active() && !current_test_tone_status().owned &&
            transmitter_output_inactive_confirmed(),LocalRefusal::Busy);
}
#endif

Json backend_local_request(std::shared_ptr<SqliteStateStore> database,LocalPeer peer,const LocalRequest &request,const std::string &boot){
    require(database&&application_database()==database,LocalRefusal::StorageUnavailable);
    if(request.operation==LocalOperation::WebBootstrap){require(request.arguments.empty());return web_service_bootstrap(database,boot);}
    if(request.operation==LocalOperation::WebAttach||request.operation==LocalOperation::WebHeartbeat)return backend_web_presence(request);
    if(request.operation==LocalOperation::BrowserOpen||request.operation==LocalOperation::BrowserMessage||request.operation==LocalOperation::BrowserCheck)
        return backend_browser_request(request);
    if(request.operation==LocalOperation::HttpOpen||request.operation==LocalOperation::HttpBody||request.operation==LocalOperation::HttpDispatch||
        request.operation==LocalOperation::HttpRead||request.operation==LocalOperation::HttpComplete)return backend_http_request(request);
    if(request.operation==LocalOperation::EventsRead){
        require(fields(request.arguments,{"boot","after"})&&request.arguments["boot"].is_string()&&request.arguments["after"].is_string());
        const auto cursor=request.arguments["after"].get<std::string>();std::uint64_t after{};
        const auto parsed=std::from_chars(cursor.data(),cursor.data()+cursor.size(),after);
        require(!cursor.empty()&&(cursor.size()==1||cursor.front()!='0')&&parsed.ec==std::errc{}&&parsed.ptr==cursor.data()+cursor.size());
        const auto result=backend_events().read(after,1);
        const bool resync=request.arguments["boot"]!=boot||result.resync_required;
        Json events=Json::array();
        if(!resync)for(const auto &event:result.events)events.push_back({{"sequence",std::to_string(event.sequence)},{"message",event.message}});
        Json response{{"schema","local-events/1"},{"boot",boot},{"sequence",std::to_string(resync?result.head:result.sequence)},
            {"resync_required",resync},{"events",events}};
        if(response.dump().size()>120000){response["resync_required"]=true;response["sequence"]=std::to_string(result.head);response["events"]=Json::array();}
        return response;
    }
    if(request.operation==LocalOperation::ListenerRead){
        require(request.arguments.empty());
        std::lock_guard lock(config_update_mutex());
        return {{"schema","listener-bootstrap/1"},{"device_id",database->identity()},
            {"role",database->role()==StateRole::Pi?"pi":"controller"},
            {"web_port",config.web_port},{"socket_port",config.socket_port}};
    }
    require(peer==LocalPeer::Administrator);
    if(request.operation==LocalOperation::DiagnosticRead)return diagnostic_settings_chunk(database,boot,request.arguments);
    if(controller_only_mode()&&(request.operation==LocalOperation::RecoveryReview||request.operation==LocalOperation::RecoveryPrepare||
        request.operation==LocalOperation::RecoveryValidate||request.operation==LocalOperation::RecoveryCapture))
        require(controller_only_ready(),LocalRefusal::StorageUnavailable);
    if(request.operation==LocalOperation::RecoveryReview)return recovery_destination_review(request.arguments,boot);
    if(request.operation==LocalOperation::RecoveryPrepare)return recovery_prepare_request(request.arguments,boot);
    if(request.operation==LocalOperation::RecoveryValidate)return recovery_validation_request(request.arguments,boot);
    if(request.operation==LocalOperation::RecoveryCapture)return recovery_capture_request(request.arguments,boot);
    if(request.operation==LocalOperation::RecoveryObserve){
        require(request.arguments.empty());
        const auto active_listeners=web_service_listeners();
        const auto bootstrap=web_service_bootstrap(database,boot);
        const auto directory=std::filesystem::path(database->directory());const auto name=directory.filename().string();
        require(name.starts_with("generation-"),LocalRefusal::StorageUnavailable);
        const auto configuration=database->record(StateRecord::Configuration);require(configuration.bytes.has_value(),LocalRefusal::StorageUnavailable);
        return {{"schema","recovery-backend-observation/1"},{"identity",database->identity()},{"role",database->role()==StateRole::Pi?"pi":"controller"},
            {"boot",boot},{"pid",
#ifdef _WIN32
                ::GetCurrentProcessId()
#else
                ::getpid()
#endif
            },{"generation",name.substr(11)},{"restore_hold",application_restore_hold_view()},
            {"ready",database->role()==StateRole::Controller?controller_only_ready():pi_managed_host_selected()&&!pi_managed_host_held()},
            {"listeners",{{"web_port",bootstrap.at("web_port")},{"socket_port",bootstrap.at("socket_port")},
                {"http_enabled",bootstrap.at("http_enabled")},{"websocket_enabled",bootstrap.at("websocket_enabled")},
                {"http_bound",active_listeners.http?Json(*active_listeners.http):Json(nullptr)},
                {"websocket_bound",active_listeners.websocket?Json(*active_listeners.websocket):Json(nullptr)}}},
            {"storage_scope",PiManagementJournal::digest(directory.parent_path().string())},
            {"configuration_digest",PiManagementJournal::digest(*configuration.bytes)}};
    }
#if defined(__linux__) && !WSPRRYPI_CONTROLLER_ONLY
    if(request.operation==LocalOperation::ScheduleResume){
        require(database->role()==StateRole::Pi && fields(request.arguments,{"handback"}) &&
                request.arguments.at("handback").is_string());
        resume_maintenance_schedule([&]{check_schedule_grant(database,request.arguments.at("handback"));});
        return {{"scheduled",true}};
    }
#endif
    if(request.operation==LocalOperation::RouteRead){
        require(database->role()==StateRole::Pi && request.arguments.is_object());
#if !WSPRRYPI_CONTROLLER_ONLY
        if(request.arguments==Json{{"view","scheduling-intent/1"}}){
            // Only the managed scheduler can distinguish a suspension from an
            // idle interval. Never sample an RF edge or use the boot policy.
            std::lock_guard lock(config_update_mutex());
            require(pi_managed_host_selected() && editing(database)=="ready" && config.use_ini &&
                    !restore_maintenance_active(),LocalRefusal::Busy);
            const auto state=database->snapshot();
            const auto &versions=state.record_revisions;
            const auto managed=Json::parse(state.records.at(StateRecord::ManagedSettings));
            const auto generation=managed.at("configuration_generation");
            const auto suppressed=maintenance_suppressed_generation();
            require(revision(generation) && (suppressed.empty() || revision(suppressed)));
            const auto route=route_maintenance_state(database);
            const bool effective=config.transmit && managed.at("scheduling").at("enabled")==true &&
                                 pi_management_ready() && runtime_transmit_preparation_enabled(config);
            require(state.revision==database->record(StateRecord::Configuration).revision &&
                    managed.at("configuration").at("Operation").at("Transmit")==config.transmit &&
                    route.at("transmit")==config.transmit,LocalRefusal::Busy);
            return {{"schema","scheduling-intent/1"},{"station",database->identity()},
                {"process",pi_managed_host_process_boot()},{"generation",generation},{"suppressedFrom",suppressed.empty()?Json(nullptr):Json(suppressed)},
                {"configuration",versions.at(StateRecord::Configuration)},
                {"settings",versions.at(StateRecord::ManagedSettings)},
                {"recurrence",versions.at(StateRecord::RecurrenceAuthority)},
                {"backend",route.at("backend")},{"route",route.at("route")},
                {"transmit",route.at("transmit")},{"effective",effective}};
        }
#endif
        require(request.arguments.empty());
        return route_maintenance_state(database);
    }
    if(request.operation==LocalOperation::SettingsRead){require(request.arguments.empty());return advanced_settings_view(database);}
    require(request.operation==LocalOperation::SettingsWrite&&fields(request.arguments,{"expected_revision","changes"})&&revision(request.arguments["expected_revision"]));
    require(!restore_maintenance_active(),LocalRefusal::Busy);
    const auto expected=request.arguments["expected_revision"].get<std::string>();
    if(database->role()==StateRole::Controller)persist_controller_advanced_settings(expected,request.arguments["changes"]);
    else persist_owned_advanced_settings(expected,request.arguments["changes"]);
    return advanced_settings_view(database);
}
}
