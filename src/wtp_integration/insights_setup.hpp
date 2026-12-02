// SPDX-License-Identifier: MIT
#pragma once
#include "browser_api.hpp"
#include "native_socket.hpp"
#include <charconv>
#include <optional>
#include <algorithm>
#include <string_view>

namespace wsprrypi::insights {
using Json = nlohmann::json;
struct StationRequest {
    std::string action, device, collector{}, revision{}, ticket{};
    std::optional<bool> restart_target{};
};
inline bool fields(const Json &v, std::initializer_list<const char *> names) {
    return v.is_object() && v.size() == names.size() &&
        std::all_of(names.begin(), names.end(), [&](auto name) { return v.contains(name); });
}
inline bool presence(const Json &value, const std::string &device) {
    return fields(value, {"device_id", "package"}) && value["device_id"] == device &&
        (value["package"] == "installed" || value["package"] == "missing" || value["package"] == "unknown");
}
inline bool hex(const Json &v, size_t n) {
    return v.is_string() && v.get_ref<const std::string &>().size() == n &&
        v.get_ref<const std::string &>().find_first_not_of("0123456789abcdef") == std::string::npos;
}
inline bool destination(const Json &v) {
    if (!v.is_string()) return false;
    std::string_view origin=v.get_ref<const std::string &>();
    if(!origin.starts_with("https://")||origin.size()>320)return false;
    origin.remove_prefix(8);
    if(origin.empty())return false;
    std::string_view port;
    if(origin.front()=='['){
        const auto end=origin.find(']');
        if(end==std::string_view::npos)return false;
        in6_addr address{};
        if(inet_pton(AF_INET6,std::string(origin.substr(1,end-1)).c_str(),&address)!=1)return false;
        port=origin.substr(end+1);
    }else{
        const auto end=origin.find(':');
        auto host=origin.substr(0,end);
        if(end!=std::string_view::npos)port=origin.substr(end);
        if(host.empty()||host.size()>253||host.back()=='.')return false;
        while(!host.empty()){
            const auto dot=host.find('.');
            const auto label=host.substr(0,dot);
            if(label.empty()||label.size()>63||label.front()=='-'||label.back()=='-'||
                label.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-")!=std::string_view::npos)return false;
            if(dot==std::string_view::npos)break;
            host.remove_prefix(dot+1);
        }
    }
    if(port.empty())return true;
    if(port.size()<2||port.front()!=':'||port[1]=='0')return false;
    unsigned number{};
    const auto parsed=std::from_chars(port.data()+1,port.data()+port.size(),number);
    return parsed.ec==std::errc{}&&parsed.ptr==port.data()+port.size()&&number<=65535&&number!=443;
}
inline bool state(const Json &v) {
    if (!fields(v, {"package","enrollment","requested","workers","producer","startup","collector","pending","revision","upload","remote","ack","ack_origin","reassignment"})) return false;
    if (v.at("package") != "installed") {
        return (v.at("package") == "missing" || v.at("package") == "unavailable") &&
            v.at("enrollment").is_null() && v.at("requested").is_null() && v.at("workers").is_null() &&
            v.at("producer").is_null() && v.at("startup").is_null() && v.at("collector").is_null() &&
            v.at("pending").is_null() && v.at("revision").is_null() && v.at("upload").is_null() &&
            v.at("remote").is_null() && v.at("ack_origin").is_null() && v.at("ack").is_null() && v.at("reassignment") == false;
    }
    const auto &remote=v.at("remote");
    bool remote_valid=remote.is_null()||remote=="accepted"||remote=="withheld";
    if(remote.is_string()){
        const auto &code=remote.get_ref<const std::string &>();
        remote_valid=remote_valid||(code.size()==3&&code.front()>='1'&&code.front()<='5'&&code.find_first_not_of("0123456789")==std::string::npos);
    }
    return remote_valid && (v.at("revision").is_null()||hex(v.at("revision"),64)) &&
        (v.at("reassignment")!=true||hex(v.at("revision"),64)) &&
        (v.at("upload").is_null()||v.at("upload").is_boolean()) &&
        (v.at("upload")!=true||(v.at("requested")==true&&v.at("enrollment")=="ready"&&v.at("pending").is_null()&&destination(v.at("collector")))) &&
        (v.at("pending").is_null()||destination(v.at("pending"))) && (v.at("ack_origin").is_null()||destination(v.at("ack_origin"))) &&
        (v.at("enrollment") == "ready" || v.at("enrollment") == "invalid" || v.at("enrollment") == "pending") &&
        v.at("requested").is_boolean() && (v.at("workers") == "running" || v.at("workers") == "stopped" || v.at("workers") == "partial") &&
        (v.at("producer").is_boolean() || v.at("producer").is_null()) && (v.at("startup").is_boolean() || v.at("startup").is_null()) &&
        (v.at("collector").is_null() || destination(v.at("collector"))) &&
        (v.at("ack").is_null() || (v.at("ack").is_number_unsigned() && v.at("ack").get<std::uint64_t>() <= 253402300799ULL)) &&
        v.at("reassignment").is_boolean();
}
inline bool reading(const Json &v, const Json &binding) {
    return fields(v, {"binding","ticket","station"}) && v.at("binding") == binding &&
        hex(v.at("ticket"),32) && state(v.at("station"));
}
inline bool change(const Json &v) {
    if (!fields(v, {"binding","ticket","action","collector"}) || !hex(v.at("ticket"),32)) return false;
    const auto &action = v.at("action");
    return action == "disable" ? v.at("collector").is_null() :
        (action == "enable" || action == "reassign") && destination(v.at("collector"));
}
} // namespace wsprrypi::insights
