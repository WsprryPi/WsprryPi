// SPDX-License-Identifier: MIT
#pragma once
#include "pi_band_selector_runtime.hpp"
struct ArgParserConfig;
class WsprTransmitter;
namespace wsprrypi::pi_selector {
void bind_outputs(const ArgParserConfig &, WsprTransmitter &);
void initialize_outputs();
void shutdown_outputs(bool rf_inactive);
void set_selector_simulation_fixture(Outputs);
} // namespace wsprrypi::pi_selector
