// SPDX-License-Identifier: MIT
#pragma once

#include "device_management/pi_management_journal.hpp"
#include "udp_logging/contract.hpp"
#include <fstream>

namespace wsprrypi {
// Only the INI importer recognizes the former Linux Pi host identity. Keep the
// source bytes for an already-current policy, including its original formatting.
inline std::string migrate_pi_udp_policy(const std::string &bytes, const std::string &identity,
                                         const std::string &machine_id_path = "/etc/machine-id") {
    if (udp::parse(bytes).value("collector_id", udp::Json(nullptr)) == identity) {
        (void)udp::saved_host_policy(bytes, identity);
        return bytes;
    }
    std::ifstream input(machine_id_path);
    std::string machine_id;
    udp::require(bool(input >> machine_id) && machine_id.size() == 32 &&
                 machine_id.find_first_not_of("0123456789abcdef") == std::string::npos &&
                 PiManagementJournal::digest("wsprrypi-device-v1:" + machine_id).substr(0,32) == identity,
                 "udp_policy_binding");
    const auto previous = PiManagementJournal::digest("wsprrypi-wtp-device-v1:" + machine_id).substr(0,32);
    auto policy = udp::saved_host_policy(bytes, previous);
    policy["collector_id"] = identity;
    return policy.dump();
}
}
