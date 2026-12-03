#pragma once

#include "NativeExecution/include/native_execution/job_service.hpp"

#include <string>
#include <array>
#include <cstdint>
#include <functional>

namespace wsprrypi {

// A 128-bit identifier derived from the Linux machine ID or macOS host UUID.
// Each platform uses a distinct hash domain. Authentication is independent.
std::string pi_device_id();
// Trusted native controller startup only. Install before first identity use;
// the source reads the service account's independently owned persistent record.
void select_controller_identity_source(std::function<std::string()>);
// Existing OS mapping, retained for established installations and Pi roles.
std::string legacy_device_id();
// Explicit file source for existing Linux software fixtures. No CLI, INI,
// environment, browser, or network request can select this source.
std::string pi_device_id(const std::string& machine_id_path);
// Pure Mac mapping used by the OS producer and cross-platform golden tests.
std::string pi_macos_device_id(const std::array<std::uint8_t,16>& host_uuid);
namespace testing {
// Actual-main, separate-installation software fixtures only. Must be selected
// before first identity use; never exposed by production arguments or input.
void select_pi_device_identity(const std::string &identity);
bool pi_device_identity_selected();
}

class PiBootIdentity final : public wsprrypico::native_execution::IdentitySource {
public:
    std::string new_boot_id() override;
};

} // namespace wsprrypi
