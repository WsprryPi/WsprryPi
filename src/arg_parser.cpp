/**
 * @file arg_parser.cpp
 * @brief Parse runtime startup choices and frequency-entry syntax.
 *
 * This project is is licensed under the MIT License. See LICENSE.md
 * for more information.
 *
 * Copyright © 2023-2026 Lee C. Bussy (@LBussy). All rights reserved.
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to
 * deal in the Software without restriction, including without limitation the
 * rights to use, copy, modify, merge, publish, distribute, sublicense, and/or
 * sell copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in
 * all copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */

// Primary header for this source file
#include "arg_parser.hpp"
#include "backend_capabilities.hpp"
#include "pi_managed_host_runtime.hpp"
#include "pi_band_selector_domain.hpp"
#include "test_tone_frequency_plan.hpp"
#include "arg_parser_internal.hpp"

// Project headers
#include "config_handler.hpp"
#include "application_storage/application_state.hpp"
#include "WSPR-Transmitter/src/usb_adapter_identity.hpp"
#ifndef _WIN32
#include "WSPR-Transmitter/src/linux_i2c_identity.hpp"
#endif
#if defined(__APPLE__) && defined(WSPRRYPI_SI5351_TRANSPORT)
#include "WSPR-Transmitter/src/mcp2221a_macos.hpp"
#endif
#include "logging.hpp"
#include "privileged_network_runtime.hpp"
#include "scheduling.hpp"
#include "signal_handler.hpp"
#include "system_clock_frequency_estimate.hpp"
#include "band_lookup.hpp"
#include "version.hpp"

// Standard library headers
#include <algorithm>
#include <atomic>
#include <cctype>
#include <cmath>
#include <cstring>
#include <mutex>
#include <optional>
#include <regex>
#include <sstream>
#include <stdexcept>
#include <charconv>
#include <string>
#include <utility>
#include <vector>

// System headers
#if !WSPRRYPI_CONTROLLER_ONLY
#include <getopt.h>
#endif

/**
 * @brief Instance of BandLookup.
 *
 * This instance of BandLookup is used to translate frequency representations:
 * - Converts from a short-hand (Hx) to a higher order (e.g., MHz) and vice versa.
 * - Validates frequency values.
 * - Translates terms (e.g., "20m") into a valid WSPR frequency.
 *
 * Use this instance for any operations requiring frequency conversions and validation
 * within the WSPR system.
 */
BandLookup lookup;

/**
 * @brief Deferred saved-configuration reload notification.
 *
 * Verified persistence advances the generation and signals the scheduler.
 * Runtime application waits until transmitter ownership permits it.
 */
std::atomic<bool> ini_reload_pending(false);
std::atomic<std::uint64_t> ini_reload_generation(0);
static std::atomic<bool> startup_config_handoff_ready{false};
std::atomic<bool> startup_diagnostic_deferral_enabled{false};
static std::mutex deferred_startup_diagnostics_mtx;

struct DeferredStartupDiagnostic
{
    LogLevel level = INFO;
    std::string message;
};

static std::vector<DeferredStartupDiagnostic> deferred_startup_diagnostics;

/**
 * @brief Atomic flag indicating that a new PPM value needs to be applied.
 *
 * Set to `true` when a new PPM value has been received, signaling that
 * subsystems should reload or reconfigure based on the new frequency offset.
 */
std::atomic<bool> ppm_reload_pending(false);

/**
 * @brief List of allowed WSPR power levels.
 *
 * This constant vector stores the permitted power levels for WSPR transmissions.
 * Each element in the vector represents a discrete power setting (in dBm) that can be used
 * for a WSPR message. The defined levels ensure that only valid and recognized power levels
 * are applied during transmissions.
 *
 * The allowed power levels are: 0, 3, 7, 10, 13, 17, 20, 23, 27, 30, 33, 37, 40, 43, 47, 50, 53, 57, 60.
 */
const std::vector<int> wspr_power_levels = {0, 3, 7, 10, 13, 17, 20, 23, 27, 30, 33, 37, 40, 43, 47, 50, 53, 57, 60};

namespace
{
    struct DirectToneStartupRequest
    {
        WsprFrequencyEntry entry{};
        double actual_rf_frequency_hz = 0.0;
    };

    std::optional<DirectToneStartupRequest> direct_tone_startup_request;

    struct QrssStartupRequest
    {
        std::string message;
        double frequency_hz = 0.0;
        double dot_seconds = 0.0;
    };

    std::optional<QrssStartupRequest> qrss_startup_request;

    struct FskcwStartupRequest
    {
        std::string message;
        double mark_frequency_hz = 0.0;
        double space_frequency_hz = 0.0;
        double dot_seconds = 0.0;
    };

    std::optional<FskcwStartupRequest> fskcw_startup_request;

    struct DfcwStartupRequest
    {
        std::string message;
        double dot_frequency_hz = 0.0;
        double dash_frequency_hz = 0.0;
        double dot_seconds = 0.0;
    };

    std::optional<DfcwStartupRequest> dfcw_startup_request;

    void sync_wspr_mode_config(ArgParserConfig &cfg)
    {
        cfg.wspr.callsign = cfg.callsign;
        cfg.wspr.grid_square = cfg.grid_square;
        cfg.wspr.power_dbm = cfg.power_dbm;
        cfg.wspr.frequencies = cfg.frequencies;
        cfg.wspr.audio_offset_hz = cfg.wspr_audio_offset_hz;
        cfg.wspr.planner_preference = cfg.wspr_planner_preference;
    }

#if !WSPRRYPI_CONTROLLER_ONLY
    void sync_cw_mode_config(ArgParserConfig &cfg)
    {
        cfg.qrss.dot_seconds = cfg.modulation_dot_seconds;
        cfg.fskcw.dot_seconds = cfg.modulation_dot_seconds;
        cfg.dfcw.dot_seconds = cfg.modulation_dot_seconds;
        cfg.fskcw.mark_frequency_hz =
            cfg.fskcw.space_frequency_hz + cfg.modulation_fsk_offset_hz;
        cfg.dfcw.dash_frequency_hz =
            cfg.dfcw.dot_frequency_hz + cfg.modulation_fsk_offset_hz;
    }
#endif

    bool persisted_qrss_config_available(const ArgParserConfig &cfg) noexcept
    {
        return !cfg.qrss.message.empty() &&
               cfg.qrss.frequency_hz > 0.0 &&
               cfg.qrss.dot_seconds > 0.0;
    }

    bool persisted_fskcw_config_available(const ArgParserConfig &cfg) noexcept
    {
        return !cfg.fskcw.message.empty() &&
               cfg.fskcw.mark_frequency_hz > 0.0 &&
               cfg.fskcw.space_frequency_hz > 0.0 &&
               cfg.fskcw.mark_frequency_hz > cfg.fskcw.space_frequency_hz &&
               cfg.fskcw.dot_seconds > 0.0;
    }

    bool persisted_dfcw_config_available(const ArgParserConfig &cfg) noexcept
    {
        return !cfg.dfcw.message.empty() &&
               cfg.dfcw.dot_frequency_hz > 0.0 &&
               cfg.dfcw.dash_frequency_hz > 0.0 &&
               cfg.dfcw.dot_frequency_hz != cfg.dfcw.dash_frequency_hz &&
               cfg.dfcw.dot_seconds > 0.0;
    }

    static std::string get_wspr_gpio_suffix_for_entry(
        const WsprFrequencyEntry &entry,
        const ArgParserConfig &config,
        BandLookup &lookup)
    {
        int gpio = kSelectorGpioUnset;
        bool active_high = false;
        bool enabled = false;

        if (entry.selector_gpio != kSelectorGpioUnset)
        {
            gpio = entry.selector_gpio;
            active_high = entry.selector_gpio_active_high;
            enabled = true;
        }

        if (!enabled)
        {
            return "";
        }

        return " (GPIO" +
               std::to_string(gpio) +
               (active_high ? "H)" : "L)");
    }

} // namespace

bool arg_parser_internal::persisted_qrss_config_available(
    const ArgParserConfig &cfg) noexcept
{
    return ::persisted_qrss_config_available(cfg);
}

bool arg_parser_internal::persisted_fskcw_config_available(
    const ArgParserConfig &cfg) noexcept
{
    return ::persisted_fskcw_config_available(cfg);
}

bool arg_parser_internal::persisted_dfcw_config_available(
    const ArgParserConfig &cfg) noexcept
{
    return ::persisted_dfcw_config_available(cfg);
}

std::string arg_parser_internal::get_wspr_gpio_suffix_for_entry(
    const WsprFrequencyEntry &entry,
    const ArgParserConfig &config,
    BandLookup &lookup)
{
    return ::get_wspr_gpio_suffix_for_entry(entry, config, lookup);
}

void defer_startup_diagnostic(LogLevel level, std::string message)
{
    std::lock_guard<std::mutex> lock(deferred_startup_diagnostics_mtx);
    deferred_startup_diagnostics.push_back(
        DeferredStartupDiagnostic{level, std::move(message)});
}

#if !WSPRRYPI_CONTROLLER_ONLY
static void clear_deferred_startup_diagnostics()
{
    std::lock_guard<std::mutex> lock(deferred_startup_diagnostics_mtx);
    deferred_startup_diagnostics.clear();
}
#endif

void emit_deferred_startup_diagnostics()
{
    std::vector<DeferredStartupDiagnostic> pending;
    {
        std::lock_guard<std::mutex> lock(deferred_startup_diagnostics_mtx);
        pending.swap(deferred_startup_diagnostics);
    }

    for (const auto &diagnostic : pending)
    {
        llog.logS(diagnostic.level, diagnostic.message);
    }
}

void set_startup_diagnostic_deferral(bool enabled) noexcept
{
    startup_diagnostic_deferral_enabled.store(enabled, std::memory_order_release);
}

// Called after saved-setting persistence, never by filesystem polling.
void notify_saved_configuration_changed()
{
    if (exiting_wspr.load(std::memory_order_acquire))
    {
        llog.logS(DEBUG, "Ignoring saved settings reload while shutdown is in progress.");
        return;
    }

    const std::uint64_t generation =
        ini_reload_generation.fetch_add(1, std::memory_order_acq_rel) + 1U;
    ini_reload_pending.store(true, std::memory_order_release);

    const bool should_defer = transmitter_reload_should_defer();
    llog.logS(
        DEBUG,
        "Saved settings reload defer predicate snapshot: ",
        transmitter_reload_defer_debug_snapshot());

    if (should_defer)
    {
        llog.logS(
            INFO,
            "Saved settings changed during transmission.");
        llog.logS(
            INFO,
            "Deferring managed reload until the current TX completes (generation ",
            generation,
            ").");
        return;
    }

    llog.logS(INFO, "Saved settings changed, reloading.");
    (void)set_config(true);
}

static void normalize_wspr_callsign(std::string &callsign)
{
    std::transform(callsign.begin(), callsign.end(), callsign.begin(), ::toupper);
}

static bool is_valid_runtime_transmit_gpio(int gpio) noexcept
{
    return is_supported_transmit_gpio(gpio);
}

static std::string transmit_gpio_validation_message()
{
    std::ostringstream oss;
    oss << "Invalid transmit GPIO. Supported GPIO values: ";

    for (std::size_t i = 0; i < kSupportedTransmitGpio.size(); ++i)
    {
        if (i != 0U)
        {
            oss << ", ";
        }

        oss << kSupportedTransmitGpio[i];
    }

    oss << ".";
    return oss.str();
}

static std::vector<std::string> split_frequency_tokens(const std::string &);

static bool validate_pi_io_gpio_assignments(
    const ArgParserConfig &candidate,
    std::string *error_message)
{
    struct ReservedAssignment
    {
        int gpio;
        const char *label;
    };

    std::vector<ReservedAssignment> reserved_assignments;
    if (candidate.use_led && candidate.led_pin >= 0)
    {
        reserved_assignments.push_back({candidate.led_pin, "Transmit LED"});
    }
    if (candidate.use_shutdown && candidate.shutdown_pin >= 0)
    {
        reserved_assignments.push_back({candidate.shutdown_pin, "Shutdown Button"});
    }
    if (candidate.use_amp && candidate.amp_pin >= 0)
    {
        reserved_assignments.push_back({candidate.amp_pin, "Amp Control"});
    }

    const bool gpio_rf_output_reserved =
        transmit_backend_uses_gpio_output(candidate.transmit_backend) &&
        is_supported_transmit_gpio(candidate.gpio_tx_pin);

    if (gpio_rf_output_reserved)
    {
        for (const ReservedAssignment &reserved : reserved_assignments)
        {
            if (reserved.gpio != candidate.gpio_tx_pin)
            {
                continue;
            }

            if (error_message != nullptr)
            {
                *error_message = "GPIO" + std::to_string(candidate.gpio_tx_pin) +
                                 " is reserved by GPIO RF Output.";
            }
            return false;
        }
    }

    for (std::size_t i = 0; i < reserved_assignments.size(); ++i)
    {
        for (std::size_t j = i + 1; j < reserved_assignments.size(); ++j)
        {
            if (reserved_assignments[i].gpio != reserved_assignments[j].gpio)
            {
                continue;
            }

            if (error_message != nullptr)
            {
                *error_message =
                    "GPIO" + std::to_string(reserved_assignments[i].gpio) +
                    " is assigned to both " + reserved_assignments[i].label +
                    " and " + reserved_assignments[j].label + ".";
            }
            return false;
        }
    }

    const auto selector_pin_available = [&](int gpio)
    {
        if (gpio_rf_output_reserved && gpio == candidate.gpio_tx_pin)
        {
            if (error_message != nullptr)
            {
                *error_message = "GPIO" + std::to_string(gpio) +
                                 " is reserved by GPIO RF Output.";
            }
            return false;
        }

        for (const ReservedAssignment &reserved : reserved_assignments)
        {
            if (gpio != reserved.gpio)
            {
                continue;
            }

            if (error_message != nullptr)
            {
                *error_message = "GPIO" + std::to_string(gpio) +
                                 " is reserved by " + reserved.label + ".";
            }
            return false;
        }
        return true;
    };

    if (!candidate.native_selector_enabled) {
        for (const auto &token : split_frequency_tokens(candidate.frequencies)) {
            if (token.find('@') != std::string::npos) {
                if (error_message) *error_message = "Remove the frequency's GPIO suffix or choose native Band GPIO.";
                return false;
            }
        }
        return true;
    }

    for (const BandGPIOConfig &band_config : candidate.band_gpio)
    {
        if (band_config.enabled && band_config.gpio >= 0 &&
            !selector_pin_available(band_config.gpio))
        {
            return false;
        }
    }

    if (candidate.mode == ModeType::TONE && !candidate.use_ini &&
        direct_tone_startup_request.has_value())
    {
        const int gpio = direct_tone_startup_request->entry.selector_gpio;
        if (gpio != kSelectorGpioUnset && !selector_pin_available(gpio))
        {
            return false;
        }
    }

    for (std::size_t i = 0; i < candidate.band_gpio.size(); ++i)
    {
        const BandGPIOConfig &first = candidate.band_gpio[i];
        if (!first.enabled || first.gpio < 0)
        {
            continue;
        }

        for (std::size_t j = i + 1; j < candidate.band_gpio.size(); ++j)
        {
            const BandGPIOConfig &second = candidate.band_gpio[j];
            if (!second.enabled || second.gpio != first.gpio ||
                second.active_high == first.active_high)
            {
                continue;
            }

            if (error_message != nullptr)
            {
                *error_message = "Bands sharing GPIO" +
                                 std::to_string(first.gpio) +
                                 " must use the same Active High setting.";
            }
            return false;
        }
    }

    return true;
}

