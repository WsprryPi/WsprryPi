// SPDX-License-Identifier: MIT
#include "application_control/migration_packages.hpp"
#include <cassert>

int main() {
    using Json = nlohmann::json;
    using wsprrypi::detail::complete_migration_packages;
    const std::string hash(64, 'a');
    Json tx = {{"phase","held"}, {"predecessor", {{"/usr/local/bin/wsprrypi",hash},
        {"/etc/systemd/system/wsprrypi.service",hash},
        {"/etc/systemd/system/wsprrypi-maintenance.service",hash}}}};
    for (const auto *name : {"wsprrypi-core","wsprrypi","wsprrypi-web"}) {
        tx["targets"][name] = {{"version","4.0.0-1+trixie"},{"sha",hash},
                               {"arch",std::string(name)=="wsprrypi-core" ? "arm64" : "all"}};
        tx["configured"].push_back(name);
        tx["unpacked"].push_back(name);
        assert(complete_migration_packages(tx) == (tx["targets"].size()==1));
    }
    tx["predecessor"]["/etc/systemd/system/wsprrypi-web.service"] = hash;
    assert(complete_migration_packages(tx));
    for (const auto *field : {"driver","packageSchedule","unchanged","newStation"}) {
        auto invalid=tx;
        invalid[field]=false;
        assert(!complete_migration_packages(invalid));
    }
    for (const auto *field : {"configured","unpacked"}) {
        auto invalid=tx;
        invalid[field][0]="wsprrypi-web";
        assert(!complete_migration_packages(invalid));
        invalid[field].erase(0);
        assert(!complete_migration_packages(invalid));
    }
    for (const auto *field : {"arch","sha","version"}) {
        auto invalid=tx;
        invalid["targets"]["wsprrypi-web"][field]="other";
        assert(!complete_migration_packages(invalid));
    }
}
