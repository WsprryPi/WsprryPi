// SPDX-License-Identifier: MIT
#pragma once
#include <atomic>
namespace wsprrypi::testing {
// Only adds a hold. Releasing it cannot override installer state.
extern std::atomic<unsigned> firmware_holds;
struct FirmwareHold {
    FirmwareHold(){++firmware_holds;}
    FirmwareHold(const FirmwareHold &)=delete;
    ~FirmwareHold(){--firmware_holds;}
};
}