bool selector_owns_i2c_preflight(const ArgParserConfig &candidate)
{
    if (candidate.band_selector_profile.empty()) return false;
    const auto profile = nlohmann::json::parse(candidate.band_selector_profile);
    if (profile.at("route") != "i2c") return false;
    const auto &adapter = profile.at("adapter");
    return candidate.si5351_adapter_identity.empty()
        ? adapter.contains("bus") && adapter.at("bus") == candidate.si5351_i2c_bus
        : adapter.contains("identity") && adapter.at("identity") == candidate.si5351_adapter_identity;
}

bool backend_ready_for_transmission(
    const ArgParserConfig &candidate,
    std::string *error_message)
{
    if (candidate.transmit_backend == TransmitBackendKind::GPIO)
    {
        return platform_supports_gpio_clock_transmission(error_message);
    }

    if (candidate.transmit_backend == TransmitBackendKind::RP1_GPCLK)
    {
        return true;
    }

    if (candidate.transmit_backend == TransmitBackendKind::SI5351)
    {
        // The startup quiesce and staged Si5351 backend share the selector lease.
        // A separate probe process cannot acquire that adapter.
        if (selector_owns_i2c_preflight(candidate)) return true;
        return si5351_device_detected(
            candidate.si5351_i2c_bus,
            candidate.si5351_i2c_address,
            candidate.si5351_reference_hz,
            error_message, candidate.si5351_adapter_identity);
    }

    return true;
}

/**
 * @brief Rounds an input power level to the nearest valid WSPR power level.
 *
 * This function compares the given power level to the list of allowed WSPR power levels
 * and returns the level with the smallest absolute difference. It ensures that the
 * transmitted power level is one of the permitted values.
 *
 * @param power The input power level to round.
 * @return The nearest valid WSPR power level.
 */
int round_to_nearest_wspr_power(int power)
{
    // Start by assuming the first allowed power level is the closest.
    int closest = wspr_power_levels[0];
    int min_diff = std::abs(power - closest);

    // Iterate through the list of allowed power levels.
    for (int level : wspr_power_levels)
    {
        int diff = std::abs(power - level);
        // Update closest if the current level has a smaller difference.
        if (diff < min_diff)
        {
            closest = level;
            min_diff = diff;
        }
    }
    return closest;
}

static void normalize_wspr_locator(std::string &locator)
{
    std::transform(locator.begin(), locator.end(), locator.begin(), ::toupper);
}

/**
 * @brief Joins frequency strings from a specified starting index.
 *
 * This function concatenates elements from the provided vector of strings into a single string,
 * starting from the specified index. Each element is separated by a space. If the starting index is
 * equal to or greater than the number of elements in the vector, an empty string is returned.
 *
 * @param args A vector containing frequency strings.
 * @param start_index The index from which to start joining the frequency strings.
 * @return A string composed of the joined frequency values, or an empty string if no frequencies are available.
 */
std::string join_frequencies(const std::vector<std::string> &args, size_t start_index)
{
    if (start_index >= args.size())
    {
        return ""; // Return empty string if there are no frequencies
    }

    std::ostringstream oss;
    for (size_t i = start_index; i < args.size(); ++i)
    {
        if (i > start_index)
        {
            oss << " "; // Add space between elements
        }
        oss << args[i];
    }
    return oss.str();
}

bool token_looks_numeric_frequency(std::string_view token)
{
    return std::any_of(
        token.begin(),
        token.end(),
        [](unsigned char c)
        {
            return std::isdigit(c) != 0;
        });
}

static std::string trim_copy_string(std::string value)
{
    const auto first = value.find_first_not_of(" \t\n\r");
    if (first == std::string::npos)
    {
        return "";
    }

    const auto last = value.find_last_not_of(" \t\n\r");
    return value.substr(first, last - first + 1);
}

static TransmitBackendKind parse_transmit_backend_option(
    const std::string &value,
    bool require_compiled = true)
{
    std::string lowered = trim_copy_string(value);
    std::transform(
        lowered.begin(),
        lowered.end(),
        lowered.begin(),
        [](unsigned char c)
        {
            return static_cast<char>(std::tolower(c));
        });

    if (lowered == "gpio")
    {
        if (require_compiled &&
            !transmit_backend_is_compiled(TransmitBackendKind::GPIO))
            throw std::invalid_argument(
                transmit_backend_unavailable_message(TransmitBackendKind::GPIO));
        return TransmitBackendKind::GPIO;
    }

    if (lowered == "rp1-gpclk")
    {
        if (require_compiled &&
            !transmit_backend_is_compiled(TransmitBackendKind::RP1_GPCLK))
            throw std::invalid_argument(
                transmit_backend_unavailable_message(TransmitBackendKind::RP1_GPCLK));
        return TransmitBackendKind::RP1_GPCLK;
    }

    if (lowered == "si5351")
    {
        if (require_compiled &&
            !transmit_backend_is_compiled(TransmitBackendKind::SI5351))
            throw std::invalid_argument(
                transmit_backend_unavailable_message(TransmitBackendKind::SI5351));
        return TransmitBackendKind::SI5351;
    }

    if (lowered == "simulated")
    {
        if (require_compiled &&
            !transmit_backend_is_compiled(TransmitBackendKind::SIMULATED))
            throw std::invalid_argument(
                transmit_backend_unavailable_message(TransmitBackendKind::SIMULATED));
        return TransmitBackendKind::SIMULATED;
    }

    throw std::invalid_argument(
        "Invalid backend. Expected 'gpio', 'rp1-gpclk', 'si5351', or 'simulated'.");
}

#if !WSPRRYPI_CONTROLLER_ONLY
static int parse_integer_option(
    const char *raw_value,
    const std::string &option_name,
    int base = 10)
{
    std::size_t consumed = 0;
    const std::string value(raw_value == nullptr ? "" : raw_value);
    const int parsed = std::stoi(value, &consumed, base);
    if (consumed != value.size())
    {
        throw std::invalid_argument(option_name + " must be an integer.");
    }

    return parsed;
}

#endif

static double parse_double_option(
    const char *raw_value,
    const std::string &option_name)
{
    std::size_t consumed = 0;
    const std::string value(raw_value == nullptr ? "" : raw_value);
    const double parsed = std::stod(value, &consumed);
    if (consumed != value.size() || !std::isfinite(parsed))
    {
        throw std::invalid_argument(option_name + " must be a finite number.");
    }

    return parsed;
}

#if !WSPRRYPI_CONTROLLER_ONLY
static double parse_frequency_hz_option(
    const char *raw_value,
    const std::string &option_name)
{
    const std::string raw = trim_copy_string(raw_value == nullptr ? "" : raw_value);
    if (raw.empty())
    {
        throw std::invalid_argument(
            option_name +
            " must be a whole-number Hz value or a value with Hz, kHz, MHz, or GHz.");
    }

    const std::size_t unit_start = raw.find_first_not_of("0123456789.");
    const std::string numeric_part =
        unit_start == std::string::npos ? raw : raw.substr(0, unit_start);
    std::string unit_part =
        unit_start == std::string::npos ? std::string() : trim_copy_string(raw.substr(unit_start));

    if (numeric_part.empty())
    {
        throw std::invalid_argument(option_name + " must start with a numeric frequency value.");
    }

    std::size_t consumed = 0;
    double value = std::stod(numeric_part, &consumed);
    if (consumed != numeric_part.size() || !std::isfinite(value) || value <= 0.0)
    {
        throw std::invalid_argument(
            option_name +
            " must be a positive whole-number Hz value or a value with Hz, kHz, MHz, or GHz.");
    }

    std::transform(
        unit_part.begin(),
        unit_part.end(),
        unit_part.begin(),
        [](unsigned char c)
        {
            return static_cast<char>(std::tolower(c));
        });

    if (unit_part == "ghz")
    {
        value *= 1e9;
    }
    else if (unit_part == "mhz")
    {
        value *= 1e6;
    }
    else if (unit_part == "khz")
    {
        value *= 1e3;
    }
    else if (!unit_part.empty() && unit_part != "hz")
    {
        throw std::invalid_argument(
            option_name + " must use a supported unit suffix: Hz, kHz, MHz, or GHz.");
    }
    else if (unit_part.empty() && numeric_part.find('.') != std::string::npos)
    {
        const std::size_t decimal_point = numeric_part.find('.');
        const std::string fractional_part = numeric_part.substr(decimal_point + 1);
        const bool zero_fraction =
            !fractional_part.empty() &&
            std::all_of(
                fractional_part.begin(),
                fractional_part.end(),
                [](char c)
                {
                    return c == '0';
                });
        if (!zero_fraction)
        {
            throw std::invalid_argument(
                option_name +
                " must use Hz, kHz, MHz, or GHz when the value includes a decimal point.");
        }
    }

    const double rounded = std::round(value);
    if (std::fabs(value - rounded) > 1e-6)
    {
        throw std::invalid_argument(
            option_name + " must resolve to a whole-number frequency in Hz.");
    }

    return rounded;
}

#endif

static bool validate_cli_frequency_hz(
    double frequency_hz,
    bool allow_zero,
    const std::string &raw_token,
    const std::string &context,
    std::string *error_message)
{
    const bool valid_sign = allow_zero ? frequency_hz >= 0.0 : frequency_hz > 0.0;
    if (!std::isfinite(frequency_hz) || !valid_sign)
    {
        if (error_message != nullptr)
        {
            *error_message =
                "Invalid " + context + " frequency '" + raw_token +
                "': expected " + (allow_zero ? "zero or " : "") +
                "a positive whole-number frequency in Hz.";
        }
        return false;
    }

    if (std::trunc(frequency_hz) != frequency_hz)
    {
        if (error_message != nullptr)
        {
            *error_message =
                "Invalid " + context + " frequency '" + raw_token +
                "': the value must resolve to a whole-number frequency in Hz. "
                "Use an Hz, kHz, MHz, or GHz suffix for decimal unit values.";
        }
        return false;
    }

    const double signed_hz_exclusive_upper_bound = std::ldexp(1.0, 63);
    if (frequency_hz >= signed_hz_exclusive_upper_bound)
    {
        if (error_message != nullptr)
        {
            *error_message =
                "Invalid " + context + " frequency '" + raw_token +
                "': the value is outside the supported RF range.";
        }
        return false;
    }

    return true;
}

#if !WSPRRYPI_CONTROLLER_ONLY
static ModeType parse_mode_option(const char *raw_value)
{
    std::string value = trim_copy_string(raw_value == nullptr ? "" : raw_value);
    std::transform(
        value.begin(),
        value.end(),
        value.begin(),
        [](unsigned char c)
        {
            return static_cast<char>(std::toupper(c));
        });

    if (value.empty() || value == "WSPR")
        return ModeType::WSPR;
    if (value == "QRSS")
        return ModeType::QRSS;
    if (value == "FSKCW")
        return ModeType::FSKCW;
    if (value == "DFCW")
        return ModeType::DFCW;

    throw std::invalid_argument(
        "Invalid mode. Expected WSPR, QRSS, FSKCW, or DFCW.");
}

static int parse_si5351_tx_output_option(const char *raw_value)
{
    std::string value = trim_copy_string(raw_value == nullptr ? "" : raw_value);
    std::transform(
        value.begin(),
        value.end(),
        value.begin(),
        [](unsigned char c)
        {
            return static_cast<char>(std::tolower(c));
        });

    if (value == "clk0" || value == "0")
        return 0;
    if (value == "clk1" || value == "1")
        return 1;
    if (value == "clk2" || value == "2")
        return 2;

    throw std::invalid_argument(
        "Invalid Si5351 TX output. Expected CLK0, CLK1, CLK2, 0, 1, or 2.");
}

