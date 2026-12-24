#pragma once

#include <cerrno>
#include <csignal>
#include <cstring>
#include <string>
#include <string_view>

namespace wsprrypi {
// A requested stop cancels startup. It never grants route readiness.
inline bool rp1StartupCancelled(int signal) noexcept {
  return signal == SIGTERM;
}

// Log classification only. Neither outcome grants readiness or clears a fault.
inline const char *rp1RebootDiagnostic(const char *phase, const char *reboot_idle,
                                      const char *upgrade_idle, std::string_view domain,
                                      const std::string &fault) {
  if (!phase || fault != std::string("Could not open canonical RP1 GPCLK provider: ") +
                            std::strerror(ENOENT))
    return nullptr;
  if (std::string_view(phase) == "activation" && reboot_idle &&
      std::string_view(reboot_idle) == "1" && !upgrade_idle && domain == "manager-socket-absent")
    return "RP1 GPCLK provider activation pending after reboot. Transmission remains inhibited.";
  if (std::string_view(phase) == "removed" && upgrade_idle &&
      std::string_view(upgrade_idle) == "1" && !reboot_idle && domain == "upgrade-pending")
    return "RP1 GPCLK route intentionally removed. Transmission remains inhibited until explicit restoration.";
  if (std::string_view(phase) == "route" && upgrade_idle &&
      std::string_view(upgrade_idle) == "1" && !reboot_idle && domain == "upgrade-pending")
    return "Awaiting RP1 GPCLK route restoration after reboot. Transmission remains inhibited.";
  return nullptr;
}
} // namespace wsprrypi
