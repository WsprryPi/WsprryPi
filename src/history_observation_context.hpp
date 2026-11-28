// SPDX-License-Identifier: MIT
#pragma once

#include "history_observation.hpp"
#include "scheduling.hpp"

namespace wsprrypi::history {
// Executed under the scheduler's existing request ownership. Copies only the
// allowlisted fields from the selected immutable execution and provenance.
std::optional<Context> capture_context(
    const TransmissionRequest &, const ::TransmissionRequest &, FramePlan,
    const WsprRuntimeStatusSnapshot::GpioCorrectionProvenance *) noexcept;
} // namespace wsprrypi::history
