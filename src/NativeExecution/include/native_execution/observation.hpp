// SPDX-License-Identifier: MIT
#pragma once
#include "native_execution/job_service.hpp"
#include <array>
namespace wsprrypico::native_execution {
inline std::string state_name(State s) {
    constexpr std::array names{"empty", "loaded", "armed", "running",
                               "complete", "aborted", "missed", "failed"};
    return names.at(static_cast<unsigned>(s));
}
}
