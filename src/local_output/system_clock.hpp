#pragma once

#include "NativeExecution/include/native_execution/job_service.hpp"

namespace wsprrypi {

// Conservative host UTC/monotonic pair. Linux kernel NTP maximum error is
// included; a host without that evidence reports unsynchronized.
class PiSystemClock final : public wsprrypico::native_execution::Clock {
public:
    wsprrypico::native_execution::ClockSnapshot snapshot() const override;
};

} // namespace wsprrypi
