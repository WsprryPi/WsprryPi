#pragma once

#include "config_types.hpp"
#include "test_tone_types.hpp"
#include "transmission_request.hpp"
#include "wspr_transmit_types.hpp"

#include <cstdint>
#include <string>
void prepare_rp1_wspr_frame(const ArgParserConfig &, TransmissionRequest &);
bool apply_direct_rp1_development_confirmation_bridge(
    const ArgParserConfig &, TransmissionRequest &, std::string *);
void apply_test_tone_rp1_development_confirmation_bridge(
    const ParsedTestToneRequest::Rp1DevelopmentConfirmation &,
    const ArgParserConfig &, TransmissionRequest &);
void reset_rp1_development_reconcile_invoker_bridge() noexcept;
