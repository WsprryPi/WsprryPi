// SPDX-License-Identifier: MIT
#pragma once
#ifdef WSPRRYPI_PACKAGED
#define WSPRRYPI_DEVICE_MANAGEMENT_PREFIX "/usr"
#else
#define WSPRRYPI_DEVICE_MANAGEMENT_PREFIX "/usr/local"
#endif
#include "insights_setup.hpp"
#ifdef __linux__
#include "rp1_provider_process.hpp"
#include <unistd.h>
#endif

namespace wsprrypi::insights {
inline Json unavailable(std::string package) {
    return {{"package",std::move(package)},{"enrollment",nullptr},{"requested",nullptr},{"workers",nullptr},
        {"producer",nullptr},{"startup",nullptr},{"collector",nullptr},{"pending",nullptr},{"revision",nullptr},{"upload",nullptr},{"remote",nullptr},
        {"ack",nullptr},{"ack_origin",nullptr},{"reassignment",false}};
}
inline Json station(const StationRequest &request) {
    const auto &action=request.action;
#ifdef __linux__
    constexpr auto helper=WSPRRYPI_DEVICE_MANAGEMENT_PREFIX "/lib/wsprrypi/history_install.py";
    if (::access(helper,R_OK) == 0) {
        // Fixed executable and argv; never forward station stderr or raw helper output.
        std::vector<std::string> args{"/usr/bin/python3","-I",helper,"setup-"+action,request.device};
        if (action=="enable" || action=="reassign")
            args.insert(args.end(),{request.collector,request.revision,request.ticket});
        if (action=="restart") args.push_back(request.restart_target.value()?"on":"off");
        const auto timeout=std::chrono::seconds(action=="presence"?2:action=="restart"?8:action=="status"?24:90);
        auto result=strict_browser_json(runRp1ProviderProcess(args,timeout),8);
        if (action=="presence" && presence(result,request.device)) return result;
        if (action=="restart" && fields(result,{"restart"}) && (result["restart"]=="deferred"||result["restart"]=="queued"||result["restart"]=="current")) return result;
        if (action=="restart" || !state(result)) throw std::runtime_error("invalid_station_control_response");
        return result;
    }
#endif
    if (action=="presence") return {{"device_id",request.device},{"package","unknown"}};
    if (action!="status") throw std::runtime_error("station_control_unavailable");
    return unavailable("unavailable");
}
} // namespace wsprrypi::insights

#undef WSPRRYPI_DEVICE_MANAGEMENT_PREFIX