static std::string parse_si5351_reference_source_option(const char *raw_value)
{
    std::string value = raw_value == nullptr ? "" : raw_value;
    std::transform(value.begin(), value.end(), value.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    if (value == "external_tcxo" || value == "crystal") return value;
    throw std::invalid_argument(
        "--si5351-reference-source must be external_tcxo or crystal.");
}

static WsprPlannerPreference parse_planner_preference_option(const char *raw_value)
{
    std::string value = trim_copy_string(raw_value == nullptr ? "" : raw_value);
    std::transform(
        value.begin(),
        value.end(),
        value.begin(),
        [](unsigned char c)
        {
            return static_cast<char>(std::tolower(c));
        });

    if (value.empty() || value == "auto")
        return WsprPlannerPreference::Auto;
    if (value == "prefer_paired")
        return WsprPlannerPreference::PreferPaired;
    if (value == "require_paired")
        return WsprPlannerPreference::RequirePaired;

    throw std::invalid_argument(
        "Invalid planner preference. Expected auto, prefer_paired, or require_paired.");
}

static std::string parse_cw_fade_shape_option(const char *raw_value)
{
    std::string value = trim_copy_string(raw_value == nullptr ? "" : raw_value);
    std::transform(
        value.begin(),
        value.end(),
        value.begin(),
        [](unsigned char c)
        {
            return static_cast<char>(std::tolower(c));
        });
    std::replace(value.begin(), value.end(), '-', '_');

    if (value.empty() || value == "none" ||
        value == "linear" || value == "raised_cosine")
    {
        return value.empty() ? std::string("none") : value;
    }

    throw std::invalid_argument(
        "Invalid CW fade shape. Expected none, linear, or raised_cosine.");
}

#endif

static bool parse_gpio_number_strict(
    std::string_view raw_value,
    int &gpio_out) noexcept
{
    try
    {
        std::size_t consumed = 0;
        const std::string raw_string(raw_value);
        const int parsed_gpio = std::stoi(raw_string, &consumed);
        if (consumed != raw_string.size())
        {
            return false;
        }

        gpio_out = parsed_gpio;
        return true;
    }
    catch (const std::exception &)
    {
        return false;
    }
}

static std::vector<std::string> split_frequency_tokens(const std::string &raw_list)
{
    std::string normalized = raw_list;
    std::replace(normalized.begin(), normalized.end(), ',', ' ');

    std::istringstream iss(normalized);
    std::vector<std::string> tokens;
    std::string token;
    while (iss >> token)
    {
        tokens.push_back(token);
    }

    return tokens;
}

static bool parse_frequency_entry_token(
    std::string_view raw_token,
    WsprFrequencyEntry &entry,
    std::string &error_message)
{
    // Frequency-entry tokens may carry @GPIO[H|L] suffixes that override the
    // selected band GPIO for one scheduler slot.
    const std::string token = trim_copy_string(std::string(raw_token));
    if (token.empty())
    {
        error_message = "Frequency token is empty.";
        return false;
    }

    const std::size_t at_pos = token.find('@');
    if (at_pos == std::string::npos)
    {
        entry.token = token;
        entry.selector_gpio = kSelectorGpioUnset;
        entry.selector_gpio_active_high = false;
        return true;
    }

    if (!has_ancillary_gpio())
    {
        error_message =
            "Ancillary GPIO is unavailable in this build; @GPIO selectors are not supported.";
        return false;
    }

    if (token.find('@', at_pos + 1U) != std::string::npos)
    {
        error_message =
            "Invalid frequency token '" + token +
            "': only one @GPIO suffix is allowed.";
        return false;
    }

    const std::string base_token = trim_copy_string(token.substr(0, at_pos));
    std::string gpio_token =
        trim_copy_string(token.substr(at_pos + 1U));

    if (base_token.empty())
    {
        error_message =
            "Invalid frequency token '" + token +
            "': frequency or band designator is missing before @GPIO.";
        return false;
    }

    if (gpio_token.empty())
    {
        error_message =
            "Invalid frequency token '" + token +
            "': GPIO value is missing after @.";
        return false;
    }

    bool parsed_active_high = false;
    const char polarity_suffix = gpio_token.empty() ? '\0' : gpio_token.back();
    if (polarity_suffix == 'H' || polarity_suffix == 'h' ||
        polarity_suffix == 'L' || polarity_suffix == 'l')
    {
        parsed_active_high = (polarity_suffix == 'H' || polarity_suffix == 'h');
        gpio_token.pop_back();
        gpio_token = trim_copy_string(gpio_token);
        if (gpio_token.empty())
        {
            error_message =
                "Invalid frequency token '" + token +
                "': GPIO value is missing before polarity suffix.";
            return false;
        }
    }

    int parsed_gpio = kSelectorGpioUnset;
    if (!parse_gpio_number_strict(gpio_token, parsed_gpio))
    {
        error_message =
            "Invalid frequency token '" + token +
            "': GPIO suffix must be an integer BCM GPIO optionally followed by H or L.";
        return false;
    }

    if (!is_valid_selector_gpio(parsed_gpio))
    {
        error_message =
            "Invalid frequency token '" + token +
            "': GPIO suffix must be between 0 and 27.";
        return false;
    }

    entry.token = base_token;
    entry.selector_gpio = parsed_gpio;
    entry.selector_gpio_active_high = parsed_active_high;
    return true;
}

bool set_direct_tone_startup_request(
    const std::string &raw_token,
    std::string *error_message)
{
    // --test-tone creates a transient startup request only. It does not
    // persist tone mode or RF frequency into configuration files.
    WsprFrequencyEntry entry;
    std::string local_error;
    if (!parse_frequency_entry_token(raw_token, entry, local_error))
    {
        if (error_message != nullptr)
        {
            *error_message = local_error;
        }
        return false;
    }

    try
    {
        double actual_rf_frequency_hz = 0.0;
        std::string normalized = entry.token;
        std::transform(normalized.begin(), normalized.end(), normalized.begin(),
            [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
        if (normalized == "lf") normalized = "2200m";
        if (normalized == "mf") normalized = "630m";
        const auto effective = lookup.resolve_wspr_band_frequency(
            normalized, config.wspr.frequency_profile, config.wspr.band_preferences);
        if (effective || entry.token.find(':') != std::string::npos)
        {
            const double dial = effective ? static_cast<double>(effective->dial_frequency_hz)
                : lookup.parse_string_to_frequency(entry.token, false);
            const auto band = lookup.lookup_ham_band(dial);
            if (!band)
                throw std::invalid_argument("WSPR preset has no correlated band");
            const std::string canonical = ham_band_to_string(*band);
            auto preferences = config.wspr.band_preferences;
            // Qualified presets are explicit; bare names and aliases use the
            // same effective profile/preferences as the web band catalog.
            if (entry.token.find(':') != std::string::npos)
                preferences[canonical] = entry.token;
            const auto planned = plan_explicit_test_tone_frequency(
                {TestToneRequestSource::WsprBand, canonical, {}},
                config.wspr.audio_offset_hz, config.wspr.frequency_profile,
                preferences);
            if (!planned)
                throw std::invalid_argument(planned.error);
            actual_rf_frequency_hz = static_cast<double>(planned.plan->actual_rf_frequency_hz);
        }
        else
        {
            // Reject partial parses such as 14.0956.0MHz before constructing
            // startup state. Range and integral-Hz validation follows below.
            static const std::regex numeric(
                R"(^(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)\s*(?:[kKmMgG]?[hH][zZ])?$)");
            if (!std::regex_match(entry.token, numeric))
                throw std::invalid_argument("Expected a numeric RF frequency or WSPR preset");
            actual_rf_frequency_hz = lookup.parse_string_to_frequency(entry.token, false);
        }
        if (!validate_cli_frequency_hz(
                actual_rf_frequency_hz,
                false,
                entry.token,
                "direct RF test tone",
                error_message))
        {
            return false;
        }

        entry.dial_frequency_hz = actual_rf_frequency_hz;
        direct_tone_startup_request = DirectToneStartupRequest{
            entry,
            actual_rf_frequency_hz};
        return true;
    }
    catch (const std::exception &e)
    {
        if (error_message != nullptr)
        {
            *error_message =
                "Invalid direct RF test tone frequency input: " +
                raw_token + " Exception: " + e.what();
        }
        return false;
    }
}

bool has_direct_tone_startup_request() noexcept
{
    return direct_tone_startup_request.has_value();
}

bool try_get_direct_tone_startup_request(
    WsprFrequencyEntry &entry_out,
    double &actual_rf_frequency_hz_out) noexcept
{
    if (!direct_tone_startup_request.has_value())
    {
        return false;
    }

    entry_out = direct_tone_startup_request->entry;
    actual_rf_frequency_hz_out = direct_tone_startup_request->actual_rf_frequency_hz;
    return true;
}

void clear_direct_tone_startup_request() noexcept
{
    direct_tone_startup_request.reset();
}

bool set_qrss_startup_request(
    const std::string &message,
    const std::string &frequency_hz,
    const std::string &dot_seconds,
    std::string *error_message)
{
    try
    {
        const std::string trimmed_message = trim_copy_string(message);
        if (trimmed_message.empty())
        {
            if (error_message != nullptr)
                *error_message = "Invalid QRSS message.";
            return false;
        }

        const double parsed_frequency_hz = parse_double_option(frequency_hz.c_str(), "CW frequency");
        if (parsed_frequency_hz <= 0.0)
        {
            if (error_message != nullptr)
                *error_message = "Invalid QRSS frequency (<=0).";
            return false;
        }

        const double parsed_dot_seconds = std::stod(dot_seconds);
        if (parsed_dot_seconds <= 0.0)
        {
            if (error_message != nullptr)
                *error_message = "Invalid QRSS dot length (<=0).";
            return false;
        }

        qrss_startup_request = QrssStartupRequest{
            trimmed_message,
            parsed_frequency_hz,
            parsed_dot_seconds};
        return true;
    }
    catch (const std::exception &)
    {
        if (error_message != nullptr)
        {
            *error_message =
                "Invalid QRSS startup request. Expected message, frequency, and dot length.";
        }
        return false;
    }
}

bool has_qrss_startup_request() noexcept
{
    return qrss_startup_request.has_value();
}

bool try_get_qrss_startup_request(
    std::string &message_out,
    double &frequency_hz_out,
    double &dot_seconds_out) noexcept
{
    if (!qrss_startup_request.has_value())
        return false;

    message_out = qrss_startup_request->message;
    frequency_hz_out = qrss_startup_request->frequency_hz;
    dot_seconds_out = qrss_startup_request->dot_seconds;
    return true;
}

void clear_qrss_startup_request() noexcept
{
    qrss_startup_request.reset();
}

bool set_fskcw_startup_request(
    const std::string &message,
    const std::string &mark_frequency_hz,
    const std::string &space_frequency_hz,
    const std::string &dot_seconds,
    std::string *error_message)
{
    try
    {
        const std::string trimmed_message = trim_copy_string(message);
        if (trimmed_message.empty())
        {
            if (error_message != nullptr)
                *error_message = "Invalid FSKCW message.";
            return false;
        }

        const double parsed_mark_frequency_hz = parse_double_option(mark_frequency_hz.c_str(), "CW frequency");
        if (parsed_mark_frequency_hz <= 0.0)
        {
            if (error_message != nullptr)
                *error_message = "Invalid FSKCW mark frequency (<=0).";
            return false;
        }

        const double parsed_space_frequency_hz = parse_double_option(space_frequency_hz.c_str(), "CW frequency");
        if (parsed_space_frequency_hz <= 0.0)
        {
            if (error_message != nullptr)
                *error_message = "Invalid FSKCW space frequency (<=0).";
            return false;
        }

        if (parsed_mark_frequency_hz <= parsed_space_frequency_hz)
        {
            if (error_message != nullptr)
                *error_message = "FSKCW mark frequency must be greater than space frequency.";
            return false;
        }

        const double parsed_dot_seconds = std::stod(dot_seconds);
        if (parsed_dot_seconds <= 0.0)
        {
            if (error_message != nullptr)
                *error_message = "Invalid FSKCW dot length (<=0).";
            return false;
        }

        fskcw_startup_request = FskcwStartupRequest{
            trimmed_message,
            parsed_mark_frequency_hz,
            parsed_space_frequency_hz,
            parsed_dot_seconds};
        return true;
    }
    catch (const std::exception &)
    {
        if (error_message != nullptr)
        {
            *error_message =
                "Invalid FSKCW startup request. Expected message, mark frequency, space frequency, and dot length.";
        }
        return false;
    }
}

bool has_fskcw_startup_request() noexcept
{
    return fskcw_startup_request.has_value();
}

bool try_get_fskcw_startup_request(
    std::string &message_out,
    double &mark_frequency_hz_out,
    double &space_frequency_hz_out,
    double &dot_seconds_out) noexcept
{
    if (!fskcw_startup_request.has_value())
        return false;

    message_out = fskcw_startup_request->message;
    mark_frequency_hz_out = fskcw_startup_request->mark_frequency_hz;
    space_frequency_hz_out = fskcw_startup_request->space_frequency_hz;
    dot_seconds_out = fskcw_startup_request->dot_seconds;
    return true;
}

void clear_fskcw_startup_request() noexcept
{
    fskcw_startup_request.reset();
}

bool set_dfcw_startup_request(
    const std::string &message,
    const std::string &dot_frequency_hz,
    const std::string &dash_frequency_hz,
    const std::string &dot_seconds,
    std::string *error_message)
{
    try
    {
        const std::string trimmed_message = trim_copy_string(message);
        if (trimmed_message.empty())
        {
            if (error_message != nullptr)
                *error_message = "Invalid DFCW message.";
            return false;
        }

        const double parsed_dot_frequency_hz = parse_double_option(dot_frequency_hz.c_str(), "CW frequency");
        if (parsed_dot_frequency_hz <= 0.0)
        {
            if (error_message != nullptr)
                *error_message = "Invalid DFCW dot frequency (<=0).";
            return false;
        }

        const double parsed_dash_frequency_hz = parse_double_option(dash_frequency_hz.c_str(), "CW frequency");
        if (parsed_dash_frequency_hz <= 0.0)
        {
            if (error_message != nullptr)
                *error_message = "Invalid DFCW dash frequency (<=0).";
            return false;
        }

        if (parsed_dot_frequency_hz == parsed_dash_frequency_hz)
        {
            if (error_message != nullptr)
                *error_message = "DFCW dot and dash frequencies must differ.";
            return false;
        }

        const double parsed_dot_seconds = std::stod(dot_seconds);
        if (parsed_dot_seconds <= 0.0)
        {
            if (error_message != nullptr)
                *error_message = "Invalid DFCW dot length (<=0).";
            return false;
        }

        dfcw_startup_request = DfcwStartupRequest{
            trimmed_message,
            parsed_dot_frequency_hz,
            parsed_dash_frequency_hz,
            parsed_dot_seconds};
        return true;
    }
    catch (const std::exception &)
    {
        if (error_message != nullptr)
        {
            *error_message =
                "Invalid DFCW startup request. Expected message, dot frequency, dash frequency, and dot length.";
        }
        return false;
    }
}

bool has_dfcw_startup_request() noexcept
{
    return dfcw_startup_request.has_value();
}

bool try_get_dfcw_startup_request(
    std::string &message_out,
    double &dot_frequency_hz_out,
    double &dash_frequency_hz_out,
    double &dot_seconds_out) noexcept
{
    if (!dfcw_startup_request.has_value())
        return false;

    message_out = dfcw_startup_request->message;
    dot_frequency_hz_out = dfcw_startup_request->dot_frequency_hz;
    dash_frequency_hz_out = dfcw_startup_request->dash_frequency_hz;
    dot_seconds_out = dfcw_startup_request->dot_seconds;
    return true;
}

void clear_dfcw_startup_request() noexcept
{
    dfcw_startup_request.reset();
}


/**
 * @brief Validates and loads configuration data from the INI class.
 *
 * This function extracts configuration values from the INI class, ensuring that
 * required parameters such as callsign, grid square, transmit power, and
 * WSPR dial-frequency list are properly set. If any critical parameter is missing
 * or invalid,
 * the function logs the error and exits the program.
 *
 * @return true if the configuration is valid, false otherwise.
 */

bool validate_config_candidate(
    ArgParserConfig &candidate,
    std::string *error_message,
    bool require_live_backend)
{
    if (error_message != nullptr)
    {
        error_message->clear();
    }
    // Standard Feld is an internal-only source seam in this slice. Validate it
    // before legacy CW timing and backend readiness checks so no Morse field or
    // hardware probe becomes part of its contract.
    if (candidate.mode == ModeType::STANDARD_FELD)
        return validate_standard_feld_candidate(candidate, error_message);

    if (!transmit_backend_is_compiled(candidate.transmit_backend))
    {
        if (error_message != nullptr)
        {
            *error_message =
                transmit_backend_unavailable_message(candidate.transmit_backend);
        }
        return false;
    }

    if (!has_ancillary_gpio())
    {
        const bool band_gpio_requested = std::any_of(
            candidate.band_gpio.begin(),
            candidate.band_gpio.end(),
            [](const BandGPIOConfig &entry)
            {
                return entry.enabled;
            });
        const bool selector_owns_amp = !candidate.band_selector_profile.empty() &&
            nlohmann::json::parse(candidate.band_selector_profile).at("route") == "i2c";
        if (candidate.use_led || (candidate.use_amp && !selector_owns_amp) || candidate.use_shutdown ||
            (candidate.native_selector_enabled && band_gpio_requested))
        {
            if (error_message != nullptr)
            {
                *error_message =
                    "Ancillary GPIO is unavailable in this build; disable TX LED, amplifier, shutdown-button, and band GPIO controls.";
            }
            return false;
        }
    }

    resolve_backend_specific_config(candidate);

    const bool backend_validation_required =
        candidate.mode == ModeType::TONE ||
        (!candidate.use_ini && candidate.mode != ModeType::WSPR) ||
        (!candidate.use_ini && candidate.mode == ModeType::WSPR &&
         !candidate.loop_tx) ||
        candidate.transmit;

    if (!std::isfinite(candidate.modulation_dot_seconds) ||
        candidate.modulation_dot_seconds <= 0.0)
    {
        if (error_message != nullptr)
        {
            *error_message = "Modulation dot_seconds must be finite and greater than 0.";
        }

        return false;
    }

    if ((candidate.mode == ModeType::FSKCW ||
         candidate.mode == ModeType::DFCW) &&
        candidate.modulation_fsk_offset_hz <= 0.0)
    {
        if (error_message != nullptr)
        {
            *error_message =
                "CW shift_hz must be greater than 0 for FSKCW and DFCW.";
        }

        return false;
    }

    if (candidate.schedule_start_minute < 0 ||
        candidate.schedule_start_minute > 59)
    {
        if (error_message != nullptr)
        {
            *error_message = "Schedule start_minute must be between 0 and 59.";
        }

        return false;
    }

    if (candidate.schedule_start_second < 0 ||
        candidate.schedule_start_second > 59)
    {
        if (error_message != nullptr)
        {
            *error_message = "Schedule start_second must be between 0 and 59.";
        }

        return false;
    }

    if (candidate.schedule_repeat_minutes <= 0)
    {
        if (error_message != nullptr)
        {
            *error_message = "Schedule repeat_minutes must be greater than 0.";
        }

        return false;
    }

    if (!std::isfinite(candidate.cw_intra_element_gap) ||
        !std::isfinite(candidate.cw_inter_character_gap) ||
        !std::isfinite(candidate.cw_inter_word_gap) ||
        candidate.cw_intra_element_gap <= 0.0 ||
        candidate.cw_inter_character_gap <= 0.0 ||
        candidate.cw_inter_word_gap <= 0.0)
    {
        if (error_message != nullptr)
        {
            *error_message = "CW gap settings must be finite and greater than 0.";
        }

        return false;
    }

    if (!std::isfinite(candidate.dfcw_intra_element_gap) ||
        !std::isfinite(candidate.dfcw_inter_character_gap) ||
        !std::isfinite(candidate.dfcw_inter_word_gap) ||
        candidate.dfcw_intra_element_gap <= 0.0 ||
        candidate.dfcw_inter_character_gap <= 0.0 ||
        candidate.dfcw_inter_word_gap <= 0.0)
    {
        if (error_message != nullptr)
        {
            *error_message = "DFCW gap settings must be finite and greater than 0.";
        }

        return false;
    }

    if (candidate.cw_fade_shape != "none" &&
        candidate.cw_fade_shape != "linear" &&
        candidate.cw_fade_shape != "raised_cosine")
    {
        if (error_message != nullptr)
        {
            *error_message =
                "Invalid CW fade shape. Expected none, linear, or raised_cosine.";
        }

        return false;
    }

    if (candidate.cw_fade_in_ms < 0 || candidate.cw_fade_out_ms < 0)
    {
        if (error_message != nullptr)
        {
            *error_message = "CW fade durations must be 0 or greater.";
        }

        return false;
    }

    if (candidate.cw_fade_slice_ms <= 0)
    {
        if (error_message != nullptr)
        {
            *error_message = "CW fade slice duration must be greater than 0.";
        }

        return false;
    }

    if (candidate.use_amp && (candidate.amp_pin < 0 || candidate.amp_pin > 27))
    {
        if (error_message != nullptr)
        {
            *error_message = "Invalid Amp Pin. Expected GPIO 0 through 27 when Use Amp is enabled.";
        }

        return false;
    }

    if (candidate.amp_pin < -1 || candidate.amp_pin > 27)
    {
        if (error_message != nullptr)
        {
            *error_message = "Invalid Amp Pin. Expected -1 or GPIO 0 through 27.";
        }

        return false;
    }

    if (!validate_pi_io_gpio_assignments(candidate, error_message))
    {
        return false;
    }

    const bool frequencies_ok = set_frequencies(candidate);
    if ((candidate.transmit || (candidate.gpio_use_direct_pps_calibration &&
             candidate.transmit_backend == TransmitBackendKind::RP1_GPCLK)) &&
        !frequencies_ok &&
        !trim_copy_string(candidate.frequencies).empty())
    {
        if (error_message != nullptr && error_message->empty())
        {
            *error_message = "Invalid WSPR dial-frequency list.";
        }

        return false;
    }

    if (transmit_backend_uses_gpio_output(candidate.transmit_backend))
    {
        if (candidate.transmit_backend == TransmitBackendKind::GPIO &&
            get_raspberry_pi_generation() == 5 && !operator_exposes_rp1_gpio()) {
            if (error_message) *error_message = "Onboard output on Raspberry Pi 5 requires an RP1-capable build.";
            return false;
        }
        const bool route_neutral_pi5_gpio_configuration =
            candidate.transmit_backend == TransmitBackendKind::GPIO &&
            get_raspberry_pi_generation() == 5 &&
            operator_exposes_rp1_gpio() &&
            (!require_live_backend || !backend_validation_required);
        if (candidate.transmit_backend == TransmitBackendKind::GPIO &&
            !route_neutral_pi5_gpio_configuration &&
            !platform_supports_gpio_clock_transmission(error_message))
        {
            return false;
        }

        if (!is_valid_runtime_transmit_gpio(candidate.gpio_tx_pin))
        {
            if (error_message != nullptr)
            {
                *error_message = transmit_gpio_validation_message();
            }

            return false;
        }

        if (candidate.transmit_backend == TransmitBackendKind::RP1_GPCLK &&
            !is_supported_rp1_gpio_drive_ma(candidate.rp1_gpio_drive_ma))
        {
            if (error_message != nullptr)
            {
                *error_message =
                    "Invalid RP1 GPIO drive. Expected 2, 4, 8, or 12 mA.";
            }
            return false;
        }

        if (candidate.transmit_backend == TransmitBackendKind::GPIO &&
            (candidate.gpio_power_level < 0 || candidate.gpio_power_level > 7))
        {
            if (error_message != nullptr)
            {
                *error_message =
                    "Invalid GPIO power level. Expected 0 through 7.";
            }

            return false;
        }
    }
    else if (candidate.transmit_backend == TransmitBackendKind::SI5351)
    {
        if (!usb_adapter_identity::valid(candidate.si5351_adapter_identity)) {
            if (error_message) *error_message = "Invalid stable Si5351 adapter identity.";
            return false;
        }
        if (candidate.si5351_i2c_bus < 0)
        {
            if (error_message != nullptr)
            {
                *error_message =
                    "Invalid Si5351 I2C bus. Expected a non-negative bus number.";
            }

            return false;
        }

        if (candidate.si5351_i2c_address < 0x60 ||
            candidate.si5351_i2c_address > 0x6F)
        {
            if (error_message != nullptr)
            {
                *error_message =
                    "Invalid Si5351 I2C address. Expected 0x60 through 0x6F.";
            }

            return false;
        }

        if (candidate.si5351_reference_hz <= 0)
        {
            if (error_message != nullptr)
            {
                *error_message =
                    "Invalid Si5351 reference frequency. Expected a positive frequency in Hz.";
            }

            return false;
        }

        if (candidate.si5351_reference_source != "external_tcxo" &&
            candidate.si5351_reference_source != "crystal")
        {
            if (error_message != nullptr)
                *error_message = "Invalid Si5351 reference source. Expected external_tcxo or crystal.";
            return false;
        }
        if (candidate.si5351_crystal_load_capacitance_pf != 6 &&
            candidate.si5351_crystal_load_capacitance_pf != 8 &&
            candidate.si5351_crystal_load_capacitance_pf != 10)
        {
            if (error_message != nullptr)
                *error_message = "Invalid Si5351 crystal load capacitance. Expected 6, 8, or 10 pF.";
            return false;
        }

        if (candidate.si5351_tx_output < 0 ||
            candidate.si5351_tx_output > 2)
        {
            if (error_message != nullptr)
            {
                *error_message =
                    "Invalid Si5351 TX output. Expected CLK0, CLK1, CLK2, 0, 1, or 2.";
            }

            return false;
        }

        if (candidate.si5351_power_level < 1 || candidate.si5351_power_level > 4)
        {
            if (error_message != nullptr)
            {
                *error_message =
                    "Invalid Si5351 power level. Expected 1 through 4.";
            }

            return false;
        }

        if (require_live_backend && backend_validation_required &&
            !backend_ready_for_transmission(candidate, error_message))
        {
            return false;
        }
    }

    if (candidate.mode == ModeType::TONE)
    {
        // Tone mode is valid only when a transient startup request exists.
        if (!has_direct_tone_startup_request())
        {
            if (error_message != nullptr)
            {
                *error_message = "Missing direct RF test tone frequency.";
            }
            return false;
        }

        return true;
    }

    if (candidate.mode == ModeType::QRSS)
    {
        const bool transmit_validation_required =
            candidate.transmit || has_qrss_startup_request();
        if (transmit_validation_required &&
            !has_qrss_startup_request() &&
            !persisted_qrss_config_available(candidate))
        {
            if (error_message != nullptr)
            {
                *error_message = "Missing QRSS configuration.";
            }
            return false;
        }

        return transmit_validation_required
                   ? validate_non_wspr_repeat_interval_policy(candidate, error_message)
                   : true;
    }

    if (candidate.mode == ModeType::FSKCW)
    {
        const bool transmit_validation_required =
            candidate.transmit || has_fskcw_startup_request();
        if (transmit_validation_required &&
            !has_fskcw_startup_request() &&
            !persisted_fskcw_config_available(candidate))
        {
            if (error_message != nullptr)
            {
                *error_message = "Missing FSKCW configuration.";
            }
            return false;
        }

        return transmit_validation_required
                   ? validate_non_wspr_repeat_interval_policy(candidate, error_message)
                   : true;
    }

    if (candidate.mode == ModeType::DFCW)
    {
        const bool transmit_validation_required =
            candidate.transmit || has_dfcw_startup_request();
        if (transmit_validation_required &&
            !has_dfcw_startup_request() &&
            !persisted_dfcw_config_available(candidate))
        {
            if (error_message != nullptr)
            {
                *error_message = "Missing DFCW configuration.";
            }
            return false;
        }

        return transmit_validation_required
                   ? validate_non_wspr_repeat_interval_policy(candidate, error_message)
                   : true;
    }

    if (candidate.mode != ModeType::WSPR)
    {
        if (error_message != nullptr)
        {
            *error_message = "Mode must be either WSPR, TONE, QRSS, FSKCW, or DFCW.";
        }
        return false;
    }

    if (!candidate.transmit)
    {
        if (!frequencies_ok)
        {
            candidate.wspr_dial_freq_set.clear();
        }

        return true;
    }

    std::string callsign = trim_copy_string(candidate.callsign);
    std::string locator = trim_copy_string(candidate.grid_square);

    const bool missing_call_sign = callsign.empty();
    const bool missing_grid_square = locator.empty();
    const bool invalid_tx_power = candidate.power_dbm <= 0;
    const bool no_frequencies = candidate.wspr_dial_freq_set.empty();

    if (missing_call_sign || missing_grid_square ||
        invalid_tx_power || no_frequencies)
    {
        std::ostringstream oss;
        oss << "Missing required parameters.";
        if (missing_call_sign)
        {
            oss << " Missing callsign.";
        }
        if (missing_grid_square)
        {
            oss << " Missing grid square.";
        }
        if (invalid_tx_power)
        {
            oss << " TX power must be greater than 0 dBm.";
        }
        if (no_frequencies)
        {
            oss << " At least one WSPR dial frequency must be specified.";
        }

        if (error_message != nullptr)
        {
            *error_message = oss.str();
        }
        return false;
    }

    normalize_wspr_callsign(callsign);
    normalize_wspr_locator(locator);

    candidate.callsign = callsign;
    candidate.grid_square = locator;
    candidate.power_dbm = round_to_nearest_wspr_power(candidate.power_dbm);
    sync_wspr_mode_config(candidate);

    return true;
}

static bool validation_error_is_missing_required(
    const std::string &validation_error)
{
    return validation_error.rfind("Missing", 0) == 0;
}

static bool validation_error_is_capability_failure(
    const std::string &validation_error)
{
    return validation_error.rfind("Ancillary GPIO is unavailable", 0) == 0 ||
        (validation_error.rfind("Backend '", 0) == 0 &&
         validation_error.find("unavailable in this build") != std::string::npos);
}



bool validate_config_data_for_test(
    std::string *validation_error) noexcept
{
    // Regression tests need the same startup validation path without the
    // process-exit behavior used by the normal CLI failure flow.
    resolve_backend_specific_config(config);
    sync_wspr_mode_config(config);
    ini_reload_pending.store(false, std::memory_order_relaxed);

    std::string local_validation_error;
    if (!validate_config_candidate(config, &local_validation_error))
    {
        if (validation_error != nullptr)
        {
            *validation_error = local_validation_error;
        }
        return false;
    }

    // Managed settings can retain a draft identity while local transmission is off.
    // Apply the on-air planner gate when enabling output and for direct CLI jobs.
    if (config.mode == ModeType::WSPR && (!config.use_ini || config.transmit))
    {
        const std::string trimmed_callsign = trim_copy_string(config.callsign);
        const std::string trimmed_locator = trim_copy_string(config.grid_square);
        if (!trimmed_callsign.empty() && !trimmed_locator.empty())
        {
            const auto plan = wspr::plan_transmission(
                config.callsign,
                config.grid_square,
                config.power_dbm,
                wspr_planner_preference_to_plan_preference(
                    config.wspr_planner_preference));
            if (!plan.ok)
            {
                if (validation_error != nullptr)
                {
                    *validation_error = plan.message;
                }
                return false;
            }
        }
    }

    return true;
}

bool validate_config_data()
{
    std::string validation_error;
    if (!validate_config_data_for_test(&validation_error))
    {
        llog.logE(
            FATAL,
            validation_error_is_missing_required(validation_error)
                ? "Missing required parameters."
                : "Invalid configuration.");

        if (validation_error_is_capability_failure(validation_error))
        {
            llog.logE(ERROR, " - ", validation_error);
            if (config.use_ini)
            {
                llog.logE(ERROR, "Please check the INI file for unavailable features.");
                return false;
            }

            llog.logE(ERROR, "Try: wsprrypi --help");
            std::cerr << std::endl;
            std::exit(EXIT_FAILURE);
        }

        if (config.callsign.empty())
        {
            llog.logE(ERROR, " - Missing callsign.");
        }
        if (config.grid_square.empty())
        {
            llog.logE(ERROR, " - Missing grid square.");
        }
        if (config.power_dbm <= 0)
        {
            llog.logE(ERROR, " - TX power must be greater than 0 dBm.");
        }
        if (config.wspr_dial_freq_set.empty())
        {
            llog.logE(ERROR, " - At least one WSPR dial frequency must be specified.");
        }
        const bool backend_validation_required =
            config.mode == ModeType::TONE ||
            (!config.use_ini && config.mode != ModeType::WSPR) ||
            (!config.use_ini && config.mode == ModeType::WSPR &&
             !config.loop_tx) ||
            config.transmit;
        if (config.transmit_backend == TransmitBackendKind::GPIO &&
            !platform_supports_gpio_clock_transmission())
        {
            std::string platform_error;
            (void)platform_supports_gpio_clock_transmission(&platform_error);
            llog.logE(ERROR, " - ", platform_error);
        }
        if (transmit_backend_uses_gpio_output(config.transmit_backend) &&
            !is_valid_runtime_transmit_gpio(config.tx_pin))
        {
            llog.logE(ERROR, " - ", transmit_gpio_validation_message());
        }
        if (config.transmit_backend == TransmitBackendKind::GPIO &&
            (config.gpio_power_level < 0 || config.gpio_power_level > 7))
        {
            llog.logE(ERROR, " - Invalid GPIO power level. Expected 0 through 7.");
        }
        if (config.amp_pin < -1 || config.amp_pin > 27)
        {
            llog.logE(ERROR, " - Invalid Amp Pin. Expected -1 or GPIO 0 through 27.");
        }
        if (config.use_amp && (config.amp_pin < 0 || config.amp_pin > 27))
        {
            llog.logE(ERROR, " - Invalid Amp Pin. Expected GPIO 0 through 27 when Use Amp is enabled.");
        }
        if (config.transmit_backend == TransmitBackendKind::SI5351)
        {
            if (config.si5351_i2c_bus < 0)
            {
                llog.logE(ERROR,
                          " - Invalid Si5351 I2C bus. Expected a non-negative bus number.");
            }
            if (config.si5351_i2c_address < 0x60 ||
                config.si5351_i2c_address > 0x6F)
            {
                llog.logE(ERROR,
                          " - Invalid Si5351 I2C address. Expected 0x60 through 0x6F.");
            }
            if (config.si5351_reference_hz <= 0)
            {
                llog.logE(ERROR,
                          " - Invalid Si5351 reference frequency. Expected a positive frequency in Hz.");
            }
            if (config.si5351_reference_source != "external_tcxo" &&
                config.si5351_reference_source != "crystal")
            {
                llog.logE(ERROR,
                          " - Invalid Si5351 reference source. Expected external_tcxo or crystal.");
            }
            if (config.si5351_crystal_load_capacitance_pf != 6 &&
                config.si5351_crystal_load_capacitance_pf != 8 &&
                config.si5351_crystal_load_capacitance_pf != 10)
            {
                llog.logE(ERROR,
                          " - Invalid Si5351 crystal load capacitance. Expected 6, 8, or 10 pF.");
            }
            if (config.si5351_tx_output < 0 ||
                config.si5351_tx_output > 2)
            {
                llog.logE(ERROR,
                          " - Invalid Si5351 TX output. Expected CLK0, CLK1, CLK2, 0, 1, or 2.");
            }
            if (config.power_level < 1 || config.power_level > 4)
            {
                llog.logE(ERROR,
                          " - Invalid Si5351 power level. Expected 1 through 4.");
            }
            if (backend_validation_required)
            {
                std::string si5351_error;
                if (!backend_ready_for_transmission(config, &si5351_error))
                {
                    llog.logE(ERROR, " - ", si5351_error);
                }
            }
        }

        if (config.use_ini)
        {
            llog.logE(ERROR, "Please check the INI file for missing or invalid values.");
            return false;
        }

        llog.logE(ERROR, "Please check your configuration for missing or invalid values.");
        llog.logE(ERROR, "Try: wsprrypi --help");
        std::cerr << std::endl;
        std::exit(EXIT_FAILURE);
    }

    if (config.mode != ModeType::TONE &&
        config.mode != ModeType::WSPR &&
        config.mode != ModeType::QRSS &&
        config.mode != ModeType::FSKCW &&
        config.mode != ModeType::DFCW)
    {
        llog.logE(FATAL, "Mode must be either WSPR, TONE, QRSS, FSKCW, or DFCW.");
        std::exit(EXIT_FAILURE);
    }

    if (config.mode == ModeType::TONE)
    {
        WsprFrequencyEntry entry;
        double actual_rf_frequency_hz = 0.0;
        if (!try_get_direct_tone_startup_request(entry, actual_rf_frequency_hz))
        {
            llog.logE(ERROR, " - Missing direct RF test tone frequency.");
            if (config.use_ini)
            {
                return false;
            }
            std::exit(EXIT_FAILURE);
        }
    }
    else if (config.mode == ModeType::QRSS)
    {
        std::string message;
        double frequency_hz = 0.0;
        double dot_seconds = 0.0;
        if (!try_get_qrss_startup_request(message, frequency_hz, dot_seconds))
        {
            if (!persisted_qrss_config_available(config))
            {
                llog.logE(ERROR, " - Missing QRSS configuration.");
                if (config.use_ini)
                {
                    return false;
                }
                std::exit(EXIT_FAILURE);
            }
        }
    }
    else if (config.mode == ModeType::FSKCW)
    {
        std::string message;
        double mark_frequency_hz = 0.0;
        double space_frequency_hz = 0.0;
        double dot_seconds = 0.0;
        if (!try_get_fskcw_startup_request(
                message,
                mark_frequency_hz,
                space_frequency_hz,
                dot_seconds))
        {
            if (!persisted_fskcw_config_available(config))
            {
                llog.logE(ERROR, " - Missing FSKCW configuration.");
                if (config.use_ini)
                {
                    return false;
                }
                std::exit(EXIT_FAILURE);
            }
        }
    }
    else if (config.mode == ModeType::DFCW)
    {
        std::string message;
        double dot_frequency_hz = 0.0;
        double dash_frequency_hz = 0.0;
        double dot_seconds = 0.0;
        if (!try_get_dfcw_startup_request(
                message,
                dot_frequency_hz,
                dash_frequency_hz,
                dot_seconds))
        {
            if (!persisted_dfcw_config_available(config))
            {
                llog.logE(ERROR, " - Missing DFCW configuration.");
                if (config.use_ini)
                {
                    return false;
                }
                std::exit(EXIT_FAILURE);
            }
        }
    }

    apply_runtime_config_side_effects();
    return true;
}

/**
 * @brief Parse and validate the configured WSPR dial-frequency list.
 *
 * @param target The configuration object to parse into.
 * @return `true` if at least one valid frequency was parsed or retained.
 */
bool set_frequencies(ArgParserConfig &target)
{
    std::string raw_list;
    try
    {
        raw_list = target.frequencies;
    }
    catch (const std::exception &e)
    {
        llog.logE(WARN, "Failed to read WSPR dial-frequency list: ", e.what());
        raw_list.clear();
    }

    std::vector<double> parsed_frequencies;
    std::vector<WsprFrequencyEntry> parsed_entries;

    for (const std::string &token : split_frequency_tokens(raw_list))
    {
        WsprFrequencyEntry entry;
        std::string entry_error;
        if (!parse_frequency_entry_token(token, entry, entry_error))
        {
            llog.logE(ERROR, entry_error);
            target.wspr_dial_freq_set.clear();
            target.wspr_frequency_entries.clear();
            return false;
        }

        try
        {
            const auto band_resolution = lookup.resolve_wspr_band_frequency(
                entry.token,
                target.wspr.frequency_profile,
                target.wspr.band_preferences);
            const double freq = band_resolution
                ? static_cast<double>(band_resolution->dial_frequency_hz)
                : lookup.parse_string_to_frequency(
                      entry.token,
                      false,
                      target.wspr.frequency_profile,
                      preset_only_band_preferences(target.wspr.band_preferences));
            std::string frequency_error;
            if (!validate_cli_frequency_hz(
                    freq,
                    true,
                    entry.token,
                    "WSPR dial",
                    &frequency_error))
            {
                llog.logE(WARN, frequency_error);
                continue;
            }
            entry.dial_frequency_hz = freq;
            if (target.gpio_use_direct_pps_calibration &&
                target.transmit_backend == TransmitBackendKind::RP1_GPCLK &&
                entry.selector_gpio == 17) {
                llog.logS(ERROR, "GPIO17 is reserved for the existing direct PPS input.");
                target.wspr_dial_freq_set.clear();
                target.wspr_frequency_entries.clear();
                return false;
            }
            entry.allow_band_gpio_fallback =
                entry.selector_gpio == kSelectorGpioUnset;
            if (token_looks_numeric_frequency(entry.token))
            {
                const auto legacy_alias =
                    lookup.legacy_actual_wspr_alias_for_frequency(freq);
                if (legacy_alias.has_value())
                {
                    llog.logS(
                        WARN,
                        "Numeric WSPR frequency token '",
                        entry.token,
                        "' exactly matches the legacy actual RF value for alias '",
                        *legacy_alias,
                        "'. WsprryPi now interprets WSPR numeric frequencies as dial frequencies. ",
                        "If this value came from an older config, update it to the dial frequency explicitly.");
                }
            }
            parsed_frequencies.push_back(freq);
            parsed_entries.push_back(entry);
        }
        catch (const std::invalid_argument &)
        {
            llog.logE(WARN, "Ignoring invalid WSPR frequency token: ", token);
        }
    }

    if (!parsed_frequencies.empty())
    {
        target.wspr_dial_freq_set = parsed_frequencies;
        target.wspr_frequency_entries = parsed_entries;
        return true;
    }

    if (target.mode != ModeType::WSPR || !target.transmit)
    {
        target.wspr_frequency_entries.clear();
        return true;
    }

    llog.logE(ERROR, "Empty or invalid WSPR dial-frequency list.");
    target.wspr_dial_freq_set.clear();
    target.wspr_frequency_entries.clear();
    return false;
}

bool set_frequencies()
{
    return set_frequencies(config);
}

/**
 * @brief Handles early-exit command-line options.
 *
 * Scans the raw argument list for options that should be handled immediately,
 * before normal configuration and argument parsing occur.
 *
 * Supported early options:
 * - `-h`, `--help`
 * - `-v`, `--version`
 * - `--list-backends`
 *
 * @param argc Argument count.
 * @param argv Argument vector.
 * @return true if an early option was handled and the program exited.
 * @return false if normal parsing should continue.
 */
bool handle_early_cli_options(int argc, char *argv[])
{
    bool early_use_journald = config.use_journald;
    bool early_enable_timestamps = config.date_time_log;
    bool early_debug_logging = config.debug_logging;
    TransmitBackendKind early_backend = config.transmit_backend;
    bool explicit_backend = false;
    std::string backend_parse_error;

    for (int i = 1; i < argc; ++i)
    {
        const std::string arg = argv[i];

        if (arg == "--journald")
        {
            early_use_journald = true;
            early_enable_timestamps = false;
        }
        else if (arg == "--date-time-log")
        {
            early_enable_timestamps = true;
        }
        else if (arg == "--debug-logging")
        {
            early_debug_logging = true;
        }
        else if (arg == "--no-debug-logging")
        {
            early_debug_logging = false;
        }
        else if (arg == "--backend" && i + 1 < argc)
        {
            explicit_backend = true;
            try
            {
                early_backend = parse_transmit_backend_option(argv[i + 1], false);
                backend_parse_error.clear();
            }
            catch (const std::exception &error)
            {
                backend_parse_error = error.what();
            }
        }
        else if (arg.rfind("--backend=", 0) == 0)
        {
            explicit_backend = true;
            try
            {
                early_backend =
                    parse_transmit_backend_option(arg.substr(10), false);
                backend_parse_error.clear();
            }
            catch (const std::exception &error)
            {
                backend_parse_error = error.what();
            }
        }
        else if (arg.size() > 1U && arg[0] == '-' && arg[1] != '-')
        {
            for (std::size_t j = 1; j < arg.size(); ++j)
            {
                if (arg[j] == 'J')
                {
                    early_use_journald = true;
                    early_enable_timestamps = false;
                }
                else if (arg[j] == 'D')
                {
                    early_enable_timestamps = true;
                }
            }
        }
    }

    initialize_logger(
        early_use_journald,
        early_enable_timestamps,
        early_debug_logging);

    for (int i = 1; i < argc; ++i)
    {
        const std::string arg = argv[i];
        if (arg == "-h" || arg == "--help")
        {
            config.transmit_backend = early_backend;
            print_usage("", EXIT_SUCCESS);
            return true;
        }

        if (arg == "-v" || arg == "--version")
        {
            std::cout << get_version_string() << std::endl
                      << "Compiled backends: " << get_compiled_backends() << std::endl
                      << "Ancillary GPIO: " << (has_ancillary_gpio() ? "enabled" : "disabled") << std::endl;
            std::exit(EXIT_SUCCESS);
        }

        if (arg == "--list-i2c-adapters")
        {
#if defined(__APPLE__) && defined(WSPRRYPI_SI5351_TRANSPORT)
            const auto inventory = mcp2221a::discover();
            auto adapters = nlohmann::json::array();
            for (const auto& adapter : inventory.endpoints) {
                mcp2221a::Endpoint resolved; std::string error;
                mcp2221a::resolve(inventory, adapter.identity, resolved, error);
                adapters.push_back({{"Identity", adapter.identity}, {"Selection Error", error}});
            }
            std::cout << nlohmann::json{{"Transport", "mcp2221a-hid"},
                {"I2C Adapters", adapters}, {"Discovery Error", inventory.error}}.dump(2) << std::endl;
            std::exit(inventory.error.empty() ? EXIT_SUCCESS : EXIT_FAILURE);
#elif !defined(_WIN32)
            const auto inventory = linux_i2c_identity::discover();
            auto adapters = nlohmann::json::array();
            for (const auto& adapter : inventory.adapters)
                adapters.push_back({{"Number", adapter.bus}, {"Name", adapter.name},
                    {"Identity", adapter.identity}, {"Node", adapter.node.string()},
                    {"Selection Error", linux_i2c_identity::resolve(inventory, adapter.identity, adapter.bus).error}});
            std::cout << nlohmann::json{{"Transport", "linux-i2c"},
                {"I2C Adapters", adapters}, {"Discovery Error", inventory.error}}.dump(2) << std::endl;
            std::exit(inventory.error.empty() ? EXIT_SUCCESS : EXIT_FAILURE);
#else
            throw std::runtime_error("Local I2C adapters are unavailable on this host");
#endif
        }

        if (arg == "--si5351-transport") {
#ifdef WSPRRYPI_SI5351_TRANSPORT
            std::cout << WSPRRYPI_SI5351_TRANSPORT << std::endl;
#else
            std::cout << "not compiled" << std::endl;
#endif
            std::exit(EXIT_SUCCESS);
        }

        if (arg == "--list-backends")
        {
            std::cout << get_compiled_backends() << std::endl;
            std::exit(EXIT_SUCCESS);
        }
    }

    if (!backend_parse_error.empty())
        print_usage(backend_parse_error, EXIT_FAILURE);

    if (explicit_backend && !transmit_backend_is_compiled(early_backend))
        print_usage(
            transmit_backend_unavailable_message(early_backend),
            EXIT_FAILURE);

    return false;
}

bool parse_command_line(int argc, char *argv[], bool *history_observation)
{
#if WSPRRYPI_CONTROLLER_ONLY
    (void)argc;(void)argv;(void)history_observation;
    throw std::logic_error("Local transmitter command parsing is unavailable in the controller build");
#else
    startup_config_handoff_ready.store(false, std::memory_order_release);
    clear_deferred_startup_diagnostics();
    clear_direct_tone_startup_request();
    clear_qrss_startup_request();
    clear_fskcw_startup_request();
    clear_dfcw_startup_request();

    std::vector<std::string> test_tone_tokens;
    bool explicit_cw_start_second = false;
    bool explicit_socket_loopback_family = false;
    for (int i = 1; i < argc; ++i)
    {
        const std::string arg = argv[i];
        if (arg == "--cw-start-second" ||
            arg.rfind("--cw-start-second=", 0) == 0)
        {
            explicit_cw_start_second = true;
            break;
        }
    }

    // Check if any arguments (besides the program name) were provided.
    if (argc == 1 && !wsprrypi::application_database_selected()) // No arguments or saved state provided.
    {
        print_usage("No arguments provided.", EXIT_FAILURE);
    }

    // Explicit simulation is a process lifetime boundary, including managed
    // reloads and web transactions. It is never written to the INI.
    for (int i = 1; i < argc; ++i) {
        const std::string option = argv[i];
        std::optional<std::string> backend;
        if (option == "--backend" && i + 1 < argc) backend = argv[++i];
        else if (option.rfind("--backend=", 0) == 0) backend = option.substr(10);
        if (backend) {
            try {
                config.simulated_backend_override =
                    parse_transmit_backend_option(*backend, false) == TransmitBackendKind::SIMULATED;
            } catch (const std::invalid_argument&) {
                // The normal option pass reports invalid values. This early
                // scan only establishes the boundary before INI validation.
                config.simulated_backend_override = false;
            }
        }
    }
    // Create original JSON
    init_config_json();
    json_to_config();
    std::vector<char *> args(argv, argv + argc); // Copy arguments for modification

    if(wsprrypi::application_database_selected()){
        if(wsprrypi::application_database()->role()!=wsprrypi::StateRole::Pi)
            throw std::invalid_argument("Native startup requires native application state");
        const auto name=wsprrypi::application_configuration_namespace();
        const auto simulated=config.simulated_backend_override;
        config.use_ini=true;config.ini_filename=name;
        std::string error;std::vector<std::string> warnings;bool loaded=false;
        try{loaded=load_json(name,&error,&warnings);}catch(const std::exception &failure){error=failure.what();}
        for(const auto &warning:warnings)defer_startup_diagnostic(WARN,warning);
#ifndef _WIN32
        // The database path normally reloads later. During maintenance the
        // validated candidate must pass through the idle policy before any
        // scheduler or route owner can observe the saved enable.
        if (loaded && (std::getenv("WSPRRYPI_UPGRADE_IDLE") ||
                       std::getenv("WSPRRYPI_RP1_REBOOT_IDLE") ||
                       std::getenv("WSPRRYPI_ROUTE_RESTORE_IDLE")))
            startup_config_handoff_ready.store(true, std::memory_order_release);
#endif
        if(!loaded){
            defer_startup_diagnostic(ERROR,"Saved settings unavailable or unconfirmed: "+error);
            init_default_config();config.use_ini=true;config.ini_filename=name;config.transmit=false;
            config.simulated_backend_override=simulated;
            if(simulated)config.transmit_backend=TransmitBackendKind::SIMULATED;
            config_to_json();startup_config_handoff_ready.store(true,std::memory_order_release);
        }
        try {
            const auto saved = wsprrypi::database_configuration_input();
            initialize_privileged_network_runtime(saved.settings.private_settings.network_safety ==
                wsprrypi::SavedNetworkSafety::Enforced ? "enforced" : "insecure-disabled");
        } catch (const wsprrypi::InvalidSavedBandSelector &) {
            // Recovery must start even when a damaged private profile prevents
            // decoding the ordinary configuration. Keep every local output held.
            wsprrypi::pi_selector::domain().restart.store(true);
            initialize_privileged_network_runtime("enforced");
        }
        if(const auto host=wsprrypi::pi_managed_host())host->restore_recovery_listener_ports();
    }

    // First pass: Look for "-i <file>" before processing other options
    for (auto it = args.begin() + 1; it != args.end(); ++it)
    {
        if ((std::string(*it) == "-i" || std::string(*it) == "--ini-file") && (it + 1) != args.end())
        {
            if(wsprrypi::application_database_selected())throw std::invalid_argument("Active INI input is unavailable after SQLite selection");
            config.ini_filename = *(it + 1);
            config.use_ini = true;
            config.loop_tx = true;
            // Stage, validate, and commit the INI contents.
            std::string load_error;
            std::vector<std::string> warning_messages;

            try
            {
                validate_config_ini_input(config.ini_filename);
                iniFile.set_raw_passthrough_keys(
                    {{"Security", "Privileged Network Safety"}});
                iniFile.set_filename(config.ini_filename);

                if (!load_json(config.ini_filename, &load_error, &warning_messages))
                {
                    for (const auto &warning_message : warning_messages)
                    {
                        defer_startup_diagnostic(WARN, warning_message);
                    }

                    defer_startup_diagnostic(
                        ERROR,
                        std::string("Configuration load failed: ") + load_error);
                    defer_startup_diagnostic(
                        WARN,
                        "Using safe default configuration. Transmission disabled.");

                    init_default_config();
                    config.ini_filename = *(it + 1);
                    config.use_ini = true;
                    config.loop_tx = true;
                    config.transmit = false;
                    config_to_json();
                    startup_config_handoff_ready.store(true, std::memory_order_release);
                }
                else
                {
                    for (const auto &warning_message : warning_messages)
                    {
                        defer_startup_diagnostic(WARN, warning_message);
                    }

                    startup_config_handoff_ready.store(true, std::memory_order_release);
                }
            }
            catch (const std::exception &e)
            {
                defer_startup_diagnostic(
                    ERROR,
                    std::string("Configuration load failed: ") + e.what());
                defer_startup_diagnostic(
                    WARN,
                    "Using safe default configuration. Transmission disabled.");

                init_default_config();
                config.ini_filename = *(it + 1);
                config.use_ini = true;
                config.loop_tx = true;
                config.transmit = false;
                config_to_json();
                startup_config_handoff_ready.store(true, std::memory_order_release);
            }

            std::optional<std::string> privileged_network_setting;
            try
            {
                privileged_network_setting = iniFile.get_string_value(
                    "Security", "Privileged Network Safety");
            }
            catch (const std::exception &)
            {
                privileged_network_setting = std::nullopt;
            }
            initialize_privileged_network_runtime(privileged_network_setting);
            const auto network_safety = privileged_network_runtime_state();
            if (!network_safety.setting_was_valid)
            {
                defer_startup_diagnostic(
                    WARN,
                    "Privileged Network Safety is missing or invalid; enforcing local-LAN safety.");
            }
            else if (network_safety.active == PrivilegedNetworkMode::insecure_disabled)
            {
                defer_startup_diagnostic(WARN, "NETWORK SAFETY OFF");
            }

            if(const auto host=wsprrypi::pi_managed_host())host->restore_recovery_listener_ports();
            // Remove "-i <file>" from args
            args.erase(it, it + 2);
            break; // Exit loop after removing argument
        }
    }

    // Update argc and argv pointers for getopt_long()
    argc = args.size();
    argv = args.data();

    for (int i = 1; i < argc; ++i)
    {
        const std::string arg = argv[i];
        try
        {
            if (arg == "--backend" && i + 1 < argc)
            {
                config.transmit_backend =
                    parse_transmit_backend_option(argv[i + 1], false);
            }
            else if (arg.rfind("--backend=", 0) == 0)
            {
                config.transmit_backend =
                    parse_transmit_backend_option(arg.substr(10), false);
            }
        }
        catch (const std::exception &)
        {
        }
    }
    resolve_backend_specific_config(config);

    bool explicit_power_level = false;
    bool history_observation_seen = false;

    static struct option long_options[] = {
        {"help", no_argument, nullptr, 'h'},
        {"version", no_argument, nullptr, 'v'},
        {"use-system-clock-frequency-estimate", no_argument, nullptr, 'n'},
        {"repeat", no_argument, nullptr, 'r'},          // Global: config.loop_tx
        {"offset", no_argument, nullptr, 'o'},          // Via: [Extended] Offset = True
        {"journald", no_argument, nullptr, 'J'},        // Global: config.use_journald
        {"date-time-log", no_argument, nullptr, 'D'},   // Global: config.date_time_log
        {"debug-logging", no_argument, nullptr, 1018},  // Global: config.debug_logging
        {"no-debug-logging", no_argument, nullptr, 1019},
        {"allow-unqualified-frequency", no_argument, nullptr, 1056},
        {"no-allow-unqualified-frequency", no_argument, nullptr, 1057},
        {"allow-non-amateur-frequency", no_argument, nullptr, 1058},
        {"no-allow-non-amateur-frequency", no_argument, nullptr, 1059},
        {"no-web", no_argument, nullptr, 1020},
        {"no-http", no_argument, nullptr, 1061},
        {"history-observation", optional_argument, nullptr, 1064},
        {"no-offset", no_argument, nullptr, 1021},
        {"no-system-clock-frequency-estimate", no_argument, nullptr, 1022},
        {"gpio-frequency-residual-ppm", required_argument, nullptr, 1051},
        {"gpio-manual-ppm", required_argument, nullptr, 'p'},
        {"ppm", required_argument, nullptr, 'p'}, // Compatibility alias for GPIO manual PPM.
        {"si5351-ppm", required_argument, nullptr, 1052},
        {"mode", required_argument, nullptr, 1023},
        {"cw-message", required_argument, nullptr, 1024},
        {"cw-base-frequency", required_argument, nullptr, 1025},
        {"cw-shift-hz", required_argument, nullptr, 1026},
        {"cw-dot-seconds", required_argument, nullptr, 1027},
        {"cw-intra-element-gap", required_argument, nullptr, 1028},
        {"cw-inter-character-gap", required_argument, nullptr, 1029},
        {"cw-inter-word-gap", required_argument, nullptr, 1030},
        {"cw-fade-shape", required_argument, nullptr, 1031},
        {"cw-fade-in-ms", required_argument, nullptr, 1032},
        {"cw-fade-out-ms", required_argument, nullptr, 1033},
        {"cw-fade-slice-ms", required_argument, nullptr, 1034},
        {"cw-start-minute", required_argument, nullptr, 1035},
        {"cw-repeat-minutes", required_argument, nullptr, 1036},
        {"cw-start-second", required_argument, nullptr, 1050},
        {"use-led", no_argument, nullptr, 1037},
        {"no-led", no_argument, nullptr, 1038},
        {"use-shutdown", no_argument, nullptr, 1039},
        {"no-shutdown", no_argument, nullptr, 1040},
        {"gpio-power-level", required_argument, nullptr, 1041},
        {"rp1-gpio-drive-ma", required_argument, nullptr, 1055},
        {"si5351-power-level", required_argument, nullptr, 1042},
        {"amp-pin", required_argument, nullptr, 1043},
        {"amp-pin-active-high", no_argument, nullptr, 1044},
        {"amp-pin-active-low", no_argument, nullptr, 1045},
        {"no-amp-pin", no_argument, nullptr, 1046},
        {"dfcw-intra-element-gap", required_argument, nullptr, 1047},
        {"dfcw-inter-character-gap", required_argument, nullptr, 1048},
        {"dfcw-inter-word-gap", required_argument, nullptr, 1049},
        {"planner-preference", required_argument, nullptr, 1001},
        {"backend", required_argument, nullptr, 1002},
        {"qrss-message", required_argument, nullptr, 1003},
        {"qrss-frequency", required_argument, nullptr, 1004},
        {"qrss-dot-seconds", required_argument, nullptr, 1005},
        {"fskcw-message", required_argument, nullptr, 1006},
        {"fskcw-mark-frequency", required_argument, nullptr, 1007},
        {"fskcw-space-frequency", required_argument, nullptr, 1008},
        {"fskcw-dot-seconds", required_argument, nullptr, 1009},
        {"dfcw-message", required_argument, nullptr, 1010},
        {"dfcw-dot-frequency", required_argument, nullptr, 1011},
        {"dfcw-dash-frequency", required_argument, nullptr, 1012},
        {"dfcw-dot-seconds", required_argument, nullptr, 1013},
        {"si5351-i2c-bus", required_argument, nullptr, 1014},
        {"si5351-adapter-identity", required_argument, nullptr, 1080},
        {"si5351-i2c-address", required_argument, nullptr, 1015},
        {"si5351-reference-frequency", required_argument, nullptr, 1016},
        {"si5351-reference-source", required_argument, nullptr, 1053},
        {"si5351-crystal-load-capacitance", required_argument, nullptr, 1054},
        {"si5351-tx-output", required_argument, nullptr, 1017},
        {"si5351_i2c_bus", required_argument, nullptr, 1014},
        {"si5351_i2c_address", required_argument, nullptr, 1015},
        {"si5351_reference_frequency", required_argument, nullptr, 1016},
        {"si5351_reference_source", required_argument, nullptr, 1053},
        {"si5351_crystal_load_capacitance", required_argument, nullptr, 1054},
        {"si5351_tx_output", required_argument, nullptr, 1017},
        // Required arguments
        {"terminate", required_argument, nullptr, 'x'}, // Global: config.tx_iterations
        {"test-tone", required_argument, nullptr, 't'},
        {"transmit-gpio", required_argument, nullptr, 'a'}, // Via: [GPIO] Transmit Pin = 4
        {"transmit-pin", required_argument, nullptr, 'a'},
        {"led_pin", required_argument, nullptr, 'l'},         // Via: [Extended] LED Pin = 18
        {"led-pin", required_argument, nullptr, 'l'},
        {"shutdown_button", required_argument, nullptr, 's'}, // Via: [Server] Shutdown Button = 19
        {"shutdown-button", required_argument, nullptr, 's'},
        {"power_level", required_argument, nullptr, 'd'},     // Via: [GPIO]/[Si5351] Power Level
        {"power-level", required_argument, nullptr, 'd'},
        {"web-port", required_argument, nullptr, 'w'},    // Via: [Server] Port = 31415
        {"socket-port", required_argument, nullptr, 'k'}, // Via: [Server] Port = 31416
        {"socket-loopback-only", no_argument, nullptr, 1060},
        {"socket-loopback-family", required_argument, nullptr, 1062},
        {"rp1-development-confirmation-json", required_argument, nullptr, 1063},
        {nullptr, 0, nullptr, 0}};

    while (true)
    {
        int option_index = 0;
        int c = getopt_long(
            argc,
            argv,
            "h?vnroJDp:x:t:a:l:s:d:w:k:",
            long_options,
            &option_index);

        if (c == -1)
            break;

        switch (c)
        {
        // No arguments
        case 1060:
            config.socket_loopback_only = true;
            break;
        case 1061:
            config.enable_http = false;
            break;
        case 1064:
            if (history_observation_seen || optarg ||
                std::string_view(argv[optind - 1]) != "--history-observation")
                print_usage("--history-observation takes no value and may be specified once using its full name.", EXIT_FAILURE);
            history_observation_seen = true;
            if (history_observation)
                *history_observation = true;
            break;
        case 1062:
        {
            explicit_socket_loopback_family = true;
            const std::string family = optarg;
            if (family == "auto")
                config.socket_loopback_family = WebSocketLoopbackFamily::Auto;
            else if (family == "ipv6")
                config.socket_loopback_family = WebSocketLoopbackFamily::IPv6;
            else if (family == "ipv4")
                config.socket_loopback_family = WebSocketLoopbackFamily::IPv4;
            else
                print_usage("Socket loopback family must be auto, ipv6, or ipv4.", EXIT_FAILURE);
            break;
        }
        case 1063:
            config.rp1_development_confirmation_json = optarg;
            break;
        case 'h': // Help/Usage
        case '?':
        {
            print_usage(EXIT_SUCCESS);
        }
        case 'v': // Version
        {
            std::cout << get_version_string() << std::endl
                      << "Compiled backends: " << get_compiled_backends() << std::endl
                      << "Ancillary GPIO: " << (has_ancillary_gpio() ? "enabled" : "disabled") << std::endl;
            std::exit(EXIT_SUCCESS);
        }
        case 'n': // Use system-clock frequency estimate
        {
            config.gpio_use_system_clock_frequency_estimate = true;
            config.gpio_use_direct_pps_calibration = false;
            resolve_backend_specific_config(config);
            break;
        }
        case 'r': // Repeat
        {
            config.loop_tx = true;
            break;
        }
        case 'o': // Use Offset
        {
            config.use_offset = true;
            break;
        }
        case 'J': // Use journald logging backend
        {
            config.use_journald = true;
            break;
        }
        case 'D': // Add date/time stamps to stream logging
        {
            config.date_time_log = true;
            break;
        }
        case 1018:
        {
            config.debug_logging = true;
            break;
        }
        case 1019:
        {
            config.debug_logging = false;
            break;
        }
        case 1056:
        {
            config.allow_unqualified_frequency = true;
            break;
        }
        case 1057:
        {
            config.allow_unqualified_frequency = false;
            break;
        }
        case 1058:
        {
            config.allow_non_amateur_frequency = true;
            break;
        }
        case 1059:
        {
            config.allow_non_amateur_frequency = false;
            break;
        }
        case 1020:
        {
            config.enable_web = false;
            break;
        }
        case 1021:
        {
            config.use_offset = false;
            break;
        }
        case 1022:
        {
            config.gpio_use_system_clock_frequency_estimate = false;
            config.gpio_use_direct_pps_calibration = false;
            resolve_backend_specific_config(config);
            break;
        }
        case 1051:
        {
            try
            {
                const double ppm = std::stod(optarg);
                if (!std::isfinite(ppm) || ppm < -200.0 || ppm > 200.0)
                {
                    print_usage("GPIO frequency residual PPM must be a finite number from -200 through 200.", EXIT_FAILURE);
                }
                config.gpio_frequency_residual_ppm = ppm;
                resolve_backend_specific_config(config);
            }
            catch (const std::exception &)
            {
                print_usage("GPIO frequency residual PPM must be a number.", EXIT_FAILURE);
            }
            break;
        }
        case 1052:
        {
            try
            {
                const double ppm = std::stod(optarg);
                if (!std::isfinite(ppm) || ppm < -200.0 || ppm > 200.0)
                {
                    print_usage("Si5351 PPM must be a finite number from -200 through 200.", EXIT_FAILURE);
                }
                config.si5351_ppm = ppm;
                resolve_backend_specific_config(config);
            }
            catch (const std::exception &)
            {
                print_usage("Si5351 PPM must be a number.", EXIT_FAILURE);
            }
            break;
        }
        case 1023:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--mode is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.mode = parse_mode_option(optarg);
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1024:
        {
            if (config.use_ini)
            {
                print_usage("--cw-message is invalid when using saved settings.", EXIT_FAILURE);
            }
            const std::string message = trim_copy_string(optarg == nullptr ? "" : optarg);
            if (message.empty())
            {
                print_usage("CW message cannot be empty.", EXIT_FAILURE);
            }
            config.qrss.message = message;
            config.fskcw.message = message;
            config.dfcw.message = message;
            break;
        }
        case 1025:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-base-frequency is invalid when using saved settings.", EXIT_FAILURE);
                }
                const double frequency_hz =
                    parse_frequency_hz_option(optarg, "--cw-base-frequency");
                if (frequency_hz <= 0.0)
                {
                    print_usage("CW base frequency must be greater than 0.", EXIT_FAILURE);
                }
                config.qrss.frequency_hz = frequency_hz;
                config.fskcw.space_frequency_hz = frequency_hz;
                config.dfcw.dot_frequency_hz = frequency_hz;
                sync_cw_mode_config(config);
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1026:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-shift-hz is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.modulation_fsk_offset_hz =
                    parse_double_option(optarg, "--cw-shift-hz");
                sync_cw_mode_config(config);
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1027:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-dot-seconds is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.modulation_dot_seconds =
                    parse_double_option(optarg, "--cw-dot-seconds");
                sync_cw_mode_config(config);
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1028:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-intra-element-gap is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.cw_intra_element_gap =
                    parse_double_option(optarg, "--cw-intra-element-gap");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1029:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-inter-character-gap is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.cw_inter_character_gap =
                    parse_double_option(optarg, "--cw-inter-character-gap");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1030:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-inter-word-gap is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.cw_inter_word_gap =
                    parse_double_option(optarg, "--cw-inter-word-gap");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1031:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-fade-shape is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.cw_fade_shape = parse_cw_fade_shape_option(optarg);
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1032:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-fade-in-ms is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.cw_fade_in_ms =
                    parse_integer_option(optarg, "--cw-fade-in-ms");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1033:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-fade-out-ms is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.cw_fade_out_ms =
                    parse_integer_option(optarg, "--cw-fade-out-ms");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1034:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-fade-slice-ms is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.cw_fade_slice_ms =
                    parse_integer_option(optarg, "--cw-fade-slice-ms");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1035:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-start-minute is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.schedule_start_minute =
                    parse_integer_option(optarg, "--cw-start-minute");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1036:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-repeat-minutes is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.schedule_repeat_minutes =
                    parse_integer_option(optarg, "--cw-repeat-minutes");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1050:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--cw-start-second is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.schedule_start_second =
                    parse_integer_option(optarg, "--cw-start-second");
                if (config.schedule_start_second < 0 ||
                    config.schedule_start_second > 59)
                {
                    print_usage(
                        "--cw-start-second must be between 0 and 59.",
                        EXIT_FAILURE);
                }
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1037:
        {
            config.use_led = true;
            if (config.led_pin < 0)
            {
                config.led_pin = 18;
            }
            break;
        }
        case 1038:
        {
            config.use_led = false;
            break;
        }
        case 1039:
        {
            config.use_shutdown = true;
            if (config.shutdown_pin < 0)
            {
                config.shutdown_pin = 19;
            }
            break;
        }
        case 1040:
        {
            config.use_shutdown = false;
            break;
        }
        case 1041:
        {
            try
            {
                const int power =
                    parse_integer_option(optarg, "--gpio-power-level");
                if (power < 0 || power > 7)
                {
                    print_usage("Invalid GPIO power level. Expected 0 through 7.", EXIT_FAILURE);
                }
                config.gpio_power_level = power;
                resolve_backend_specific_config(config);
                explicit_power_level = true;
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1042:
        {
            try
            {
                const int power =
                    parse_integer_option(optarg, "--si5351-power-level");
                if (power < 1 || power > 4)
                {
                    print_usage("Invalid Si5351 power level. Expected 1 through 4.", EXIT_FAILURE);
                }
                config.si5351_power_level = power;
                resolve_backend_specific_config(config);
                explicit_power_level = true;
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1055:
        {
            try
            {
                const int drive =
                    parse_integer_option(optarg, "--rp1-gpio-drive-ma");
                if (!is_supported_rp1_gpio_drive_ma(drive))
                {
                    print_usage(
                        "Invalid RP1 GPIO drive. Expected 2, 4, 8, or 12 mA.",
                        EXIT_FAILURE);
                }
                config.rp1_gpio_drive_ma = drive;
                resolve_backend_specific_config(config);
                explicit_power_level = true;
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1043:
        {
            try
            {
                const int amp_pin =
                    parse_integer_option(optarg, "--amp-pin");
                if (amp_pin < 0 || amp_pin > 27)
                {
                    print_usage("Invalid Amp Pin. Expected GPIO 0 through 27.", EXIT_FAILURE);
                }
                config.use_amp = true;
                config.amp_pin = amp_pin;
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1044:
        {
            config.amp_pin_active_high = true;
            break;
        }
        case 1045:
        {
            config.amp_pin_active_high = false;
            break;
        }
        case 1046:
        {
            config.use_amp = false;
            config.amp_pin = -1;
            break;
        }
        case 1047:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--dfcw-intra-element-gap is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.dfcw_intra_element_gap =
                    parse_double_option(optarg, "--dfcw-intra-element-gap");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1048:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--dfcw-inter-character-gap is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.dfcw_inter_character_gap =
                    parse_double_option(optarg, "--dfcw-inter-character-gap");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1049:
        {
            try
            {
                if (config.use_ini)
                {
                    print_usage("--dfcw-inter-word-gap is invalid when using saved settings.", EXIT_FAILURE);
                }
                config.dfcw_inter_word_gap =
                    parse_double_option(optarg, "--dfcw-inter-word-gap");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1001: // Select WSPR planner preference
        {
            try
            {
                config.wspr_planner_preference =
                    parse_planner_preference_option(optarg);
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1002: // Select transmit backend
        {
            try
            {
                config.transmit_backend =
                    parse_transmit_backend_option(optarg);
                config.simulated_backend_override = config.transmit_backend == TransmitBackendKind::SIMULATED;
                if (config.transmit_backend == TransmitBackendKind::SI5351 &&
                    !explicit_power_level)
                {
                    config.si5351_power_level = 1;
                }
                resolve_backend_specific_config(config);
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1003:
        case 1004:
        case 1005:
        case 1006:
        case 1007:
        case 1008:
        case 1009:
        case 1010:
        case 1011:
        case 1012:
        case 1013:
        {
            break;
        }
        case 1080:
            config.si5351_adapter_identity = optarg;
            break;
        case 1014:
        {
            try
            {
                config.si5351_i2c_bus =
                    parse_integer_option(optarg, "--si5351-i2c-bus");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1015:
        {
            try
            {
                config.si5351_i2c_address =
                    parse_integer_option(optarg, "--si5351-i2c-address", 0);
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1016:
        {
            try
            {
                config.si5351_reference_hz =
                    parse_integer_option(optarg, "--si5351-reference-frequency");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1053:
        {
            try
            {
                config.si5351_reference_source =
                    parse_si5351_reference_source_option(optarg);
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1054:
        {
            try
            {
                config.si5351_crystal_load_capacitance_pf =
                    parse_integer_option(optarg, "--si5351-crystal-load-capacitance");
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        case 1017:
        {
            try
            {
                config.si5351_tx_output =
                    parse_si5351_tx_output_option(optarg);
            }
            catch (const std::exception &e)
            {
                print_usage(e.what(), EXIT_FAILURE);
            }
            break;
        }
        // Required arguments
        case 'p': // Apply GPIO manual PPM
        {
            try
            {
                double ppm = std::stod(optarg);
                if (!std::isfinite(ppm))
                {
                    print_usage("GPIO manual PPM must be a finite number.", EXIT_FAILURE);
                }
                if (ppm < -kMaximumGpioFrequencyCorrectionPpm ||
                    ppm > kMaximumGpioFrequencyCorrectionPpm)
                {
                    print_usage(
                        "GPIO manual PPM must be within -200 to 200.",
                        EXIT_FAILURE);
                }

                config.gpio_manual_ppm = ppm;
                config.gpio_use_system_clock_frequency_estimate = false;
                config.gpio_use_direct_pps_calibration = false;
                resolve_backend_specific_config(config);
            }
            catch (const std::exception &)
            {
                config.gpio_use_system_clock_frequency_estimate = true;
                resolve_backend_specific_config(config);
                print_usage("GPIO manual PPM must be a number.", EXIT_FAILURE);
            }
            break;
        }
        case 'x': // Terminate after x iterations
        {
            if (!config.use_ini)
            {
                try
                {
                    config.tx_iterations.store(std::stoi(optarg));
                }
                catch (const std::invalid_argument &)
                {
                    llog.logE(ERROR, "Invalid number format for transmit iterations: ", optarg, " - Using default (1).");
                }
                catch (const std::out_of_range &)
                {
                    llog.logE(ERROR, "Number out of range for transmit iterations: ", optarg, " - Using default (1).");
                }
                // Set config.tx_iterations to at least 1
                config.tx_iterations.store((config.tx_iterations.load() == 0) ? 1 : config.tx_iterations.load()); // Equal to at least 1
            }
            break;
        }
        case 't': // Use test-tone
        {
            if (!config.use_ini)
            {
                test_tone_tokens.emplace_back(optarg);

                // Direct test tone is a transient startup mode selected from
                // the CLI. It is not persisted into config storage.
                config.mode = ModeType::TONE;
            }
            else
            {
                print_usage("Test tone is invalid when using saved settings.", EXIT_FAILURE);
            }
            break;
        }
        case 'a': // Specify transmit pin
        {
            try
            {
                std::size_t consumed = 0;
                const int transmit_pin = std::stoi(optarg, &consumed);
                if (consumed != std::strlen(optarg) ||
                    !is_valid_runtime_transmit_gpio(transmit_pin))
                {
                    print_usage(transmit_gpio_validation_message(), EXIT_FAILURE);
                }

                config.gpio_tx_pin = transmit_pin;
                resolve_backend_specific_config(config);
            }
            catch (const std::exception &)
            {
                print_usage(transmit_gpio_validation_message(), EXIT_FAILURE);
            }
            break;
        }
        case 'l': // LED Pin
        {
            try
            {
                int led_pin = std::stoi(optarg);
                if (led_pin < 0 || led_pin > 27)
                {
                    print_usage("Invalid LED pin.", EXIT_FAILURE);
                }

                else
                {
                    config.led_pin = led_pin;
                    config.use_led = true;
                }
            }
            catch (const std::exception &)
            {
                print_usage("Invalid LED pin.", EXIT_FAILURE);
            }
            break;
        }
        case 's': // Shutdown button/pin
        {
            try
            {
                int shutdown_pin = std::stoi(optarg);
                if (shutdown_pin < 0 || shutdown_pin > 27)
                {
                    print_usage("Invalid shutdown pin.", EXIT_FAILURE);
                }

                else
                {
                    config.shutdown_pin = shutdown_pin;
                    config.use_shutdown = true;
                }
            }
            catch (const std::exception &)
            {
                print_usage("Invalid shutdown pin.", EXIT_FAILURE);
            }
            break;
        }
        case 'd': // Legacy backend-specific power option
        {
            try
            {
                const int power = parse_integer_option(optarg, "--power_level");
                if (config.transmit_backend == TransmitBackendKind::SI5351)
                {
                    if (power < 1 || power > 4)
                        print_usage("Invalid Si5351 power level. Expected 1 through 4.", EXIT_FAILURE);
                    config.si5351_power_level = power;
                }
                else if (config.transmit_backend == TransmitBackendKind::RP1_GPCLK)
                {
                    if (!is_supported_rp1_gpio_drive_ma(power))
                        print_usage("Invalid RP1 GPIO drive. Expected 2, 4, 8, or 12 mA.", EXIT_FAILURE);
                    config.rp1_gpio_drive_ma = power;
                }
                else
                {
                    if (power < 0 || power > 7)
                        print_usage("Invalid GPIO power level. Expected 0 through 7.", EXIT_FAILURE);
                    config.gpio_power_level = power;
                }
                resolve_backend_specific_config(config);
                explicit_power_level = true;
            }
            catch (const std::exception &error)
            {
                print_usage(error.what(), EXIT_FAILURE);
            }
            break;
        }
        case 'w': // Set web port number
        {
            try
            {
                int port = std::stoi(optarg);
                if (port < 1024 || port > 49151)
                {
                    llog.logS(WARN, "Invalid web number. Using default: 31415.");
                    config.web_port = 31415;
                }
                else
                {
                    config.web_port = port;
                }
            }
            catch (const std::exception &)
            {
                llog.logE(WARN, "Invalid web port, defaulting to 31415.");
                config.web_port = 31415;
            }
            break;
        }
        case 'k': // Set socket port number
        {
            try
            {
                int port = std::stoi(optarg);
                if (port < 1024 || port > 49151)
                {
                    llog.logS(WARN, "Invalid socket port number. Using default: 31416.");
                    config.socket_port = 31416;
                }
                else
                {
                    config.socket_port = port;
                }
            }
            catch (const std::exception &)
            {
                llog.logE(WARN, "Invalid socket port, defaulting to 31416.");
                config.socket_port = 31416;
            }
            break;
        }
        default:
        {
            llog.logE(ERROR, "Unknown argument: '", static_cast<char>(c), "'");
            break;
        }
        }
    }

    std::string qrss_message_arg;
    std::string qrss_frequency_arg;
    std::string qrss_dot_seconds_arg;
    std::string fskcw_message_arg;
    std::string fskcw_mark_frequency_arg;
    std::string fskcw_space_frequency_arg;
    std::string fskcw_dot_seconds_arg;
    std::string dfcw_message_arg;
    std::string dfcw_dot_frequency_arg;
    std::string dfcw_dash_frequency_arg;
    std::string dfcw_dot_seconds_arg;
    for (int i = 1; i < argc; ++i)
    {
        const std::string arg = argv[i];
        if (arg == "--qrss-message" && i + 1 < argc)
        {
            qrss_message_arg = argv[++i];
        }
        else if (arg == "--qrss-frequency" && i + 1 < argc)
        {
            qrss_frequency_arg = argv[++i];
        }
        else if (arg == "--qrss-dot-seconds" && i + 1 < argc)
        {
            qrss_dot_seconds_arg = argv[++i];
        }
        else if (arg == "--fskcw-message" && i + 1 < argc)
        {
            fskcw_message_arg = argv[++i];
        }
        else if (arg == "--fskcw-mark-frequency" && i + 1 < argc)
        {
            fskcw_mark_frequency_arg = argv[++i];
        }
        else if (arg == "--fskcw-space-frequency" && i + 1 < argc)
        {
            fskcw_space_frequency_arg = argv[++i];
        }
        else if (arg == "--fskcw-dot-seconds" && i + 1 < argc)
        {
            fskcw_dot_seconds_arg = argv[++i];
        }
        else if (arg == "--dfcw-message" && i + 1 < argc)
        {
            dfcw_message_arg = argv[++i];
        }
        else if (arg == "--dfcw-dot-frequency" && i + 1 < argc)
        {
            dfcw_dot_frequency_arg = argv[++i];
        }
        else if (arg == "--dfcw-dash-frequency" && i + 1 < argc)
        {
            dfcw_dash_frequency_arg = argv[++i];
        }
        else if (arg == "--dfcw-dot-seconds" && i + 1 < argc)
        {
            dfcw_dot_seconds_arg = argv[++i];
        }
    }

    const bool any_qrss_arg =
        !qrss_message_arg.empty() ||
        !qrss_frequency_arg.empty() ||
        !qrss_dot_seconds_arg.empty();
    if (any_qrss_arg)
    {
        if (config.use_ini)
        {
            print_usage("QRSS test mode is invalid when using saved settings.", EXIT_FAILURE);
        }

        if (qrss_message_arg.empty() ||
            qrss_frequency_arg.empty() ||
            qrss_dot_seconds_arg.empty())
        {
            print_usage(
                "QRSS test mode requires --qrss-message, --qrss-frequency, and --qrss-dot-seconds.",
                EXIT_FAILURE);
        }

        std::string error_message;
        if (!set_qrss_startup_request(
                qrss_message_arg,
                qrss_frequency_arg,
                qrss_dot_seconds_arg,
                &error_message))
        {
            print_usage(error_message, EXIT_FAILURE);
        }

        clear_direct_tone_startup_request();
        clear_fskcw_startup_request();
        clear_dfcw_startup_request();
        config.qrss.message = trim_copy_string(qrss_message_arg);
        config.qrss.frequency_hz = std::stod(qrss_frequency_arg);
        config.qrss.dot_seconds = std::stod(qrss_dot_seconds_arg);
        config.mode = ModeType::QRSS;
    }

    const bool any_fskcw_arg =
        !fskcw_message_arg.empty() ||
        !fskcw_mark_frequency_arg.empty() ||
        !fskcw_space_frequency_arg.empty() ||
        !fskcw_dot_seconds_arg.empty();
    if (any_fskcw_arg)
    {
        if (config.use_ini)
        {
            print_usage("FSKCW test mode is invalid when using saved settings.", EXIT_FAILURE);
        }

        if (fskcw_message_arg.empty() ||
            fskcw_mark_frequency_arg.empty() ||
            fskcw_space_frequency_arg.empty() ||
            fskcw_dot_seconds_arg.empty())
        {
            print_usage(
                "FSKCW test mode requires --fskcw-message, --fskcw-mark-frequency, --fskcw-space-frequency, and --fskcw-dot-seconds.",
                EXIT_FAILURE);
        }

        std::string error_message;
        if (!set_fskcw_startup_request(
                fskcw_message_arg,
                fskcw_mark_frequency_arg,
                fskcw_space_frequency_arg,
                fskcw_dot_seconds_arg,
                &error_message))
        {
            print_usage(error_message, EXIT_FAILURE);
        }

        clear_direct_tone_startup_request();
        clear_qrss_startup_request();
        clear_dfcw_startup_request();
        config.fskcw.message = trim_copy_string(fskcw_message_arg);
        config.fskcw.mark_frequency_hz = std::stod(fskcw_mark_frequency_arg);
        config.fskcw.space_frequency_hz = std::stod(fskcw_space_frequency_arg);
        config.fskcw.dot_seconds = std::stod(fskcw_dot_seconds_arg);
        config.mode = ModeType::FSKCW;
    }

    const bool any_dfcw_arg =
        !dfcw_message_arg.empty() ||
        !dfcw_dot_frequency_arg.empty() ||
        !dfcw_dash_frequency_arg.empty() ||
        !dfcw_dot_seconds_arg.empty();

    if (explicit_cw_start_second &&
        (any_qrss_arg || any_fskcw_arg || any_dfcw_arg))
    {
        print_usage(
            "--cw-start-second is a scheduled CW option and cannot be combined with transient QRSS, FSKCW, or DFCW startup options.",
            EXIT_FAILURE);
    }
    if (any_dfcw_arg)
    {
        if (config.use_ini)
        {
            print_usage("DFCW test mode is invalid when using saved settings.", EXIT_FAILURE);
        }

        if (dfcw_message_arg.empty() ||
            dfcw_dot_frequency_arg.empty() ||
            dfcw_dash_frequency_arg.empty() ||
            dfcw_dot_seconds_arg.empty())
        {
            print_usage(
                "DFCW test mode requires --dfcw-message, --dfcw-dot-frequency, --dfcw-dash-frequency, and --dfcw-dot-seconds.",
                EXIT_FAILURE);
        }

        std::string error_message;
        if (!set_dfcw_startup_request(
                dfcw_message_arg,
                dfcw_dot_frequency_arg,
                dfcw_dash_frequency_arg,
                dfcw_dot_seconds_arg,
                &error_message))
        {
            print_usage(error_message, EXIT_FAILURE);
        }

        clear_direct_tone_startup_request();
        clear_qrss_startup_request();
        clear_fskcw_startup_request();
        config.dfcw.message = trim_copy_string(dfcw_message_arg);
        config.dfcw.dot_frequency_hz = std::stod(dfcw_dot_frequency_arg);
        config.dfcw.dash_frequency_hz = std::stod(dfcw_dash_frequency_arg);
        config.dfcw.dot_seconds = std::stod(dfcw_dot_seconds_arg);
        config.mode = ModeType::DFCW;
    }

    if (config.mode == ModeType::WSPR)
    {
        if (!config.use_ini)
        {
            // Handle positional arguments after parsing options
            std::vector<std::string> positional_args;
            for (int i = optind; i < argc; ++i)
            {
                positional_args.push_back(argv[i]);
            }

            // Extract required positional arguments
            if (positional_args.size() < 4)
            {
                print_usage("Missing required positional arguments: callsign, gridsquare, power, and dial_frequency.", EXIT_FAILURE);
            }

            std::string callsign = positional_args[0];
            normalize_wspr_callsign(callsign);
            config.callsign = callsign;

            std::string gridsquare = positional_args[1];
            normalize_wspr_locator(gridsquare);
            config.grid_square = gridsquare;

            // Validate power to standard values
            try
            {
                int power = std::stoi(positional_args[2]);
                int rounded_power = round_to_nearest_wspr_power(power);
                if (power != rounded_power)
                {
                    llog.logS(DEBUG, "Power rounded to standard value: ", rounded_power);
                }
                config.power_dbm = rounded_power;
            }
            catch (...)
            {
                print_usage("Invalid power value. Must be an integer.", EXIT_FAILURE);
            }

            // Put frequencies in string, validate later
            // Convert frequencies (positional_args[3] and beyond) into a space-separated string
            try
            {
                config.frequencies = join_frequencies(positional_args, 3);
            }
            catch (const std::exception &e)
            {
                print_usage(std::string("Failed to capture frequencies: ") + e.what(), EXIT_FAILURE);
            }

            sync_wspr_mode_config(config);
        }
    }
    if (explicit_socket_loopback_family && !config.socket_loopback_only)
        print_usage("--socket-loopback-family requires --socket-loopback-only.", EXIT_FAILURE);

    resolve_backend_specific_config(config);

    // Validate every occurrence with the final effective settings. Deferral
    // must not let a later option hide an invalid earlier tone argument.
    for (const auto &token : test_tone_tokens)
    {
        std::string error_message;
        if (!set_direct_tone_startup_request(token, &error_message))
            print_usage(error_message, EXIT_FAILURE);
    }
    if (config.mode != ModeType::TONE)
        clear_direct_tone_startup_request();

    if (config.mode == ModeType::WSPR)
    {
        sync_wspr_mode_config(config);
    }

    // Re-save any config changes in the JSON
    config_to_json();

    return true;
#endif
}

bool consume_startup_config_handoff() noexcept
{
    return startup_config_handoff_ready.exchange(false, std::memory_order_acq_rel);
}

bool apply_managed_startup_policy_if_requested(bool startup_config_handoff)
{
    if (!startup_config_handoff || !config.use_ini)
    {
        return false;
    }

    return apply_enable_on_boot_startup_policy();
}
