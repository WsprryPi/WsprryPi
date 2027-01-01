// SPDX-License-Identifier: MIT
#pragma once
#include <stdexcept>

bool runtime_firmware_busy() noexcept;

class PrivilegedNetworkAdmin;
void persist_runtime_transmit_disabled();
namespace wsprrypi {
struct FirmwareMaintenance final : std::runtime_error {
    FirmwareMaintenance():std::runtime_error("pico_firmware_maintenance"){}
};

// Synchronous request scope only. Background progress, already accepted Stop,
// recovery and receipt completion must remain possible during maintenance.
class FirmwareMutation {
    using Probe=bool (*)() noexcept;
    inline static thread_local const FirmwareMutation *current_{};
    // Only the compensating network-policy restore and the disable write
    // following an accepted local Stop may complete through a new hold.
    friend class ::PrivilegedNetworkAdmin;
    friend void ::persist_runtime_transmit_disabled();
    inline static thread_local unsigned completing_{};
    struct Completion {
        Completion(){++completing_;}
        Completion(const Completion &)=delete;
        ~Completion(){--completing_;}
    };
    const FirmwareMutation *previous_=current_;
    Probe probe_;
public:
    explicit FirmwareMutation(Probe probe):probe_(probe){current_=this;}
    FirmwareMutation(const FirmwareMutation &)=delete;
    ~FirmwareMutation(){current_=previous_;}
    static bool blocked() noexcept {
        if(completing_)return false;
        for(auto scope=current_;scope;scope=scope->previous_)
            if(scope->probe_ && scope->probe_())return true;
        return false;
    }
    static void check(){if(blocked())throw FirmwareMaintenance();}
};
}
