// SPDX-License-Identifier: MIT
#pragma once

#include "json.hpp"
#include <algorithm>
#include <string>

namespace wsprrypi::detail {
// Only the split station daemon consumes this private APT migration witness.
// Service, route, process, and schedule authorization are checked separately.
inline bool complete_migration_packages(const nlohmann::json &tx) {
    if (!tx.is_object() || !tx.contains("targets") || !tx.contains("phase") ||
        tx.at("phase") != "held" || tx.contains("newStation") || tx.contains("unchanged") ||
        tx.contains("driver") || tx.contains("packageSchedule") ||
        !tx.contains("predecessor") || !tx.at("predecessor").is_object()) return false;
    const auto &targets = tx.at("targets");
    const auto &prior = tx.at("predecessor");
    const bool web = prior.contains("/etc/systemd/system/wsprrypi-web.service");
    if (!prior.contains("/usr/local/bin/wsprrypi") ||
        !prior.contains("/etc/systemd/system/wsprrypi.service") ||
        !prior.contains("/etc/systemd/system/wsprrypi-maintenance.service") ||
        !targets.is_object() || targets.size() != (web ? 3u : 1u) ||
        !targets.contains("wsprrypi-core") ||
        (web && (!targets.contains("wsprrypi-web") || !targets.contains("wsprrypi")))) return false;
    for (auto field : {"unpacked", "configured"}) {
        if (!tx.contains(field) || !tx.at(field).is_array() || tx.at(field).size() != targets.size()) return false;
        const auto &members = tx.at(field);
        for (auto it = targets.begin(); it != targets.end(); ++it)
            if (std::count(members.begin(), members.end(), it.key()) != 1) return false;
    }
    const auto &core = targets.at("wsprrypi-core");
    if (!core.contains("version") || !core.at("version").is_string() ||
        core.at("version").get_ref<const std::string &>().empty()) return false;
    for (auto it = targets.begin(); it != targets.end(); ++it) {
        const auto &item = it.value();
        if (!item.is_object() || item.size() != 3 || !item.contains("version") ||
            item.at("version") != core.at("version") || !item.contains("arch") ||
            !item.contains("sha") || !item.at("sha").is_string()) return false;
        const auto &arch = item.at("arch");
        if (it.key() == "wsprrypi-core" ? (arch != "arm64" && arch != "armhf") : arch != "all") return false;
        const auto &digest = item.at("sha").get_ref<const std::string &>();
        if (digest.size() != 64 || digest.find_first_not_of("0123456789abcdef") != std::string::npos) return false;
    }
    return true;
}
}
