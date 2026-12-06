// SPDX-License-Identifier: MIT
#pragma once
#include "companion_files.hpp"
namespace wsprrypi {
class DeviceCatalog;
// Recover the owning journals before capture. This read-only operation invokes
// actual validators and preserves absence; it does not enroll or start workers.
std::vector<CompanionFile> capture_application_companions(const std::string &configuration_namespace,
    const std::string &identity,DeviceCatalog *,bool importing_pi_ini = false);
inline std::vector<CompanionFile> capture_application_companions(const std::string &name,const std::string &identity,DeviceCatalog &catalog){
    return capture_application_companions(name,identity,&catalog);
}
} // namespace wsprrypi
