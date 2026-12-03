// SPDX-License-Identifier: MIT
#pragma once
#include <functional>
namespace wsprrypi {
// Parent-owned legacy recurrence fence. Manual and one-shot requests use separate admission checks.
enum class LegacyRecurrenceAdmission {Open,DrainAcceptedPair,Native,Held};
void set_legacy_recurrence_admission(std::function<LegacyRecurrenceAdmission()>);
LegacyRecurrenceAdmission legacy_recurrence_admission() noexcept;
bool legacy_recurrence_admitted() noexcept;
}
