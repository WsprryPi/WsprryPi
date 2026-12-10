// SPDX-License-Identifier: MIT
#include "pi_recovery_service.hpp"
#include "pi_configuration_recovery.hpp"
#include "controller_contract.hpp"
#include "control_contract.hpp"
#include "config_handler.hpp"
#include "scheduling.hpp"
#include "version.hpp"
namespace wsprrypi {
namespace {
using Json=nlohmann::json;
constexpr const char *recovery_path="/api/control/v1/host/configuration-recovery";
const char *state_name(PiHostReadiness state){
    switch(state){
    case PiHostReadiness::Starting:return "starting";
    case PiHostReadiness::Ready:return "ready";
    case PiHostReadiness::ConfigurationRecovery:return "configuration_recovery";
    case PiHostReadiness::StorageRecovery:return "storage_recovery";
    case PiHostReadiness::OutputRecovery:return "output_recovery";
    }
    throw std::runtime_error("invalid_host_readiness");
}
bool identity(const std::string &value){return value.size()==32&&value.find_first_not_of("0123456789abcdef")==std::string::npos;}
PicoHttpResponse document(const Json &value,const char *family,const std::string &revision={}){
    if(!valid_controller_document(value,family))return controller_target_error(503,"invalid_shape");
    const auto bytes=value.dump();if(bytes.size()>32768)return controller_target_error(503,"payload_too_large");
    return {200,bytes,revision.empty()?std::string{}:"\""+revision+"\""};
}
}
PiRecoveryService::PiRecoveryService(PiManagedStartup &owner,std::string self,std::string boot,Observe observe)
    :owner_(owner),self_(std::move(self)),boot_(std::move(boot)),observe_(std::move(observe)){
    if(!identity(self_)||self_!=owner_.device_id()||!identity(boot_)||!observe_)throw std::invalid_argument("Recovery requires verified host and process identities");
    capability_revision_=PiManagementJournal::digest(canonical_pi_management_json(Json{
        {"adapter",Json::parse(controller_adapter_contract())},{"definitions",Json::parse(controller_document_definitions())}}));
}
Json PiRecoveryService::binding() const {
    return {{"device_id",self_},{"boot_id",boot_},{"profile_generation","1"},
        {"connection_generation",std::to_string(owner_.store().context_epoch())}};
}
void PiRecoveryService::publish_storage_hold(){
    std::lock_guard lock(config_update_mutex());
    verified_through_=0;
    readiness_.store({PiHostReadiness::StorageRecovery, false, true});
}

void PiRecoveryService::refresh_readiness(){
    // Serialize collection and publication with parser and recovery writers.
    // Browser reads only load the finished pair of state and editability.
    std::lock_guard lock(config_update_mutex());
    verified_through_=0;
    try {
        auto state = observe_();
        if (state == PiHostReadiness::StorageRecovery) {
            publish_storage_hold();
            return;
        }
        if (state == PiHostReadiness::Ready && !owner_.admission_ready())
            state = PiHostReadiness::Starting;
        const bool editable = state == PiHostReadiness::ConfigurationRecovery &&
            !owner_.configuration_validated() &&
            (owner_.draft().has_value() || owner_.store().installation_pending());
        readiness_.store({state, editable, true});
    } catch (...) {
        readiness_.store({PiHostReadiness::Starting, false, false});
    }
}

bool PiRecoveryService::RecoveryView::editable() const {
    return state==PiHostReadiness::ConfigurationRecovery && !validated && (saved || installing);
}

// Called under the configuration lock. A healthy store revision covers managed
// settings; the parser publishes a new immutable draft on every observation.
PiRecoveryService::RecoveryView PiRecoveryService::verified_view(){
    RecoveryView view;
    view.state=observe_();
    if(view.state!=PiHostReadiness::StorageRecovery){
        try { view.revision=owner_.store().recovery_revision(); }
        catch (...) { view.state=PiHostReadiness::StorageRecovery; }
    }
    if(view.state==PiHostReadiness::StorageRecovery){
        publish_storage_hold();
        view.revision=PiManagementJournal::digest("storage-recovery:"+self_+":"+boot_);
        return view;
    }
    if(view.state==PiHostReadiness::Ready && !owner_.admission_ready())view.state=PiHostReadiness::Starting;
    view.binding=binding();
    view.saved=owner_.current_draft();
    view.installing=owner_.store().installation_pending();
    view.validated=owner_.configuration_validated();
    if(view.installing){
        view.web_port=config.web_port;
        view.socket_port=config.socket_port;
    }
    if(view.installing || (view.saved && view.editable()))view.rp1_onboard=pi_settings_use_rp1_gpio();
    return view;
}

PicoHttpResponse PiRecoveryService::render_recovery(const RecoveryView &view, Json known) const {
    Json defaults=Json::array();
    static const auto definitions=Json::parse(controller_document_definitions());
    for(const auto &[section,group]:definitions["pi-config"]["properties"].items())
        for(const auto &[key,rule]:group["properties"].items()){
            (void)rule;
            if(!known.contains(section)||!known[section].contains(key))defaults.push_back(section+"."+key);
        }
    const auto validation=view.state==PiHostReadiness::StorageRecovery?"storage_unavailable":
        view.installing?"initialization":view.validated?"unvalidated":"invalid";
    Json result{{"contract","Wsprry-Control/1"},{"schema","configuration-recovery"},{"binding",view.binding},
        {"capability_revision",capability_revision_},{"revision",view.revision},{"writable",view.editable()},
        {"draft",Json::object()},{"defaulted_fields",std::move(defaults)},{"validation",validation}};
    const auto budget=32768-result.dump().size();
    if(view.saved && !view.installing){
        auto saved=*view.saved;
        saved.source=std::move(known);
        result["draft"]=pi_configuration_recovery_draft(saved,budget);
    }else result["draft"]=pi_configuration_recovery_draft(known,budget);
    return document(result,"configuration-recovery",view.revision);
}

PicoHttpResponse PiRecoveryService::read_recovery(){
    const auto ticket=++arrivals_;
    std::lock_guard reader(readers_);
    try {
        std::unique_lock configuration(config_update_mutex());
        if(ticket<=verified_through_)return cached_document_;
        // A failed refresh must also retire any earlier batch of waiting readers.
        verified_through_=0;
        auto through=arrivals_.load();
        auto view=verified_view();
        for(int attempt=0;attempt<2;++attempt){
            if(cached_view_ && *cached_view_==view){
                verified_through_=through;
                return cached_document_;
            }
            Json known=Json::object();
            if(view.installing){
                known=initial_configuration_draft();
                known["Operation"]["Web Port"]=view.web_port;
                known["Operation"]["Socket Port"]=view.socket_port;
            }else if(view.saved)known=view.saved->source;
            else if(view.validated && owner_.store().initialized())known=owner_.store().settings()["configuration"];
            if(view.rp1_onboard)canonicalize_pi_onboard_backend(known);

            configuration.unlock();
            auto response=render_recovery(view,std::move(known));
            configuration.lock();
            // Only readers already present before this verification can share it.
            through=arrivals_.load();
            auto current=verified_view();
            if(current==view){
                if(response.status==200){
                    cached_document_=std::move(response);
                    cached_view_=std::move(view);
                    verified_through_=through;
                    return cached_document_;
                }
                return response;
            }
            view=std::move(current);
        }
    } catch(const std::exception &) {
        // An unverifiable or changing owner cannot supply an earlier document.
    }
    return controller_target_error(503,"authority_pending");
}

PicoHttpResponse PiRecoveryService::handle(const BrowserRequest &request,bool authorized){
    const auto refuse=[](unsigned status,const char *code){return controller_target_error(status,code);};
    if(!authorized)return refuse(403,"unauthorized");
    if(request.body.size()>32768)return refuse(413,"payload_too_large");
    if(request.method!="GET"&&!request.mutation_context)return refuse(403,"csrf_failed");
    if(request.method=="GET"&&!request.body.empty())return refuse(400,"invalid_shape");
    if(request.path!=recovery_path&&request.path!="/api/control/v1/host/readiness")return refuse(404,"unsupported_resource");
    if (request.path == "/api/control/v1/host/readiness") {
        if (request.method != "GET") return refuse(405,"unsupported_resource");
        const auto snapshot = readiness_.load();
        if (!snapshot.available) return refuse(503,"authority_pending");
        return document({{"contract","Wsprry-Control/1"},{"schema","host-readiness"},{"device_id",self_},
            {"boot_id",boot_},{"role","transmitter"},{"state",state_name(snapshot.state)},
            {"recovery_editable",snapshot.editable}},"host-readiness");
    }
    if(request.method=="GET")return read_recovery();
    std::unique_lock operation(mutex_,std::try_to_lock);
    if(!operation.owns_lock())return refuse(409,"capacity");
    std::unique_lock tone(test_tone_lifecycle_mutex(),std::try_to_lock);
    if(!tone.owns_lock())return refuse(409,"capacity");
    std::unique_lock configuration(config_update_mutex(),std::try_to_lock);
    if(!configuration.owns_lock())return refuse(409,"capacity");
    verified_through_=0;
    bool validating_candidate=false;
    try{
        auto state=observe_();bool healthy=true;std::string revision;
        try{revision=owner_.store().recovery_revision();}catch(...){healthy=false;state=PiHostReadiness::StorageRecovery;}
        if(state==PiHostReadiness::Ready&&!owner_.admission_ready())state=PiHostReadiness::Starting;
        auto saved=owner_.draft();
        const bool installing=healthy&&owner_.store().installation_pending();
        const bool editable=healthy&&(saved.has_value()||installing)&&state==PiHostReadiness::ConfigurationRecovery&&!owner_.configuration_validated();
        const bool save=request.method=="PUT",action=request.method=="POST";
        if(!save&&!action)return refuse(405,"unsupported_resource");
        Json body;try{body=strict_browser_json(request.body,16);}catch(...){return refuse(400,"invalid_json");}
        if(!valid_controller_document(body,save?"configuration-recovery-save":"configuration-recovery-action"))return refuse(400,"invalid_shape");
        const auto bound=binding();
        for(const auto &[field,code]:std::initializer_list<std::pair<const char *,const char *>>{
                {"device_id","target_mismatch"},{"boot_id","boot_changed"},{"profile_generation","profile_changed"},{"connection_generation","connection_changed"}})
            if(body["binding"][field]!=bound[field])return refuse(409,code);
        if(body["capability_revision"]!=capability_revision_)return refuse(409,"capability_changed");
        if(request.revision.empty())return refuse(428,"revision_required");
        if(request.revision!="\""+body["expected_revision"].get<std::string>()+"\"")return refuse(412,"revision_conflict");
        const PiManagedStore::Operation mutation{self_,"1",request.path,body};
        if(healthy&&owner_.store().initialized())if(const auto receipt=owner_.store().replay(mutation))return document(*receipt,"target-operation",(*receipt)["revision"]);
        if(!editable)return refuse(503,"authority_pending");
        if(body["expected_revision"]!=revision)return refuse(412,"revision_conflict");
        if(installing&&(action||body["configuration"]["Operation"]["Transmit"]!=false||
            body["configuration"]["Operation"]["Enable on Boot"]!="Never"))return refuse(400,"candidate_invalid");
        const auto receipt=owner_.execute_recovery(mutation,[&]{
            validating_candidate=true;
            if(action){persist_stock_configuration(body["action"]=="repair");return;}
            auto candidate=body["configuration"];
            persist_recovery_configuration(candidate,saved?saved->source:Json::object());
        });
        return document(receipt,"target-operation",receipt["revision"]);
    }catch(const std::exception &error){
        if(std::string(error.what())=="revision_conflict")return refuse(412,"revision_conflict");
        if(std::string(error.what())=="request_id_reuse")return refuse(409,"request_id_reuse");
        try{(void)owner_.store().recovery_revision();}catch(...){return refuse(503,"authority_pending");}
        if(!validating_candidate)return refuse(503,"authority_pending");
        return refuse(400,"candidate_invalid");
    }
}
} // namespace wsprrypi
