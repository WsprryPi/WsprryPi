// SPDX-License-Identifier: MIT
#pragma once
#include <array>
#include "device_management/pi_pair_records.hpp"
#include "device_management/pi_pair_peers.hpp"
#include "device_management/pi_pair_operations.hpp"
#include "device_management/pi_pair_history.hpp"
#include "device_management/management_browser_session.hpp"
#include "device_management/browser_http.hpp"

namespace wsprrypi::test {
inline std::unique_ptr<PiPairHistory> seeded_pair_history(const std::string &directory,bool controller){
    using Json=nlohmann::json;
    const auto id=[](char value){return std::string(32,value);};
    const auto require=[](bool value){if(!value)throw std::runtime_error("paired fixture history initialization failed");};
    std::array<unsigned char,32> bytes{};
    bytes.fill(7);
    const PiPairSecret secret(bytes);
    const auto self=id(controller?'b':'a');auto result=std::make_unique<PiPairHistory>(directory,self);ManagementBrowserSessions sessions;
    httplib::Request request;request.method="POST";request.path="/api/control/v1/host/pairing/window";request.target=request.path;request.remote_addr="192.168.1.20";
    request.headers={{"Host","device.local"},{"Origin","http://device.local"},{"Content-Type","application/json"},{"X-WsprryPico-Request","1"}};
    request.body=Json{{"contract","Wsprry-Control/1"},{"schema","pair-window"},{"operation_id",id('e')},{"action","recover"},{"expected_authorization_generation","0"}}.dump();
    httplib::Response response;require(sessions.establish(request,response));const auto cookie=response.get_header_value("Set-Cookie");
    request.headers.emplace("Cookie",cookie.substr(0,cookie.find(';')));request.headers.emplace("X-WsprryPi-CSRF",response.get_header_value("X-WsprryPi-CSRF"));
    const auto principal=sessions.authorize_local_mutation(request,{true,"device.local",{},{{"192.168.1.10","255.255.255.0"}}});require(principal.has_value());
    result->recover_access(*browser_http_request(request),*principal,sessions);const auto before=result->snapshot();auto catalog=parse_pi_pair_catalog(before.catalog.bytes,self),peers=parse_pi_pair_peers(before.peers->bytes,self);
    Json pair{{"schema","pi-management-pair/1"},{"self_id",self},{"peer_id",id(controller?'a':'b')},{"pair_id",id('c')},
        {"authorization_generation","1"},{"role","manager"},{"state","active"},{"pending",nullptr},{"previous",nullptr},
        {"current",{{"epoch","1"},{"tls_psk",secret.storage_encoding()},{"service_ms","0"},{"connections","0"}}},{"receipt",nullptr},{"retirement_verifier",secret.storage_encoding()}};
    if(controller)peers["profiles"].push_back({{"profile_id",id('9')},{"profile_generation","1"},{"target_id",id('a')},
        {"endpoint",{{"host","target.local"},{"port",31418}}},{"pair",pair},{"stage","active"},{"initial_operation_id",id('8')},{"initial_request_digest",std::string(64,'e')}});
    else {catalog["authorization_generation"]="1";catalog["active"]=pair;}
    auto operations=parse_pi_pair_operations(before.operations.bytes,self);
    if(!controller)operations["entries"].push_back({{"scope","paired"},{"principal_id",id('b')},{"target_id",self},{"pair_id",id('c')},
        {"authorization_generation","1"},{"operation_id",id('c')},{"request_digest",std::string(64,'e')},{"state","committed"},
        {"result_digest",std::string(64,'f')},{"unresolved",false},{"receipt",nullptr},{"continuation",nullptr}});
    result->publish(before,catalog,operations,peers);return result;
}
}
