/**
 * @file config_handler.cpp
 * @brief Provides an interface to ArgParserConfig and JSON config
 *
 * This project is licensed under the MIT License. See LICENSE.md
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

#include "firmware_mutation.hpp"
#include "pi_board_guard.hpp"
#include "pi_output_control.hpp"
#include "local_output/runtime.hpp"
#include "output_runtime_bridge.hpp"
#include "config_handler.hpp"
#include "pi_band_selector_domain.hpp"
#include "application_recovery/restore_hold.hpp"
#include "pi_band_selector_allocation.hpp"
#include "device_management/browser_api.hpp"
#include "application_storage/application_state.hpp"
#include "application_storage/ini_migration.hpp"
#include "application_control/advanced_settings.hpp"
#include "application_control/local_transport.hpp"
#include "pi_managed_host_runtime.hpp"
#include "privileged_network_admin.hpp"
#include "device_management/pi_management_journal.hpp"
#include "i2c_bus_inventory.hpp"
#ifdef _WIN32
#include "native_windows_file.hpp"
#else
#include "WSPR-Transmitter/src/linux_i2c_identity.hpp"
#endif
#if defined(__APPLE__) && defined(WSPRRYPI_SI5351_TRANSPORT)
#include "WSPR-Transmitter/src/mcp2221a_macos.hpp"
#include <mach-o/dyld.h>
#endif
#include "config_handler_deserialization.hpp"
#include "config_handler_serialization.hpp"

#include <atomic>
#include "backend_capabilities.hpp"
#include "arg_parser.hpp"
#include "ini_file.hpp"
#include "json.hpp"
#include "logging.hpp"
#include "scheduling.hpp"
#include "rp1_gpclk_route_service.hpp"
#include "transmitter_runtime_bridge.hpp"
#if WSPRRYPI_BACKEND_SI5351
#include "si5351_device.hpp"
#endif
#include "version.hpp"

#include "si5351_inventory_process.hpp"

#include <algorithm>
#include <cctype>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <map>
#include <mutex>
#include <openssl/sha.h>
#include <optional>
#include <shared_mutex>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>
#ifndef _WIN32
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#endif

ArgParserConfig config;
nlohmann::json jConfig;

namespace {
ConfigPersistenceCoordinator config_persistence_owner;
ConfigPersistenceCoordinator config_interactive_enable_owner;
ConfigSnapshotValidator config_snapshot_validator;
ConfigStockCoordinator config_stock_coordinator;
ConfigIniDraftObserver config_ini_draft_observer;
ConfigIniInputGuard config_ini_input_guard;
ConfigPrivateCoordinator config_private_coordinator;
ConfigAdvancedCoordinator config_advanced_coordinator;
ConfigPrivateCoordinator config_selector_coordinator;
thread_local bool explicit_config_persistence = false;
struct ExplicitConfigPersistence {
    bool previous{explicit_config_persistence};
    ExplicitConfigPersistence(){explicit_config_persistence=true;}
    ~ExplicitConfigPersistence(){explicit_config_persistence=previous;}
};
}
void set_config_persistence_owner(ConfigPersistenceCoordinator owner,ConfigSnapshotValidator validator,
    ConfigStockCoordinator stock,ConfigIniDraftObserver draft,ConfigIniInputGuard input,ConfigPrivateCoordinator private_owner,ConfigAdvancedCoordinator advanced_owner,ConfigPrivateCoordinator selector_owner,
    ConfigPersistenceCoordinator interactive_enable_owner) {
    std::lock_guard lock(config_update_mutex());
    if(bool(owner)!=bool(validator)||bool(owner)!=bool(stock)||((draft||input||private_owner||advanced_owner||selector_owner||interactive_enable_owner)&&!owner))throw std::invalid_argument("Configuration persistence, snapshot and stock owners must be installed together");
    config_persistence_owner=std::move(owner);
    config_snapshot_validator=std::move(validator);
    config_stock_coordinator=std::move(stock);
    config_ini_draft_observer=std::move(draft);
    config_ini_input_guard=std::move(input);
    config_private_coordinator=std::move(private_owner);
    config_advanced_coordinator=std::move(advanced_owner);
    config_selector_coordinator=std::move(selector_owner);
    config_interactive_enable_owner=std::move(interactive_enable_owner);
}
void validate_config_ini_input(const std::string &filename){
    std::lock_guard lock(config_update_mutex());
    if(wsprrypi::application_database_selected()&&filename!=wsprrypi::application_configuration_namespace())
        throw std::invalid_argument("Configuration namespace does not match selected application state");
    if(config_ini_input_guard)config_ini_input_guard(filename);
}
bool read_owned_ini_snapshot(const std::string &path,std::optional<std::string> &bytes){
    std::lock_guard lock(config_update_mutex());
    if(wsprrypi::application_database_selected())
        throw std::logic_error("File configuration reads are unavailable for database state");
    if(!config_persistence_owner||!config.use_ini||path!=config.ini_filename)return false;
    try{validate_config_ini_input(path);bytes=wsprrypi::PiManagementJournal::read_ini_input(path).bytes;}
    catch(...){bytes.reset();}
    return true;
}

bool transmit_backend_is_compiled(TransmitBackendKind backend) noexcept
{
    switch (backend)
    {
    case TransmitBackendKind::GPIO:
        return WSPRRYPI_BACKEND_RPI_GPIO;
    case TransmitBackendKind::RP1_GPCLK:
        return WSPRRYPI_BACKEND_RP1_GPCLK;
    case TransmitBackendKind::SI5351:
        return WSPRRYPI_BACKEND_SI5351;
    case TransmitBackendKind::SIMULATED:
        return WSPRRYPI_BACKEND_SIMULATED;
    }
    return false;
}

bool transmit_backend_requires_root(TransmitBackendKind backend) noexcept
{
    switch (backend)
    {
    case TransmitBackendKind::SIMULATED:
        return false;
    case TransmitBackendKind::SI5351:
        return build_has_physical_gpio_capability();
    case TransmitBackendKind::GPIO:
    case TransmitBackendKind::RP1_GPCLK:
        return true;
    }
    return true;
}

bool build_has_physical_gpio_capability() noexcept
{
    return WSPRRYPI_BACKEND_RPI_GPIO || WSPRRYPI_BACKEND_RP1_GPCLK ||
        WSPRRYPI_ANCILLARY_GPIO;
}

std::string transmit_backend_unavailable_message(TransmitBackendKind backend)
{
    return std::string("Backend '") + transmit_backend_kind_to_string(backend) +
        "' is valid but unavailable in this build. Compiled backends: " +
        get_compiled_backends() + ".";
}

namespace
{
    bool g_patch_all_from_web_runtime_apply_suppressed_for_test = false;
    std::atomic<double> g_published_wspr_audio_offset_hz{WSPR_AUDIO_OFFSET_HZ};
    std::shared_mutex g_test_tone_planning_snapshot_mutex;
    TestTonePlanningConfigSnapshot g_test_tone_planning_snapshot{};
    std::optional<bool> g_si5351_detection_override;
    std::optional<Si5351AddressInventory> g_si5351_address_inventory_override;
    std::mutex si5351_inventory_mutex;
    Si5351AddressInventory si5351_inventory_cache;
    [[maybe_unused]] int si5351_inventory_reference = 0;
    std::string si5351_inventory_identity;
#if defined(__APPLE__) && defined(WSPRRYPI_SI5351_TRANSPORT)
    std::optional<mcp2221a::Inventory> si5351_native_inventory_override;
    std::optional<mcp2221a::Endpoint> si5351_native_binding;
    int si5351_native_address = -1;
#endif
#ifndef _WIN32
    std::optional<linux_i2c_identity::Adapter> si5351_inventory_binding;
#endif
    std::optional<std::vector<std::string>> si5351_inventory_command_override;
    std::function<void()> si5351_inventory_after_spawn_for_test;
    std::string interactive_enable_file_stamp;

    // Identify our own persisted interactive Enable across file-monitor reloads.
    // An external rewrite (even to identical values), a direct HTTP mutation,
    // or process restart removes this exception and uses immediate cancellation.
    std::string config_file_stamp(const std::string &path)
    {
        if(wsprrypi::application_database_selected()) {
            validate_config_ini_input(path);
            const auto saved=wsprrypi::database_configuration_input();
            return path+":"+saved.record_revision;
        }
#ifdef _WIN32
        namespace wf=wsprrypi::windows_file;
        try{
            const auto name=wf::path_from_utf8(path);wf::ParentChain parents(name,wf::current_sid());
            wf::Handle handle(::CreateFileW(wf::api_path(name).c_str(),READ_CONTROL|FILE_READ_ATTRIBUTES,FILE_SHARE_READ,
                nullptr,OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr));
            wf::require(handle.get()!=INVALID_HANDLE_VALUE);const auto info=wf::inspect(handle.get(),false);
            wf::verify_security(handle.get(),wf::current_sid(),false,false);
            std::string identity;for(const auto byte:info.file_id.FileId.Identifier){identity+="0123456789abcdef"[byte>>4];identity+="0123456789abcdef"[byte&15];}
            return path+":"+std::to_string(info.file_id.VolumeSerialNumber)+":"+identity+":"+
                std::to_string(info.standard.EndOfFile.QuadPart)+":"+std::to_string(info.basic.LastWriteTime.QuadPart)+":"+std::to_string(info.basic.ChangeTime.QuadPart);
        }catch(const std::exception &){return {};}
#else
        struct stat info{};
        if (stat(path.c_str(), &info) != 0) return {};
#if defined(__APPLE__)
        const auto modified = info.st_mtimespec;
        const auto changed = info.st_ctimespec;
#else
        const auto modified = info.st_mtim;
        const auto changed = info.st_ctim;
#endif
        return path + ":" + std::to_string(info.st_dev) + ":" +
            std::to_string(info.st_ino) + ":" + std::to_string(info.st_size) + ":" +
            std::to_string(modified.tv_sec) + ":" + std::to_string(modified.tv_nsec) + ":" +
            std::to_string(changed.tv_sec) + ":" + std::to_string(changed.tv_nsec);
#endif
    }

    void require_persistable_gpio_manual_ppm(double ppm)
    {
        if (std::fpclassify(ppm) == FP_SUBNORMAL)
        {
            throw std::runtime_error(
                "GPIO.Manual PPM is too small to use. Enter 0 or a measured value.");
        }
    }

    void publish_test_tone_planning_config(const ArgParserConfig &source)
    {
        TestTonePlanningConfigSnapshot snapshot;
        snapshot.transmit_backend = source.transmit_backend;
        snapshot.allow_unqualified_frequency = source.allow_unqualified_frequency;
        snapshot.allow_non_amateur_frequency = source.allow_non_amateur_frequency;
        snapshot.wspr_audio_offset_hz = source.wspr.audio_offset_hz;
        snapshot.wspr_frequency_profile = source.wspr.frequency_profile;
        snapshot.wspr_band_preferences = source.wspr.band_preferences;
        snapshot.wspr_frequency_entries = source.wspr_frequency_entries;
        snapshot.band_gpio = source.band_gpio;

        std::unique_lock<std::shared_mutex> lock(
            g_test_tone_planning_snapshot_mutex);
        g_test_tone_planning_snapshot = std::move(snapshot);
        g_published_wspr_audio_offset_hz.store(
            source.wspr.audio_offset_hz,
            std::memory_order_release);
    }

    std::string si5351_detection_unavailable_message(
        const std::string &detail = std::string())
    {
        std::string message =
            "Si5351 transmission is unavailable because no Si5351 device was detected on the I2C bus.";
        if (!detail.empty())
        {
            message += " ";
            message += detail;
        }
        return message;
    }

    std::string trim_copy(const std::string &value);


    int parse_integer_config_value(
        const nlohmann::json &source,
        const std::string &context,
        int base = 10)
    {
        if (source.is_number_integer())
        {
            return source.get<int>();
        }

        if (source.is_number_unsigned())
        {
            const auto value = source.get<unsigned int>();
            if (value > static_cast<unsigned int>(std::numeric_limits<int>::max()))
            {
                throw std::runtime_error(context + " is out of range.");
            }
            return static_cast<int>(value);
        }

        if (source.is_string())
        {
            const std::string raw = trim_copy(source.get<std::string>());
            std::size_t consumed = 0;
            try
            {
                const int parsed = std::stoi(raw, &consumed, base);
                if (consumed == raw.size())
                {
                    return parsed;
                }
            }
            catch (const std::invalid_argument &)
            {
            }
            catch (const std::out_of_range &)
            {
                throw std::runtime_error(context + " is out of range.");
            }
        }

        throw std::runtime_error(context + " must be an integer.");
    }


    std::string format_si5351_i2c_address(int address)
    {
        static constexpr char kHexDigits[] = "0123456789ABCDEF";
        unsigned int value = static_cast<unsigned int>(address);
        std::string formatted = "0x";
        formatted.push_back(kHexDigits[(value >> 4) & 0xF]);
        formatted.push_back(kHexDigits[value & 0xF]);
        return formatted;
    }

    int normalize_gpio_transmit_pin(int gpio) noexcept
    {
        return is_supported_transmit_gpio(gpio) ? gpio : kDefaultTransmitGpio;
    }


    const char *mode_type_to_string(ModeType mode) noexcept
    {
        switch (mode)
        {
        case ModeType::WSPR: return "WSPR";
        case ModeType::QRSS: return "QRSS";
        case ModeType::FSKCW: return "FSKCW";
        case ModeType::DFCW: return "DFCW";
        case ModeType::TONE: return "TONE";
        }

        return "WSPR";
    }



    nlohmann::json make_plan_validation_error_details(
        const wspr::TransmissionPlanResult &plan)
    {
        nlohmann::json details;
        details["status"] = "invalid_config";
        details["plan_status"] = std::string(wspr::to_string(plan.status));
        details["message"] = plan.message;

        if (!plan.rationale.empty())
        {
            details["rationale"] = plan.rationale;
        }

        if (!plan.normalized_callsign.empty())
        {
            details["normalized_callsign"] = plan.normalized_callsign;
        }

        if (!plan.normalized_locator.empty())
        {
            details["normalized_locator"] = plan.normalized_locator;
        }

        return details;
    }

    bool validate_wspr_semantics(
        const ArgParserConfig &candidate,
        std::string *error_message,
        nlohmann::json *error_details = nullptr)
    {
        if (candidate.mode != ModeType::WSPR)
        {
            return true;
        }

        const std::string trimmed_callsign = trim_copy(candidate.callsign);
        const std::string trimmed_locator = trim_copy(candidate.grid_square);
        if (trimmed_callsign.empty() || trimmed_locator.empty())
        {
            return true;
        }

        const auto preference =
            wspr_planner_preference_to_plan_preference(
                candidate.wspr_planner_preference);
        const auto plan = wspr::plan_transmission(
            candidate.callsign,
            candidate.grid_square,
            candidate.power_dbm,
            preference);

        if (plan.ok)
        {
            return true;
        }

        const nlohmann::json details = make_plan_validation_error_details(plan);
        if (error_message != nullptr)
        {
            *error_message = plan.message;
        }
        if (error_details != nullptr)
        {
            *error_details = details;
        }
        return false;
    }

    const std::array<std::pair<HamBand, const char *>, HAM_BAND_COUNT> kHamBandJsonKeys = {{
        {HamBand::BAND_2200M, "2200m"},
        {HamBand::BAND_630M, "630m"},
        {HamBand::BAND_160M, "160m"},
        {HamBand::BAND_80M, "80m"},
        {HamBand::BAND_60M, "60m"},
        {HamBand::BAND_40M, "40m"},
        {HamBand::BAND_30M, "30m"},
        {HamBand::BAND_20M, "20m"},
        {HamBand::BAND_17M, "17m"},
        {HamBand::BAND_15M, "15m"},
        {HamBand::BAND_12M, "12m"},
        {HamBand::BAND_10M, "10m"},
        {HamBand::BAND_8M, "8m"},
        {HamBand::BAND_6M, "6m"},
        {HamBand::BAND_5M, "5m"},
        {HamBand::BAND_4M, "4m"},
        {HamBand::BAND_2M, "2m"},
        {HamBand::BAND_1_25M, "1.25m"},
        {HamBand::BAND_70CM, "70cm"},
    }};

    std::string trim_copy(const std::string &value)
    {
        const std::string whitespace = " \t\r\n";
        const std::size_t first = value.find_first_not_of(whitespace);

        if (first == std::string::npos)
        {
            return "";
        }

        const std::size_t last = value.find_last_not_of(whitespace);
        return value.substr(first, last - first + 1);
    }

    BandGPIOConfig make_band_gpio_config(int gpio, bool enabled, bool active_high = false)
    {
        BandGPIOConfig config;
        config.gpio = gpio;
        config.enabled = enabled;
        config.active_high = active_high;
        return config;
    }

    void set_default_band_gpio_config(std::array<BandGPIOConfig, HAM_BAND_COUNT> &band_gpio)
    {
        for (BandGPIOConfig &band_config : band_gpio)
        {
            band_config = make_band_gpio_config(-1, false, false);
        }
    }

    std::string band_gpio_active_high_key(const std::string &band_name)
    {
        return band_name + " Active High";
    }

    bool parse_ini_bool_strict(const std::string &raw_value, const std::string &context)
    {
        const std::string trimmed = trim_copy(raw_value);
        std::string lowered = trimmed;

        std::transform(
            lowered.begin(),
            lowered.end(),
            lowered.begin(),
            [](unsigned char c)
            {
                return static_cast<char>(std::tolower(c));
            });

        if (lowered == "true" || lowered == "t" || lowered == "1" ||
            lowered == "yes" || lowered == "y" || lowered == "on")
        {
            return true;
        }

        if (lowered == "false" || lowered == "f" || lowered == "0" ||
            lowered == "no" || lowered == "n" || lowered == "off")
        {
            return false;
        }

        throw std::runtime_error(
            "Invalid " + context + " value '" + trimmed +
            "'. Expected true or false.");
    }

    int parse_band_gpio_ini_value(const std::string &raw_value, const std::string &band_name)
    {
        const std::string trimmed = trim_copy(raw_value);
        if (trimmed.empty())
        {
            return -1;
        }

        char *end = nullptr;
        long value = std::strtol(trimmed.c_str(), &end, 10);
        if (*end != '\0')
        {
            throw std::runtime_error(
                "Invalid [Band GPIO] value for '" + band_name +
                "': '" + trimmed + "'. Expected an integer GPIO or empty.");
        }

        if (value < -1)
        {
            throw std::runtime_error(
                "Invalid [Band GPIO] value for '" + band_name +
                "': GPIO must be -1, empty, or a non-negative integer.");
        }

        return static_cast<int>(value);
    }

    void patch_band_gpio_from_ini(
        const std::unordered_map<std::string, std::string> &ini_section,
        nlohmann::json &patch)
    {
        const auto retired_22m = ini_section.find("22m");
        const auto retired_22m_active_high = ini_section.find("22m Active High");
        const bool retired_22m_is_disabled =
            retired_22m != ini_section.end() && trim_copy(retired_22m->second).empty() &&
            (retired_22m_active_high == ini_section.end() ||
             !parse_ini_bool_strict(retired_22m_active_high->second,
                 "[Band GPIO] 22m Active High"));
        for (const auto &[key, value] : ini_section)
        {
            if (retired_22m_is_disabled &&
                (key == "22m" || key == "22m Active High"))
            {
                continue;
            }
            bool known_key = false;

            for (const auto &[band, band_name] : kHamBandJsonKeys)
            {
                (void)band;

                if (key == band_name || key == band_gpio_active_high_key(band_name))
                {
                    known_key = true;
                    break;
                }
            }

            if (!known_key)
            {
                throw std::runtime_error(
                    "Unknown key in [Band GPIO]: '" + key + "'.");
            }
        }

        for (const auto &[band, band_name] : kHamBandJsonKeys)
        {
            const auto gpio_it = ini_section.find(band_name);
            const auto active_high_it = ini_section.find(band_gpio_active_high_key(band_name));

            if (gpio_it == ini_section.end() && active_high_it == ini_section.end())
            {
                continue;
            }

            if (gpio_it == ini_section.end())
            {
                throw std::runtime_error(
                    "Missing [Band GPIO] value for '" + std::string(band_name) +
                    "' while '" + band_gpio_active_high_key(band_name) +
                    "' is present.");
            }

            const int gpio = parse_band_gpio_ini_value(gpio_it->second, band_name);
            bool active_high = false;

            if (active_high_it != ini_section.end())
            {
                active_high = parse_ini_bool_strict(
                    active_high_it->second,
                    "[Band GPIO] " + band_gpio_active_high_key(band_name));
            }

            patch["Band GPIO"][band_name] = {
                {"GPIO", gpio},
                {"Enabled", gpio >= 0},
                {"Active High", active_high}};
        }
    }

} // namespace

namespace config_handler_serialization
{
const char *config_serialization_mode_name(ModeType mode) noexcept
{
    return mode_type_to_string(mode);
}

std::string config_serialization_trim(const std::string &value)
{
    return trim_copy(value);
}

int config_serialization_integer(
    const nlohmann::json &source,
    const std::string &context,
    int base)
{
    return parse_integer_config_value(source, context, base);
}

std::string config_serialization_si5351_i2c_address(int address)
{
    return format_si5351_i2c_address(address);
}

int config_serialization_gpio_transmit_pin(int gpio) noexcept
{
    return normalize_gpio_transmit_pin(gpio);
}

const BandJsonKeys &band_json_keys() noexcept
{
    return kHamBandJsonKeys;
}
} // namespace config_handler_serialization

namespace config_handler_deserialization
{
void default_band_gpio_config(
    std::array<BandGPIOConfig, HAM_BAND_COUNT> &band_gpio)
{
    set_default_band_gpio_config(band_gpio);
}
} // namespace config_handler_deserialization

void init_default_config()
{
    // Runtime
    config.transmit = false;
    config.transmit_backend = TransmitBackendKind::GPIO;
    config.simulated_backend_override = false;
    config.enable_on_boot = EnableOnBootBehavior::Never;

    // WSPR
    config.callsign = "NXXX";
    config.grid_square = "ZZ99";
    config.power_dbm = 20;
    config.frequencies = "20m";
    config.wspr_audio_offset_hz = WSPR_AUDIO_OFFSET_HZ;

    // Runtime
    config.ppm = 0.0;
    config.use_offset = true;
    config.use_led = false;
    config.led_pin = 18;
    config.native_selector_enabled = true;
    config.band_selector_profile.clear();
    config.use_amp = false;
    config.amp_pin = -1;
    config.amp_pin_active_high = false;
    config.gpio_tx_pin = kDefaultTransmitGpio;
    config.gpio_power_level = 7;
    config.rp1_gpio_drive_ma = kDefaultRp1GpioDriveMa;
    config.gpio_use_system_clock_frequency_estimate = true;
    config.gpio_use_direct_pps_calibration = false;
    config.gpio_frequency_residual_ppm = 0.0;
    config.gpio_manual_ppm = 0.0;
    config.si5351_ppm = 0.0;
    config.si5351_i2c_bus = kDefaultSi5351I2cBus;
    config.si5351_adapter_identity.clear();
    config.si5351_i2c_address = kDefaultSi5351I2cAddress;
    config.si5351_reference_hz = kDefaultSi5351ReferenceHz;
    config.si5351_reference_source = kDefaultSi5351ReferenceSource;
    config.si5351_crystal_load_capacitance_pf = kDefaultSi5351CrystalLoadCapacitancePf;
    config.si5351_tx_output = kDefaultSi5351TxOutput;
    config.si5351_power_level = 1;
    resolve_backend_specific_config(config);

    config.modulation_dot_seconds = 3.0;
    config.modulation_fsk_offset_hz = 5.0;
    config.cw_intra_element_gap = 1.0;
    config.cw_inter_character_gap = 3.0;
    config.cw_inter_word_gap = 7.0;
    config.dfcw_intra_element_gap = kDefaultDfcwIntraElementGap;
    config.dfcw_inter_character_gap = kDefaultDfcwInterCharacterGap;
    config.dfcw_inter_word_gap = kDefaultDfcwInterWordGap;
    config.cw_fade_shape = "none";
    config.cw_fade_in_ms = 0;
    config.cw_fade_out_ms = 0;
    config.cw_fade_slice_ms = 5;
    config.schedule_start_minute = 0;
    config.schedule_start_second = 5;
    config.schedule_repeat_minutes = 10;

    // Runtime
    config.enable_web = true;
    config.web_port = 31415;
    config.socket_port = 31416;
    config.socket_loopback_only = false;
    config.socket_loopback_family = WebSocketLoopbackFamily::Auto;
    config.use_shutdown = false;
    config.shutdown_pin = 19;

    // Meta
    config.use_ini = true;

    config.wspr.callsign = config.callsign;
    config.wspr.grid_square = config.grid_square;
    config.wspr.power_dbm = config.power_dbm;
    config.wspr.frequencies = config.frequencies;
    config.wspr.frequency_profile = "existing_common";
    config.wspr.audio_offset_hz = WSPR_AUDIO_OFFSET_HZ;
    config.wspr.planner_preference = config.wspr_planner_preference;
    config.qrss = QrssModeConfig{};
    config.fskcw = FskcwModeConfig{};
    config.dfcw = DfcwModeConfig{};

    set_default_band_gpio_config(config.band_gpio);
    publish_test_tone_planning_config(config);
}

double current_wspr_audio_offset_hz() noexcept
{
    return g_published_wspr_audio_offset_hz.load(std::memory_order_acquire);
}

TestTonePlanningConfigSnapshot current_test_tone_planning_config_snapshot()
{
    std::shared_lock<std::shared_mutex> lock(g_test_tone_planning_snapshot_mutex);
    return g_test_tone_planning_snapshot;
}

void resolve_backend_specific_config(ArgParserConfig &config) noexcept
{
    config.tx_pin = config.gpio_tx_pin;
    if (config.transmit_backend == TransmitBackendKind::SI5351)
    {
        config.power_level = config.si5351_power_level;
        config.use_system_clock_frequency_estimate = false;
        config.ppm = config.si5351_ppm;
        return;
    }

    config.power_level = config.transmit_backend == TransmitBackendKind::RP1_GPCLK
        ? config.rp1_gpio_drive_ma
        : config.gpio_power_level;
    config.use_system_clock_frequency_estimate = config.gpio_use_system_clock_frequency_estimate ||
        (config.transmit_backend == TransmitBackendKind::RP1_GPCLK && config.gpio_use_direct_pps_calibration);
    config.ppm = config.gpio_manual_ppm;
}

bool Si5351AddressInventory::contains(int address) const noexcept
{
    return error.empty() &&
        std::find(addresses.begin(), addresses.end(), address) != addresses.end();
}

bool si5351_device_detected(
    int i2c_bus,
    int i2c_address,
    int reference_hz,
    std::string *error_message,
    const std::string &adapter_identity)
{
    if (g_si5351_detection_override.has_value())
    {
        if (!*g_si5351_detection_override && error_message != nullptr)
        {
            *error_message = si5351_detection_unavailable_message();
        }
        return *g_si5351_detection_override;
    }

    const auto inventory = discover_si5351_addresses(i2c_bus, reference_hz, i2c_address, adapter_identity);
    const bool detected = inventory.contains(i2c_address);
    if (!detected && error_message)
        *error_message = si5351_detection_unavailable_message(inventory.error);
    return detected;
}

#if defined(__APPLE__) && defined(WSPRRYPI_SI5351_TRANSPORT)
mcp2221a::Inventory native_si5351_inventory() {
    return si5351_native_inventory_override ? *si5351_native_inventory_override : mcp2221a::discover();
}
void set_native_si5351_inventory_for_test(const mcp2221a::Inventory& inventory) {
    si5351_native_inventory_override = inventory;
}
void clear_native_si5351_inventory_for_test() { si5351_native_inventory_override.reset(); }
#endif

Si5351AddressInventory discover_si5351_addresses(
    int i2c_bus,
    int reference_hz,
    int selected_address,
    const std::string &adapter_identity)
{
    if (g_si5351_address_inventory_override.has_value())
    {
        Si5351AddressInventory result = *g_si5351_address_inventory_override;
        result.checked = true;
        if (result.i2c_bus != i2c_bus)
        {
            result.addresses.clear();
            result.i2c_bus = i2c_bus;
            result.error = "No test Si5351 address inventory is available for I2C bus " +
                std::to_string(i2c_bus) + ".";
        }
        return result;
    }
    if (g_si5351_detection_override.has_value())
    {
        Si5351AddressInventory result;
        result.i2c_bus = i2c_bus;
        result.checked = true;
        if (*g_si5351_detection_override)
        {
            for (int address = 0x60; address <= 0x6F; ++address)
                result.addresses.push_back(address);
        }
        else
        {
            result.error = si5351_detection_unavailable_message();
        }
        return result;
    }

#if defined(__APPLE__) && defined(WSPRRYPI_SI5351_TRANSPORT)
    Si5351AddressInventory native_result;
    native_result.i2c_bus = i2c_bus; // Retained configuration field; unused by HID.
    if (selected_address < 0x60 || selected_address > 0x6F) {
        native_result.error = "An explicit Si5351 address is required for native HID probing.";
        return native_result;
    }
    mcp2221a::Endpoint binding;
    if (!mcp2221a::resolve(native_si5351_inventory(), adapter_identity, binding, native_result.error)) return native_result;
    std::uint32_t path_size = 0;
    _NSGetExecutablePath(nullptr, &path_size);
    std::vector<char> path(path_size);
    if (!path_size || _NSGetExecutablePath(path.data(), &path_size) != 0) {
        native_result.error = "Unable to locate the Si5351 discovery worker."; return native_result;
    }
    const auto reply = si5351_inventory_process::run_for_test(si5351_inventory_command_override.value_or(
        std::vector<std::string>{path.data(), "--internal-si5351-inventory",
        std::to_string(i2c_bus), std::to_string(reference_hz), std::to_string(selected_address), adapter_identity}),
        std::chrono::seconds(2),si5351_inventory_after_spawn_for_test);
    native_result.checked = true; native_result.error = reply.error;
    if (native_result.error.empty()) {
        try {
            const auto body = nlohmann::json::parse(reply.output);
            if (!body.is_object() || body.size() != 3 || !body.at("bus").is_number_integer() || body.at("bus") != i2c_bus ||
                !body.at("error").is_string() || !body.at("addresses").is_array() || body.at("addresses").size() > 1)
                throw std::runtime_error("Invalid native inventory reply");
            native_result.error = body.at("error").get<std::string>();
            if (!body.at("addresses").empty()) {
                const auto& address = body.at("addresses").at(0);
                if (!address.is_number_integer() || address != selected_address) throw std::runtime_error("Unexpected native inventory address");
                if (native_result.error.empty()) native_result.addresses.push_back(selected_address);
            }
        } catch (const std::exception&) { native_result.addresses.clear(); native_result.error = "Invalid native Si5351 discovery reply."; }
    }
    mcp2221a::Endpoint current; std::string error;
    if (!mcp2221a::resolve(native_si5351_inventory(), adapter_identity, current, error) || !(current == binding)) {
        native_result.addresses.clear(); native_result.error = "MCP2221A binding changed during discovery.";
    }
    {
        std::lock_guard lock(si5351_inventory_mutex);
        si5351_inventory_cache = native_result;
        si5351_inventory_reference = reference_hz;
        si5351_inventory_identity = adapter_identity;
        si5351_native_binding = binding;
        si5351_native_address = selected_address;
    }
    return native_result;
#elif defined(_WIN32)
    Si5351AddressInventory unavailable;
    unavailable.i2c_bus=i2c_bus;
    unavailable.error="Local Si5351 transmission is unavailable on this host";
    return unavailable;
#else
    Si5351AddressInventory result;
    if (!adapter_identity.empty() && (selected_address < 0x60 || selected_address > 0x6F)) {
        result.i2c_bus = i2c_bus;
        result.error = "A valid configured Si5351 address is required before probing.";
        return result;
    }
    std::optional<linux_i2c_identity::Adapter> binding;
    if (!adapter_identity.empty()) {
        const auto resolved = linux_i2c_identity::resolve(linux_i2c_identity::discover(), adapter_identity, i2c_bus);
        if (!resolved.error.empty()) { result.error = resolved.error; result.i2c_bus = i2c_bus; return result; }
        i2c_bus = resolved.adapter.bus;
        binding = resolved.adapter;
    }
    result.i2c_bus = i2c_bus;
    const std::string bus_error = si5351_inventory_command_override ? std::string() :
        i2c_bus_inventory::selection_error(i2c_bus_inventory::discover(), i2c_bus);
    if (!bus_error.empty())
    {
        result.error = bus_error;
        return result;
    }

    std::vector<std::string> command{
        "/proc/self/exe", "--internal-si5351-inventory",
        std::to_string(i2c_bus), std::to_string(reference_hz)};
    if (selected_address >= 0) command.push_back(std::to_string(selected_address));
    if (!adapter_identity.empty()) command.push_back(adapter_identity);
    const auto reply = si5351_inventory_process::run_for_test(
        si5351_inventory_command_override.value_or(command),std::chrono::seconds(2),
        si5351_inventory_after_spawn_for_test);
    result.error = reply.error;
    result.checked = true;
    if (result.error.empty())
    {
        try
        {
            const auto body = nlohmann::json::parse(reply.output);
            if (!body.is_object() || body.size() != 3 ||
                !body.at("bus").is_number_integer() || body.at("bus") != i2c_bus ||
                !body.at("error").is_string() ||
                !body.at("addresses").is_array() || body.at("addresses").size() > 16)
                throw std::runtime_error("Invalid inventory reply");
            result.error = body.at("error").get<std::string>();
            for (const auto& address : body.at("addresses"))
            {
                if (!address.is_number_integer() || address < 0x60 || address > 0x6F)
                    throw std::runtime_error("Invalid address");
                const int value = address.get<int>();
                if (value < 0x60 || value > 0x6F ||
                    std::find(result.addresses.begin(), result.addresses.end(), value) != result.addresses.end())
                    throw std::runtime_error("Invalid address");
                result.addresses.push_back(value);
            }
            if (!result.error.empty()) result.addresses.clear();
        }
        catch (const std::exception&)
        {
            result.addresses.clear();
            result.error = "Invalid Si5351 discovery reply.";
        }
    }
    if (binding) {
        const auto current = linux_i2c_identity::resolve(linux_i2c_identity::discover(), adapter_identity, i2c_bus);
        if (!current.error.empty() || !(current.adapter == *binding)) {
            result.addresses.clear(); result.error = "I2C adapter changed during address discovery. Reload and retry.";
        }
    }
    if (selected_address < 0 || !adapter_identity.empty())
    {
        std::lock_guard lock(si5351_inventory_mutex);
        si5351_inventory_cache = result;
        si5351_inventory_reference = reference_hz;
        si5351_inventory_identity = adapter_identity;
        si5351_inventory_binding = binding;
    }

    return result;
#endif
}

Si5351AddressInventory cached_si5351_addresses(int i2c_bus, int reference_hz, const std::string &adapter_identity, [[maybe_unused]] int selected_address)
{
    si5351_inventory_process::reap(); // Nonblocking cleanup only; never launches a probe.
    // Test fixtures model already available inventory, without starting a probe.
    if (g_si5351_address_inventory_override || g_si5351_detection_override)
        return discover_si5351_addresses(i2c_bus, reference_hz, -1, adapter_identity);
#if defined(__APPLE__) && defined(WSPRRYPI_SI5351_TRANSPORT)
    Si5351AddressInventory native_result;
    native_result.i2c_bus = i2c_bus;
    mcp2221a::Endpoint current;
    if (!mcp2221a::resolve(native_si5351_inventory(), adapter_identity, current, native_result.error))
        return native_result;
    std::lock_guard lock(si5351_inventory_mutex);
    if (si5351_inventory_reference == reference_hz && si5351_inventory_identity == adapter_identity &&
        si5351_native_address == selected_address && si5351_native_binding && *si5351_native_binding == current) {
        auto result = si5351_inventory_cache;
        result.i2c_bus = i2c_bus; // Presentation only; HID binding has no Linux bus.
        return result;
    }
    native_result.error = "This adapter and address have not been checked. Check the selected address before saving.";
    return native_result;
#elif defined(_WIN32)
    Si5351AddressInventory unavailable;
    unavailable.i2c_bus=i2c_bus;
    unavailable.error="Local Si5351 transmission is unavailable on this host";
    return unavailable;
#else
    std::optional<linux_i2c_identity::Adapter> current_binding;
    if (!adapter_identity.empty()) {
        const auto resolved = linux_i2c_identity::resolve(linux_i2c_identity::discover(), adapter_identity, i2c_bus);
        if (!resolved.error.empty()) {
            Si5351AddressInventory result;
            result.i2c_bus = i2c_bus; result.error = resolved.error;
            return result;
        }
        i2c_bus = resolved.adapter.bus;
        current_binding = resolved.adapter;
    }
    std::lock_guard lock(si5351_inventory_mutex);
    if (si5351_inventory_cache.i2c_bus == i2c_bus &&
        si5351_inventory_reference == reference_hz && si5351_inventory_identity == adapter_identity &&
        current_binding == si5351_inventory_binding)
        return si5351_inventory_cache;
    Si5351AddressInventory result;
    result.i2c_bus = i2c_bus;
    result.error = "Si5351 addresses have not been checked. Select Si5351 or its I2C bus to check.";
    return result;
#endif
}


void set_si5351_inventory_command_override_for_test(const std::vector<std::string>& command,
    std::function<void()> after_spawn)
{
    si5351_inventory_command_override = command;
    si5351_inventory_after_spawn_for_test = std::move(after_spawn);
}
void clear_si5351_inventory_command_override_for_test()
{
    si5351_inventory_command_override.reset();
    si5351_inventory_after_spawn_for_test = {};
}

void set_si5351_detection_override_for_test(bool detected) noexcept
{
    g_si5351_detection_override = detected;
}

void clear_si5351_detection_override_for_test() noexcept
{
    g_si5351_detection_override.reset();
}

void set_si5351_address_inventory_override_for_test(
    int i2c_bus,
    const std::vector<int> &addresses,
    const std::string &error)
{
    Si5351AddressInventory inventory;
    inventory.i2c_bus = i2c_bus;
    inventory.error = error;
    for (const int address : addresses)
    {
        if (address >= 0x60 && address <= 0x6F &&
            std::find(inventory.addresses.begin(), inventory.addresses.end(), address) ==
                inventory.addresses.end())
        {
            inventory.addresses.push_back(address);
        }
    }
    std::sort(inventory.addresses.begin(), inventory.addresses.end());
    g_si5351_address_inventory_override = std::move(inventory);
}

void clear_si5351_address_inventory_override_for_test() noexcept
{
    g_si5351_address_inventory_override.reset();
}

namespace
{
    nlohmann::json parse_ini_value(const std::string &raw_value)
    {
        const std::string trimmed = trim_copy(raw_value);
        std::string lowered = trimmed;

        std::transform(
            lowered.begin(),
            lowered.end(),
            lowered.begin(),
            [](unsigned char c)
            {
                return static_cast<char>(std::tolower(c));
            });

        if (lowered == "true" || lowered == "false")
        {
            return lowered == "true";
        }

        char *end = nullptr;
        long lval = std::strtol(trimmed.c_str(), &end, 10);
        if (*end == '\0')
        {
            return lval;
        }

        if (lowered.size() > 2 &&
            lowered[0] == '0' &&
            lowered[1] == 'x')
        {
            end = nullptr;
            long hex_lval = std::strtol(trimmed.c_str(), &end, 0);
            if (*end == '\0')
            {
                return hex_lval;
            }
        }

        end = nullptr;
        double dval = std::strtod(trimmed.c_str(), &end);
        if (*end == '\0')
        {
            return dval;
        }

        const bool looks_like_json =
            !trimmed.empty() &&
            ((trimmed.front() == '[' && trimmed.back() == ']') ||
             (trimmed.front() == '{' && trimmed.back() == '}'));

        if (looks_like_json)
        {
            try
            {
                return nlohmann::json::parse(trimmed);
            }
            catch (const std::exception &)
            {
            }
        }

        return trimmed;
    }


    std::string default_json_value_to_string(const nlohmann::json &value)
    {
        if (value.is_string())
        {
            return value.get<std::string>();
        }

        return value.dump();
    }

    bool is_required_tx_key(const std::string &section, const std::string &key)
    {
        return section == "WSPR" &&
               (key == "Call Sign" ||
                key == "Grid Square" ||
                key == "TX Power" ||
                key == "Frequency");
    }

    bool should_warn_if_missing(const std::string &section, const std::string &key)
    {
        return (section == "Operation" &&
                (key == "Mode" ||
                 key == "Transmit" ||
                 key == "Transmit Backend" ||
                 key == "Enable on Boot" ||
                 key == "Use LED" ||
                 key == "LED Pin" ||
                 key == "Use Amp" ||
                 key == "Amp Pin" ||
                 key == "Amp Pin Active High" ||
                 key == "Web Port" ||
                 key == "Socket Port" ||
                 key == "Use Shutdown" ||
                 key == "Shutdown Button")) ||
               (section == "GPIO" &&
                (key == "Transmit Pin" ||
                 key == "Power Level" ||
                 key == "RP1 Drive mA" ||
                 key == "Use System Clock Frequency Estimate" ||
                 key == "Use Direct PPS Calibration" ||
                 key == "Frequency Residual PPM" ||
                 key == "Manual PPM")) ||
               (section == "WSPR" &&
                (key == "Call Sign" ||
                 key == "Grid Square" ||
                 key == "TX Power" ||
                 key == "Frequency" ||
                 key == "Planner Preference" ||
                 key == "Use Random Offset")) ||
               (section == "Calibration" &&
                key == "PPM") ||
               (section == "Si5351" &&
                (key == "I2C Bus" ||
                 key == "I2C Address" ||
                 key == "Reference Frequency" ||
                 key == "Reference Source" ||
                 key == "Crystal Load Capacitance" ||
                 key == "TX Output" ||
                 key == "Power Level")) ||
               (section == "CW" &&
                (key == "Base Frequency" ||
                 key == "Shift Hz" ||
                 key == "Dot Seconds" ||
                 key == "Intra Element Gap" ||
                 key == "Inter Character Gap" ||
                 key == "Inter Word Gap" ||
                 key == "DFCW Intra Element Gap" ||
                 key == "DFCW Inter Character Gap" ||
                 key == "DFCW Inter Word Gap" ||
                 key == "Fade Shape" ||
                 key == "Fade In Ms" ||
                 key == "Fade Out Ms" ||
                 key == "Fade Slice Ms" ||
                 key == "Start Minute" ||
                 key == "Start Second" ||
                 key == "Repeat Minutes"));
    }

    bool ini_has_nonempty_value(
        const std::map<std::string, std::unordered_map<std::string, std::string>> &ini_data,
        const std::string &section,
        const std::string &key)
    {
        const auto section_it = ini_data.find(section);
        if (section_it == ini_data.end())
        {
            return false;
        }

        const auto key_it = section_it->second.find(key);
        return key_it != section_it->second.end() &&
               !trim_copy(key_it->second).empty();
    }

    bool ini_has_effective_value(
        const std::map<std::string, std::unordered_map<std::string, std::string>> &ini_data,
        const std::string &section,
        const std::string &key)
    {
        if (section == "Operation" && key == "Amp Pin")
        {
            const auto section_it = ini_data.find(section);
            return section_it != ini_data.end() &&
                   section_it->second.find(key) != section_it->second.end();
        }

        return ini_has_nonempty_value(ini_data, section, key);
    }

    void collect_ini_warnings(
        const nlohmann::json &defaults,
        const std::map<std::string, std::unordered_map<std::string, std::string>> &ini_data,
        std::vector<std::string> &warnings,
        bool &missing_required_tx_item)
    {
        for (const auto &section_item : defaults.items())
        {
            if (!section_item.value().is_object())
            {
                continue;
            }

            const std::string &section = section_item.key();

            for (const auto &key_item : section_item.value().items())
            {
                const std::string &key = key_item.key();

                if (!should_warn_if_missing(section, key))
                {
                    continue;
                }

                bool missing_or_empty = false;
                missing_or_empty = !ini_has_effective_value(ini_data, section, key);

                if (!missing_or_empty)
                {
                    continue;
                }

                warnings.push_back(
                    section + "." + key +
                    " missing or empty. Using default '" +
                    default_json_value_to_string(key_item.value()) + "'.");

                if (is_required_tx_key(section, key))
                {
                    missing_required_tx_item = true;
                }
            }
        }
    }

    void init_config_json_impl(nlohmann::json &target)
    {
        target["Meta"] = {
            {"Use INI", false},
            {"INI Filename", ""},
            {"Date Time Log", false},
            {"debug_logging", false},
            {"Loop TX", false},
            {"TX Iterations", 0}};
        target["Operation"] = {
            {"Mode", "WSPR"},
            {"Transmit", false},
            {"Transmit Backend", "gpio"},
            {"Enable on Boot", "Never"},
            {"LED Pin", 18},
            {"Use LED", false},
            {"Use Amp", false},
            {"Amp Pin", -1},
            {"Amp Pin Active High", false},
            {"Web Port", 31415},
            {"Socket Port", 31416},
            {"Use Shutdown", false},
            {"Shutdown Button", 19}};
        target["Experimental"] = {
            {"Allow Unqualified Frequency", false},
            {"Allow Non-Amateur Frequency", false}};

        target["GPIO"] = {
            {"Transmit Pin", kDefaultTransmitGpio},
            {"Power Level", 7},
            {"RP1 Drive mA", kDefaultRp1GpioDriveMa},
            {"Use System Clock Frequency Estimate", true},
            {"Use Direct PPS Calibration", false},
            {"Frequency Residual PPM", 0.0},
            {"Manual PPM", 0.0}};

        target["Calibration"] = {
            {"PPM", 0.0}};

        target["Si5351"] = {
            {"I2C Bus", kDefaultSi5351I2cBus},
            {"Adapter Identity", ""},
            {"I2C Address", format_si5351_i2c_address(kDefaultSi5351I2cAddress)},
            {"Reference Frequency", kDefaultSi5351ReferenceHz},
            {"Reference Source", kDefaultSi5351ReferenceSource},
            {"Crystal Load Capacitance", kDefaultSi5351CrystalLoadCapacitancePf},
            {"TX Output", "CLK0"},
            {"Power Level", 1}};

        target["Band GPIO"] = nlohmann::json::object();
        target["WSPR"] = {
            {"Call Sign", "NXXX"},
            {"Grid Square", "ZZ99"},
            {"TX Power", 20},
            {"Frequency", "20m"},
            {"Frequency Profile", "existing_common"},
            {"Band Preferences", nlohmann::json::object()},
            {"Planner Preference", "auto"},
            {"Use Random Offset", true}};
        target["CW"] = {
            {"Message", ""},
            {"Base Frequency", 14096900.0},
            {"Shift Hz", 5.0},
            {"Dot Seconds", 3.0},
            {"Intra Element Gap", 1.0},
            {"Inter Character Gap", 3.0},
            {"Inter Word Gap", 7.0},
            {"DFCW Intra Element Gap", kDefaultDfcwIntraElementGap},
            {"DFCW Inter Character Gap", kDefaultDfcwInterCharacterGap},
            {"DFCW Inter Word Gap", kDefaultDfcwInterWordGap},
            {"Fade Shape", "none"},
            {"Fade In Ms", 0},
            {"Fade Out Ms", 0},
            {"Fade Slice Ms", 5},
            {"Start Minute", 0},
            {"Start Second", 5},
            {"Repeat Minutes", 10}};
        std::array<BandGPIOConfig, HAM_BAND_COUNT> default_band_gpio{};
        set_default_band_gpio_config(default_band_gpio);
        for (const auto &[band, band_name] : kHamBandJsonKeys)
        {
            const BandGPIOConfig &band_config = default_band_gpio[ham_band_index(band)];
            target["Band GPIO"][band_name] = {
                {"GPIO", band_config.gpio},
                {"Enabled", band_config.enabled},
                {"Active High", band_config.active_high}};
        }
    }


    void copy_config(const ArgParserConfig &source, ArgParserConfig &target)
    {
        target.transmit = source.transmit;
        target.enable_on_boot = source.enable_on_boot;
        target.callsign = source.callsign;
        target.grid_square = source.grid_square;
        target.power_dbm = source.power_dbm;
        target.frequencies = source.frequencies;
        target.tx_pin = source.tx_pin;
        target.ppm = source.ppm;
        target.use_system_clock_frequency_estimate = source.use_system_clock_frequency_estimate;
        target.use_offset = source.use_offset;
        target.power_level = source.power_level;
        target.transmit_backend = source.transmit_backend;
        target.simulated_backend_override = source.simulated_backend_override;
        target.gpio_tx_pin = source.gpio_tx_pin;
        target.gpio_power_level = source.gpio_power_level;
        target.rp1_gpio_drive_ma = source.rp1_gpio_drive_ma;
        target.gpio_use_system_clock_frequency_estimate = source.gpio_use_system_clock_frequency_estimate;
        target.gpio_use_direct_pps_calibration = source.gpio_use_direct_pps_calibration;
        target.gpio_frequency_residual_ppm = source.gpio_frequency_residual_ppm;
        target.gpio_manual_ppm = source.gpio_manual_ppm;
        target.si5351_ppm = source.si5351_ppm;
        target.si5351_i2c_bus = source.si5351_i2c_bus;
        target.si5351_adapter_identity = source.si5351_adapter_identity;
        target.si5351_i2c_address = source.si5351_i2c_address;
        target.si5351_reference_hz = source.si5351_reference_hz;
        target.si5351_reference_source = source.si5351_reference_source;
        target.si5351_crystal_load_capacitance_pf = source.si5351_crystal_load_capacitance_pf;
        target.si5351_tx_output = source.si5351_tx_output;
        target.si5351_power_level = source.si5351_power_level;
        target.use_led = source.use_led;
        target.led_pin = source.led_pin;
        target.use_amp = source.use_amp;
        target.amp_pin = source.amp_pin;
        target.amp_pin_active_high = source.amp_pin_active_high;
        target.enable_web = source.enable_web;
        target.web_port = source.web_port;
        target.socket_port = source.socket_port;
        target.socket_loopback_only = source.socket_loopback_only;
        target.socket_loopback_family = source.socket_loopback_family;
        target.use_shutdown = source.use_shutdown;
        target.shutdown_pin = source.shutdown_pin;
        target.use_journald = source.use_journald;
        target.date_time_log = source.date_time_log;
        target.debug_logging = source.debug_logging;
        target.allow_unqualified_frequency = source.allow_unqualified_frequency;
        target.allow_non_amateur_frequency = source.allow_non_amateur_frequency;
        target.rp1_development_confirmation_json =
            source.rp1_development_confirmation_json;
        target.wspr_planner_preference = source.wspr_planner_preference;
        target.loop_tx = source.loop_tx;
        target.tx_iterations.store(source.tx_iterations.load());
        target.wspr_audio_offset_hz = source.wspr_audio_offset_hz;
        target.modulation_dot_seconds = source.modulation_dot_seconds;
        target.modulation_fsk_offset_hz = source.modulation_fsk_offset_hz;
        target.cw_intra_element_gap = source.cw_intra_element_gap;
        target.cw_inter_character_gap = source.cw_inter_character_gap;
        target.cw_inter_word_gap = source.cw_inter_word_gap;
        target.dfcw_intra_element_gap = source.dfcw_intra_element_gap;
        target.dfcw_inter_character_gap = source.dfcw_inter_character_gap;
        target.dfcw_inter_word_gap = source.dfcw_inter_word_gap;
        target.cw_fade_shape = source.cw_fade_shape;
        target.cw_fade_in_ms = source.cw_fade_in_ms;
        target.cw_fade_out_ms = source.cw_fade_out_ms;
        target.cw_fade_slice_ms = source.cw_fade_slice_ms;
        target.schedule_start_minute = source.schedule_start_minute;
        target.schedule_start_second = source.schedule_start_second;
        target.schedule_repeat_minutes = source.schedule_repeat_minutes;
        target.mode = source.mode;
        target.wspr = source.wspr;
        target.qrss = source.qrss;
        target.fskcw = source.fskcw;
        target.dfcw = source.dfcw;
        target.use_ini = source.use_ini;
        target.ini_filename = source.ini_filename;
        target.wspr_dial_freq_set = source.wspr_dial_freq_set;
        target.wspr_frequency_entries = source.wspr_frequency_entries;
        target.frequency_estimate_good = source.frequency_estimate_good;
        target.band_gpio = source.band_gpio;
        target.native_selector_enabled = source.native_selector_enabled;
        target.band_selector_profile = source.band_selector_profile;
    }

    bool migrate_legacy_gpio_keys(
        std::map<std::string, std::unordered_map<std::string, std::string>> &ini_data,
        std::vector<std::string> &warnings)
    {
        auto gpio_it = ini_data.find("GPIO");
        if (gpio_it == ini_data.end())
        {
            return false;
        }

        auto &gpio = gpio_it->second;
        const auto legacy_it = gpio.find("Use NTP");
        if (legacy_it == gpio.end())
        {
            return false;
        }

        const bool legacy_enabled = parse_ini_bool_strict(
            legacy_it->second,
            "GPIO.Use NTP");
        const auto canonical_it =
            gpio.find("Use System Clock Frequency Estimate");

        bool canonical_enabled = legacy_enabled;
        if (canonical_it != gpio.end())
        {
            canonical_enabled = parse_ini_bool_strict(
                canonical_it->second,
                "GPIO.Use System Clock Frequency Estimate");
            if (canonical_enabled != legacy_enabled)
            {
                warnings.push_back(
                    "GPIO.Use NTP conflicts with GPIO.Use System Clock Frequency Estimate; "
                    "the canonical value was retained and the retired key was removed.");
            }
        }
        else
        {
            gpio["Use System Clock Frequency Estimate"] =
                legacy_enabled ? "true" : "false";
        }

        if (gpio.find("Frequency Residual PPM") == gpio.end())
        {
            gpio["Frequency Residual PPM"] = "0.0";
        }

        if (gpio.find("Manual PPM") == gpio.end())
        {
            std::string manual_ppm = "0.0";
            if (!legacy_enabled)
            {
                const auto calibration_it = ini_data.find("Calibration");
                if (calibration_it != ini_data.end())
                {
                    const auto ppm_it = calibration_it->second.find("PPM");
                    if (ppm_it != calibration_it->second.end() &&
                        !trim_copy(ppm_it->second).empty())
                    {
                        manual_ppm = ppm_it->second;
                    }
                }
            }
            gpio["Manual PPM"] = manual_ppm;
        }

        gpio.erase(legacy_it);
        warnings.push_back(
            std::string("Migrated retired GPIO.Use NTP=") +
            (legacy_enabled ? "true" : "false") +
            " to GPIO.Use System Clock Frequency Estimate=" +
            (canonical_enabled ? "true" : "false") +
            "; the retired key will be removed from the persisted configuration.");
        return true;
    }

    std::string profile_mode(std::string mode)
    {
        mode = config_handler_serialization::config_serialization_trim(mode);
        std::transform(mode.begin(), mode.end(), mode.begin(),
                       [](unsigned char c) { return static_cast<char>(std::toupper(c)); });
        return mode;
    }

    // The editable CW section belongs to Last. Restore the destination
    // before merging any explicit web edits for the newly selected mode.
    void restore_cw_profile(nlohmann::json &source, const std::string &requested)
    {
        if (requested != "QRSS" && requested != "FSKCW" && requested != "DFCW")
            return;
        auto &profiles = source.at("CW Profiles");
        const auto last = profiles.at("Last").get<std::string>();
        if (requested == last)
            return;
        profiles[last] = source.at("CW");
        source["CW"] = profiles.at(requested);
        profiles.erase(requested);
        profiles["Last"] = requested;
    }

    void ini_to_json_impl(
        const std::string &filename,
        const std::map<std::string, std::unordered_map<std::string, std::string>> &ini_data,
        nlohmann::json &target,bool normalize_legacy=true)
    {
        nlohmann::json patch;

        if (ini_data.find("Operation") == ini_data.end())
        {
            throw std::runtime_error("Missing [Operation] section.");
        }

        if (!ini_has_nonempty_value(ini_data, "Operation", "Mode"))
        {
            throw std::runtime_error("Missing [Operation] Mode.");
        }

        for (const auto &section_pair : ini_data)
        {
            const std::string &section = section_pair.first;
            const auto &key_values = section_pair.second;

            if (section == "Band GPIO")
            {
                patch_band_gpio_from_ini(key_values, patch);
                continue;
            }

            // Canonical persistent sections only. Unknown sections, including
            // pre-2.x legacy sections, are not imported or treated as fallbacks.
            if (section == "CW Profiles")
            {
                if (key_values.size() != 1 || !key_values.count("Records"))
                    throw std::runtime_error("Invalid CW profile storage.");
                const auto profiles = nlohmann::json::parse(key_values.at("Records"));
                wsprrypi::validate_cw_profiles(profiles);
                target["CW Profiles"] = profiles;
                continue;
            }
            if (section != "Meta" &&
                section != "Operation" &&
                section != "GPIO" &&
                section != "Calibration" &&
                section != "Si5351" &&
                section != "WSPR" &&
                section != "CW" &&
                section != "Experimental")
            {
                continue;
            }

            for (const auto &kv : key_values)
            {
                const std::string &key = kv.first;
                const std::string trimmed = trim_copy(kv.second);

                if (section == "Operation" && key == "Amp Pin" && trimmed.empty())
                {
                    patch["Operation"]["Amp Pin"] = -1;
                    continue;
                }

                if (trimmed.empty())
                {
                    continue;
                }

                if (section == "Meta")
                {
                    if (key == "debug_logging" || key == "Debug Logging")
                    {
                        patch["Meta"]["debug_logging"] = parse_ini_value(trimmed);
                    }
                    else if (key == "Loop TX" || key == "TX Iterations")
                    {
                        patch["Meta"][key] = parse_ini_value(trimmed);
                    }
                    continue;
                }

                if (section == "Si5351" && key == "Adapter Identity")
                {
                    patch[section][key] = trimmed;
                }
                else
                {
                    nlohmann::json value = parse_ini_value(trimmed);
                    if (normalize_legacy && section == "GPIO" && key == "Manual PPM" &&
                        value.is_number() &&
                        std::fpclassify(value.get<double>()) == FP_SUBNORMAL)
                    {
                        llog.logS(WARN,
                            "GPIO.Manual PPM contains an unusably small saved value; using 0.");
                        value = 0.0;
                    }
                    patch[section][key] = std::move(value);
                }
            }
        }

        patch["Meta"]["INI Filename"] = filename;
        patch["Meta"]["Use INI"] = true;
        if (patch.contains("Operation") &&
            patch.at("Operation").is_object() &&
            patch.at("Operation").contains("Amp Pin") &&
            !patch.at("Operation").contains("Use Amp"))
        {
            patch["Operation"]["Use Amp"] =
                parse_integer_config_value(
                    patch.at("Operation").at("Amp Pin"),
                    "Operation.Amp Pin") >= 0;
        }
        target.merge_patch(patch);
        if (ini_data.count("CW Profiles"))
            restore_cw_profile(target, profile_mode(target.at("Operation").at("Mode").get<std::string>()));
    }

    void validate_selector_input(const std::optional<nlohmann::json> &profile,
                                 const nlohmann::json &input, ArgParserConfig &candidate)
    {
        candidate.native_selector_enabled = !profile || profile->at("route") == "native";
        candidate.band_selector_profile = profile ? profile->dump() : "";
        if (profile)
            wsprrypi::pi_selector::check_allocation(*profile,wsprrypi::pi_selector::saved_ptt(input),candidate);
    }

    void validate_saved_onboard_backend(TransmitBackendKind backend)
    {
        if (!transmit_backend_uses_gpio_output(backend)) return;
        const int generation = pi_saved_settings_generation();
        if ((generation == 5 && !pi_settings_use_rp1_gpio()) ||
            (generation >= 1 && generation <= 4 && backend == TransmitBackendKind::RP1_GPCLK))
            throw std::invalid_argument("The selected onboard output is unavailable for this Raspberry Pi and build.");
    }

    bool build_candidate_from_database(
        const std::string &filename,
        const wsprrypi::PersistentConfiguration &saved,
        nlohmann::json &candidate_json,
        ArgParserConfig &candidate_config,
        std::string *error_message,
        nlohmann::json *error_details,
        bool observe_saved_draft)
    {
        try {
            validate_config_ini_input(filename);
            if(saved.role!=wsprrypi::StateRole::Pi)
                throw std::invalid_argument("Controller settings cannot configure a local transmitter");
            init_config_json_impl(candidate_json);
            for(const auto &[section,value]:saved.configuration.items())
                candidate_json[section]=value;
            if (saved.private_settings.cw_profiles)
            {
                candidate_json["CW Profiles"] = *saved.private_settings.cw_profiles;
                restore_cw_profile(candidate_json, profile_mode(candidate_json.at("Operation").at("Mode").get<std::string>()));
            }
            candidate_json["Meta"]["Use INI"]=true; // Internal persisted-source marker; no file projection.
            candidate_json["Meta"]["INI Filename"]=filename;
            candidate_json["Meta"]["debug_logging"]=saved.private_settings.debug_logging;
            candidate_json["Meta"]["Loop TX"]=saved.private_settings.startup_loop_tx;
            candidate_json["Meta"]["TX Iterations"]=saved.private_settings.startup_tx_iterations;
            candidate_json["Experimental"]["Allow Unqualified Frequency"]=saved.private_settings.allow_unqualified_frequency;
            candidate_json["Experimental"]["Allow Non-Amateur Frequency"]=saved.private_settings.allow_non_amateur_frequency;
            if (observe_saved_draft) canonicalize_pi_onboard_backend(candidate_json);
            if(observe_saved_draft&&config_ini_draft_observer) {
                ConfigIniDraftSnapshot draft{filename,config_file_stamp(filename),saved.configuration,{}};
                draft.raw_source=saved.configuration;
                for(const auto &[section,values]:saved.configuration.items())
                    for(const auto &[key,value]:values.items()) {
                        (void)value;
                        draft.present_fields.push_back(section+"."+key);
                    }
                config_ini_draft_observer(draft);
            }
            // Preserve the actual saved draft for Setup, but never adopt or
            // automatically migrate its onboard backend on an unconfirmed Pi.
            if (observe_saved_draft && wsprrypi::board::held())
                throw std::invalid_argument("Confirm this Raspberry Pi in Setup before transmitter startup.");
            config_handler_deserialization::deserialize_json_to_runtime_config(candidate_json,candidate_config);
            validate_saved_onboard_backend(candidate_config.transmit_backend);
            validate_selector_input(saved.private_settings.band_selector,candidate_json,candidate_config);
            candidate_config.enable_web=config.enable_web;
            candidate_config.rp1_development_confirmation_json=config.rp1_development_confirmation_json;
            candidate_config.simulated_backend_override=config.simulated_backend_override;
            if(candidate_config.simulated_backend_override)
                candidate_config.transmit_backend=TransmitBackendKind::SIMULATED;
            std::string error;
            if(!validate_config_candidate(candidate_config,&error,false)) {
                if(error_message)*error_message=error;
                return false;
            }
            nlohmann::json details;
            if(candidate_config.transmit&&!validate_wspr_semantics(candidate_config,&error,&details)) {
                if(error_message)*error_message=error;
                if(error_details)*error_details=details;
                return false;
            }
            config_handler_serialization::serialize_runtime_config_to_json(candidate_config,candidate_json);
            return true;
        } catch(const std::exception &error) {
            if(error_message)*error_message=error.what();
            return false;
        }
    }

    bool build_candidate_from_ini(
        const std::string &filename,
        nlohmann::json &candidate_json,
        ArgParserConfig &candidate_config,
        std::string *error_message,
        nlohmann::json *error_details,
        std::vector<std::string> *warning_messages,bool observe_saved_draft=false)
    {
        try
        {
            if(wsprrypi::application_database_selected()) {
                if(warning_messages)warning_messages->clear();
                return build_candidate_from_database(filename,wsprrypi::database_configuration_input().settings,
                    candidate_json,candidate_config,error_message,error_details,observe_saved_draft);
            }
            const auto draft_stamp=observe_saved_draft&&config_ini_draft_observer&&!iniFile.hasPendingChanges()
                ?config_file_stamp(filename):std::string{};
            init_config_json_impl(candidate_json);

            // External INI edits are observed by the file monitor before this
            // candidate build runs. Refresh the singleton from disk unless the
            // caller intentionally staged in-memory edits that have not yet
            // been persisted.
            if (!iniFile.hasPendingChanges())
            {
                iniFile.load();
            }

            auto ini_data = iniFile.getData();
            if(observe_saved_draft&&config_ini_draft_observer&&!draft_stamp.empty()){
                // Observe saved input before required-section, migration, or
                // semantic validation. A partial/invalid INI must remain an
                // unconfirmed draft, never the parser's initialized defaults.
                ConfigIniDraftSnapshot draft{filename,draft_stamp,nlohmann::json::object(),{}};
                for(const auto &[section,known]:candidate_json.items()){
                    if(!known.is_object()||section=="Meta")continue;
                    const auto saved_section=ini_data.find(section);
                    if(saved_section==ini_data.end())continue;
                    for(const auto &[key,unused]:known.items()){
                        (void)unused;
                        const auto saved=saved_section->second.find(key);
                        const auto polarity=saved_section->second.find(key+" Active High");
                        if(saved==saved_section->second.end()&&
                            (section!="Band GPIO"||polarity==saved_section->second.end()))continue;
                        if(section=="Band GPIO"){
                            auto raw=nlohmann::json::object();
                            if(saved!=saved_section->second.end())raw[key]=saved->second;
                            if(polarity!=saved_section->second.end())raw[key+" Active High"]=polarity->second;
                            draft.raw_source[section][key]=std::move(raw);
                        }else draft.raw_source[section][key]=saved->second;
                        std::map<std::string,std::unordered_map<std::string,std::string>> one_field{
                            {"Operation",{{"Mode","WSPR"}}}};
                        if(saved!=saved_section->second.end())one_field[section][key]=saved->second;
                        if(section=="Band GPIO"&&polarity!=saved_section->second.end())
                            one_field[section][key+" Active High"]=polarity->second;
                        nlohmann::json observed=nlohmann::json::object();
                        try{
                            ini_to_json_impl(filename,one_field,observed,false);
                            if(observed.contains(section)&&observed[section].contains(key)){
                                if(observed[section][key].is_number_float()&&!std::isfinite(observed[section][key].get<double>()))
                                    throw std::runtime_error("Unrepresentable saved number");
                                draft.source[section][key]=observed[section][key];
                            }
                        }catch(...){/* Retain the invalid saved text below. */}
                        if(!draft.source.contains(section)||!draft.source[section].contains(key)){
                            draft.source[section][key]=draft.raw_source[section][key];
                        }
                        draft.present_fields.push_back(section+"."+key);
                    }
                }
                if(config_file_stamp(filename)!=draft_stamp)throw std::runtime_error("Configuration changed during draft parsing");
                config_ini_draft_observer(draft);
            }
            std::vector<std::string> local_warnings;
            bool missing_required_tx_item = false;
            const bool migration_required =
                migrate_legacy_gpio_keys(ini_data, local_warnings);

            collect_ini_warnings(
                candidate_json,
                ini_data,
                local_warnings,
                missing_required_tx_item);

            std::optional<nlohmann::json> selector;
            auto &domain = wsprrypi::pi_selector::domain();
            const bool observed = observe_saved_draft && !iniFile.hasPendingChanges();
            if (const auto it = ini_data.find("Band Selector"); it != ini_data.end()) {
                try {
                    if (it->second.size() != 1 || !it->second.contains("Profile"))
                        throw std::invalid_argument("Expected only Profile in the Band Selector section.");
                    selector = wsprrypi::strict_browser_json(it->second.at("Profile"),8);
                } catch (...) {
                    if (observed) domain.restart.store(true);
                    throw;
                }
                ini_data.erase(it);
            }
            if (observed) {
                std::lock_guard lock(domain.mutex);
                if (domain.booted && domain.active != selector) domain.restart.store(true);
            }
            ini_to_json_impl(filename, ini_data, candidate_json);
            if (observed && wsprrypi::pi_selector::uses_i2c()) {
                std::lock_guard lock(domain.mutex);
                if (wsprrypi::pi_selector::saved_ptt(candidate_json) != domain.ptt) domain.restart.store(true);
            }
            config_handler_deserialization::deserialize_json_to_runtime_config(
                candidate_json, candidate_config);
            validate_selector_input(selector,candidate_json,candidate_config);
            candidate_config.enable_web = config.enable_web;
            candidate_config.rp1_development_confirmation_json =
                config.rp1_development_confirmation_json;
            candidate_config.simulated_backend_override = config.simulated_backend_override;
            if (candidate_config.simulated_backend_override)
                candidate_config.transmit_backend = TransmitBackendKind::SIMULATED;

            if (missing_required_tx_item)
            {
                if (warning_messages != nullptr)
                {
                    *warning_messages = local_warnings;
                    warning_messages->push_back(
                        "Transmission disabled until configuration is repaired.");
                }

                if (error_message != nullptr)
                {
                    *error_message = "Missing or empty required configuration items.";
                }

                return false;
            }

            std::string validation_error;
            if (!validate_config_candidate(candidate_config, &validation_error, false))
            {
                if (error_message != nullptr)
                {
                    *error_message = validation_error;
                }
                return false;
            }

            nlohmann::json semantic_error_details;
            if (candidate_config.transmit &&
                !validate_wspr_semantics(
                    candidate_config,
                    &validation_error,
                    &semantic_error_details))
            {
                if (error_message != nullptr)
                {
                    *error_message = validation_error;
                }
                if (error_details != nullptr)
                {
                    *error_details = semantic_error_details;
                }
                return false;
            }

            if (warning_messages != nullptr)
            {
                *warning_messages = local_warnings;
            }

            if (migration_required)
            {
                candidate_json["Meta"]["Legacy GPIO Migration Required"] = true;
            }

            config_handler_serialization::serialize_runtime_config_to_json(
                candidate_config, candidate_json);
            return true;
        }
        catch (const std::exception &e)
        {
            if (error_message != nullptr)
            {
                *error_message = e.what();
            }
            return false;
        }
    }
} // namespace

void init_config_json()
{
    std::lock_guard update_lock(config_update_mutex());
    init_config_json_impl(jConfig);
}

namespace {
std::map<std::pair<std::string,std::string>,std::string> migration_ini_values(const std::string &bytes){
    if(bytes.size()>wsprrypi::SqliteStateStore::maximum_record_bytes)
        throw std::invalid_argument("Migration input exceeds configuration capacity");
    // Match the owning INI parser's section/key, comment and last-value rules.
    // Value conversion is the same parser used by the original config loader.
    std::istringstream input(bytes);std::string line,section;
    std::map<std::pair<std::string,std::string>,std::string> values;
    while(std::getline(input,line)) {
        const auto text=trim_copy(line);
        if(text.empty()||text.front()==';'||text.front()=='#')continue;
        if(text.front()=='['&&text.back()==']'){
            section=text.substr(1,text.size()-2);
            continue;
        }
        const auto equal=text.find('=');if(equal==std::string::npos)continue;
        const auto key=trim_copy(text.substr(0,equal));
        if(key.empty())continue;
        auto value=text.substr(equal+1);value=value.substr(0,value.find_first_of(";#"));
        values[{section,key}]=trim_copy(value);
    }
    return values;
}
}
std::pair<bool,int> saved_ini_startup_policy(const std::string &bytes)
{
    const auto all=migration_ini_values(bytes);
    std::map<std::string,std::string> values;
    for(const auto *key:{"Loop TX","TX Iterations"})
        if(const auto found=all.find({"Meta",key});found!=all.end())values[key]=found->second;
    bool loop=false;int iterations=0;
    if(values.contains("Loop TX")&&!values.at("Loop TX").empty()) {
        const auto value=parse_ini_value(values.at("Loop TX"));
        if(!value.is_boolean())throw std::invalid_argument("Saved Loop TX must be boolean");
        loop=value.get<bool>();
    }
    if(values.contains("TX Iterations")&&!values.at("TX Iterations").empty()) {
        const auto value=parse_ini_value(values.at("TX Iterations"));
        if(!value.is_number()||!std::isfinite(value.get<double>())||
            value<std::numeric_limits<int>::min()||value>std::numeric_limits<int>::max())
            throw std::invalid_argument("Saved TX Iterations is outside its supported range");
        iterations=value.get<int>();
    }
    return {loop,iterations};
}

wsprrypi::PrivateConfiguration saved_ini_private_configuration(const std::string &bytes,bool native_settings)
{
    const auto values=migration_ini_values(bytes);
    const auto boolean=[&](const std::string &section,const std::string &key) {
        const auto found=values.find({section,key});
        if(found==values.end()||found->second.empty())return false;
        const auto value=parse_ini_value(found->second);
        if(!value.is_boolean())throw std::invalid_argument("Saved private setting must be boolean");
        return value.get<bool>();
    };
    wsprrypi::PrivateConfiguration result;
    if (native_settings) {
        for (const auto &[key, value] : values) {
            if (key.first != "Band Selector") continue;
            if (key.second != "Profile" || value.size() > 16384)
                throw std::invalid_argument("Invalid Band Selector INI field or profile size.");
            result.band_selector = wsprrypi::strict_browser_json(value, 8);
        }
    }
    result.debug_logging=boolean("Meta","debug_logging");
    if(values.contains({"Meta","Debug Logging"})) {
        const auto alias=boolean("Meta","Debug Logging");
        if(values.contains({"Meta","debug_logging"})&&alias!=result.debug_logging)
            throw std::invalid_argument("Saved debug setting has conflicting aliases");
        result.debug_logging=alias;
    }
    if(native_settings){
        result.allow_unqualified_frequency=boolean("Experimental","Allow Unqualified Frequency");
        result.allow_non_amateur_frequency=boolean("Experimental","Allow Non-Amateur Frequency");
    }
    const auto network=parse_privileged_network_ini_mode(bytes);
    if(!network.valid&&!network.missing)throw std::invalid_argument("Saved network safety policy is invalid");
    result.network_safety=network.mode==PrivilegedNetworkMode::enforced?
        wsprrypi::SavedNetworkSafety::Enforced:wsprrypi::SavedNetworkSafety::InsecureDisabled;
    if(native_settings){
        const auto startup=saved_ini_startup_policy(bytes);
        result.startup_loop_tx=startup.first;result.startup_tx_iterations=startup.second;
    }
    return result;
}

nlohmann::json initial_configuration_draft()
{
    std::lock_guard update_lock(config_update_mutex());
    nlohmann::json draft;
    init_config_json_impl(draft);
    return draft;
}

wsprrypi::IniMigrationConfiguration wsprrypi::decode_ini_migration_configuration(const std::string &bytes,StateRole role)
{
    if(role!=StateRole::Pi&&role!=StateRole::Controller)throw StateStorageError(StateStorageError::Code::InvalidInput);
    IniMigrationConfiguration result;result.private_settings=saved_ini_private_configuration(bytes,role==StateRole::Pi);
    const auto values=migration_ini_values(bytes);
    nlohmann::json known;init_config_json_impl(known);
    // Unknown source fields can be reported and retired. A misspelled casing
    // of a supported field must not silently replace its value with a default.
    const auto folded=[](std::string value){
        for(auto &byte:value)if(byte>='A'&&byte<='Z')byte=static_cast<char>(byte-'A'+'a');
        return value;
    };
    const auto casing=role==StateRole::Controller
        ? nlohmann::json{{"Meta",{{"debug_logging",nullptr}}},{"Operation",{{"Web Port",nullptr},{"Socket Port",nullptr}}}}
        : known;
    for(const auto &[field,value]:values){
        (void)value;
        if(field.first=="Meta"&&field.second=="Debug Logging")continue;
        for(const auto &[section,fields]:casing.items()){
            if(folded(section)!=folded(field.first)||!fields.is_object())continue;
            for(const auto &[key,ignored]:fields.items()){
                (void)ignored;
                if(folded(key)==folded(field.second)&&(section!=field.first||key!=field.second)&&!values.contains({section,key}))
                    throw std::invalid_argument("Migration source uses noncanonical setting casing");
            }
        }
    }
    const std::set<std::string> supported_sections{"Operation","GPIO","Calibration","Si5351","WSPR","CW","CW Profiles","Band GPIO","Experimental"};
    std::size_t ignored=0;
    for(const auto &[field,value]:values){
        (void)value;
        const auto &[section,key]=field;
        bool supported=(section=="Security"&&key=="Privileged Network Safety")||
            (section=="Meta"&&(key=="debug_logging"||key=="Debug Logging"));
        if(role==StateRole::Controller)
            supported=supported||(section=="Operation"&&(key=="Web Port"||key=="Socket Port"));
        else{
            supported=supported||(section=="CW Profiles"&&key=="Records")||(section=="Band Selector"&&key=="Profile")||(section=="Meta"&&(key=="Loop TX"||key=="TX Iterations"))||
                (supported_sections.contains(section)&&known.contains(section)&&known.at(section).contains(key))||
                (section=="GPIO"&&key=="Use NTP");
            if(section=="Band GPIO"&&key.ends_with(" Active High"))
                supported=known.at(section).contains(key.substr(0,key.size()-11));
        }
        if(!supported)++ignored;
    }
    if(ignored)result.warnings.push_back("Ignored "+std::to_string(ignored)+
        " source fields outside this role's supported saved settings; original bytes remain in the migration backup.");
    if(role==StateRole::Controller){
        result.private_settings.allow_unqualified_frequency=false;result.private_settings.allow_non_amateur_frequency=false;
        result.private_settings.startup_loop_tx=false;result.private_settings.startup_tx_iterations=0;
        const auto port=[&](const char *key,int fallback){
            const auto found=values.find({"Operation",key});if(found==values.end())return fallback;
            int number{};const auto &text=found->second;const auto parsed=std::from_chars(text.data(),text.data()+text.size(),number);
            if(parsed.ec!=std::errc{}||parsed.ptr!=text.data()+text.size()||number<1024||number>49151)
                throw StateStorageError(StateStorageError::Code::InvalidInput);
            return number;
        };
        result.internal={{"Operation",{{"Web Port",port("Web Port",31415)},{"Socket Port",port("Socket Port",31416)}}}};
    }else{
        std::map<std::string,std::unordered_map<std::string,std::string>> data;
        const std::set<std::string> sections{"Meta","Operation","GPIO","Calibration","Si5351","WSPR","CW","CW Profiles","Band GPIO","Experimental"};
        for(const auto &[field,value]:values)if(sections.contains(field.first))data[field.first][field.second]=value;
        init_config_json_impl(result.internal);
        (void)migrate_legacy_gpio_keys(data,result.warnings);
        ini_to_json_impl("",data,result.internal);
        ArgParserConfig parsed;
        config_handler_deserialization::deserialize_json_to_runtime_config(result.internal,parsed);
        config_handler_serialization::serialize_runtime_config_to_json(parsed,result.internal);
        result.internal["Meta"]["Use INI"]=true;
    }
    // The current closed storage codec excludes unknown fields and observations.
    (void)decode_persistent_configuration(encode_persistent_configuration(result.internal,result.private_settings,role),role);
    return result;
}

void canonicalize_pi_onboard_backend(nlohmann::json &settings)
{
    const auto operation = settings.find("Operation");
    if (operation == settings.end()) return;
    const auto backend = operation->find("Transmit Backend");
    if (backend != operation->end() && *backend == "gpio" && pi_settings_use_rp1_gpio())
        *backend = "rp1-gpclk";
}

nlohmann::json installed_configuration_draft()
{
    return installed_configuration_draft(pi_settings_use_rp1_gpio());
}

nlohmann::json installed_configuration_draft(bool rp1_onboard)
{
    auto draft=initial_configuration_draft();
    if (rp1_onboard) draft["Operation"]["Transmit Backend"]="rp1-gpclk";
    // Installed stock values differ intentionally from direct-CLI defaults.
    draft["CW"]["Message"]="HELLO";
    draft["CW"]["Fade Shape"]="raised_cosine";
    draft["CW"]["Fade In Ms"]=20;draft["CW"]["Fade Out Ms"]=20;
    draft["CW"]["Fade Slice Ms"]=2;
    return draft;
}

bool config_ini_draft_is_current(const ConfigIniDraftSnapshot &draft)
{
    std::lock_guard lock(config_update_mutex());
    return !draft.file_stamp.empty()&&config_file_stamp(draft.filename)==draft.file_stamp;
}
std::string configuration_input_signature(const std::string &path){
    std::lock_guard lock(config_update_mutex());
    if(wsprrypi::application_database_selected()&&path!=wsprrypi::application_configuration_namespace())
        throw std::invalid_argument("Configuration namespace does not match selected application state");
    if(wsprrypi::application_database_selected())return config_file_stamp(path);
    return wsprrypi::PiManagementJournal::read_ini_input(path).signature;
}

void ini_to_json(std::string filename)
{
    std::lock_guard update_lock(config_update_mutex());
    if(wsprrypi::application_database_selected())
        throw std::logic_error("Direct file configuration parsing is unavailable for database state");
    ini_to_json_impl(filename, iniFile.getData(), jConfig);
}

void json_to_config()
{
    std::lock_guard update_lock(config_update_mutex());
    config_handler_deserialization::deserialize_json_to_runtime_config(
        jConfig, config);
    publish_test_tone_planning_config(config);
}

namespace {
std::string config_revision_locked(const nlohmann::json &source = jConfig) {
    auto bytes = source.dump();
    if(wsprrypi::application_database_selected())
        bytes += "\n"+wsprrypi::database_configuration_input().record_revision;
    unsigned char digest[SHA256_DIGEST_LENGTH];
    SHA256(reinterpret_cast<const unsigned char *>(bytes.data()), bytes.size(), digest);
    std::string result = "\"";
    for (unsigned char c : digest) { result += "0123456789abcdef"[c >> 4]; result += "0123456789abcdef"[c & 15]; }
    return result + "\"";
}
}
std::pair<nlohmann::json, std::string> get_public_config_snapshot() {
    std::lock_guard lock(config_update_mutex());
    return {config_handler_serialization::public_config_from_internal_json(jConfig), config_revision_locked()};
}
nlohmann::json get_public_config_json()
{
    std::lock_guard update_lock(config_update_mutex());
    return config_handler_serialization::public_config_from_internal_json(
        jConfig);
}

namespace
{
std::map<std::string, std::unordered_map<std::string, std::string>>
build_persistent_ini_data(const nlohmann::json &source)
{
    std::map<std::string, std::unordered_map<std::string, std::string>> new_data;

    for (const auto &section : source.items())
    {
        const std::string section_name = section.key();

        if (!section.value().is_object())
        {
            continue;
        }

        if (section_name == "CW Profiles")
        {
            wsprrypi::validate_cw_profiles(section.value());
            new_data[section_name]["Records"] = section.value().dump();
            continue;
        }
        if (section_name != "Operation" &&
            section_name != "Meta" &&
            section_name != "GPIO" &&
            section_name != "Calibration" &&
            section_name != "Si5351" &&
            section_name != "WSPR" &&
            section_name != "CW" &&
            section_name != "Experimental" &&
            section_name != "Band GPIO")
        {
            continue;
        }

        if (section_name == "Band GPIO")
        {
            for (const auto &[band, band_name] : kHamBandJsonKeys)
            {
                (void)band;

                if (!section.value().contains(band_name) ||
                    !section.value().at(band_name).is_object())
                {
                    continue;
                }

                const nlohmann::json &band_config = section.value().at(band_name);
                const int gpio = band_config.value("GPIO", -1);
                const bool enabled = band_config.value("Enabled", false);
                const bool active_high = band_config.value("Active High", false);

                new_data[section_name][band_name] =
                    (enabled && gpio >= 0) ? std::to_string(gpio) : "";
                new_data[section_name][band_gpio_active_high_key(band_name)] =
                    active_high ? "true" : "false";
            }

            continue;
        }

        for (const auto &kv : section.value().items())
        {
            const std::string &key = kv.key();
            const bool persist_key =
                (section_name == "Meta" &&
                 key == "debug_logging") ||
                (section_name == "Operation" &&
                 (key == "Mode" ||
                  key == "Transmit" ||
                  key == "Transmit Backend" ||
                  key == "Enable on Boot" ||
                  key == "Use LED" ||
                  key == "LED Pin" ||
                  key == "Use Amp" ||
                  key == "Amp Pin" ||
                  key == "Amp Pin Active High" ||
                  key == "Web Port" ||
                  key == "Socket Port" ||
                  key == "Use Shutdown" ||
                  key == "Shutdown Button")) ||
                (section_name == "GPIO" &&
                 (key == "Transmit Pin" ||
                  key == "Power Level" ||
                  key == "RP1 Drive mA" ||
                  key == "Use System Clock Frequency Estimate" ||
                  key == "Use Direct PPS Calibration" ||
                  key == "Frequency Residual PPM" ||
                  key == "Manual PPM")) ||
                (section_name == "Calibration" &&
                 key == "PPM") ||
                (section_name == "Si5351" &&
                 (key == "Adapter Identity" || key == "I2C Bus" ||
                  key == "I2C Address" ||
                  key == "Reference Frequency" ||
                  key == "Reference Source" ||
                  key == "Crystal Load Capacitance" ||
                  key == "TX Output" ||
                  key == "Power Level")) ||
                (section_name == "WSPR" &&
                 (key == "Call Sign" ||
                  key == "Grid Square" ||
                  key == "TX Power" ||
                  key == "Frequency" ||
                  key == "Frequency Profile" ||
                  key == "Band Preferences" ||
                  key == "Planner Preference" ||
                  key == "Use Random Offset")) ||
                (section_name == "CW" &&
                 (key == "Message" ||
                  key == "Base Frequency" ||
                  key == "Shift Hz" ||
                  key == "Dot Seconds" ||
                  key == "Intra Element Gap" ||
                  key == "Inter Character Gap" ||
                  key == "Inter Word Gap" ||
                  key == "DFCW Intra Element Gap" ||
                  key == "DFCW Inter Character Gap" ||
                  key == "DFCW Inter Word Gap" ||
                  key == "Fade Shape" ||
                  key == "Fade In Ms" ||
                  key == "Fade Out Ms" ||
                  key == "Fade Slice Ms" ||
                  key == "Start Minute" ||
                  key == "Start Second" ||
                  key == "Repeat Minutes")) ||
                (section_name == "Experimental" &&
                 (key == "Allow Unqualified Frequency" ||
                  key == "Allow Non-Amateur Frequency"));

            if (!persist_key)
            {
                continue;
            }

            std::string out_val;

            if (kv.value().is_array() || kv.value().is_object())
            {
                out_val = kv.value().dump();
            }
            else if (kv.value().is_string())
            {
                out_val = kv.value().get<std::string>();
            }
            else if (section_name == "Operation" && key == "Amp Pin")
            {
                const int amp_pin =
                    parse_integer_config_value(kv.value(), "Operation.Amp Pin");
                out_val = amp_pin >= 0 ? std::to_string(amp_pin) : "";
            }
            else
            {
                out_val = kv.value().dump();
            }

            new_data[section_name][key] = out_val;
        }
    }

    return new_data;
}

void persist_config_json(const nlohmann::json &source, const ConfigPersistenceCoordinator &owner = config_persistence_owner)
{
    if(owner&&!explicit_config_persistence){
        bool attempted=false,completed=false;
        owner(source,[&]{
            if(attempted)throw std::logic_error("Configuration persistence already attempted");
            attempted=true;ExplicitConfigPersistence raw;persist_config_json(source);completed=true;
        });
        if(!completed)throw std::logic_error("Configuration persistence was not completed");
        return;
    }
    if(wsprrypi::application_database_selected()) {
        if(!explicit_config_persistence||!config_persistence_owner)
            throw std::logic_error("Saved settings require their durable owner");
        const auto database=wsprrypi::application_database();
        const auto saved=database->record(wsprrypi::StateRecord::Configuration);
        if(!saved.bytes||*saved.bytes!=wsprrypi::database_configuration_after_image(source))
            throw std::runtime_error("Saved settings decision was not committed");
        return;
    }
    if (source.contains("GPIO") && source.at("GPIO").is_object() &&
        source.at("GPIO").contains("Manual PPM") &&
        source.at("GPIO").at("Manual PPM").is_number())
    {
        require_persistable_gpio_manual_ppm(
            source.at("GPIO").at("Manual PPM").get<double>());
    }
    const auto previous_data = iniFile.getData();
    try
    {
        iniFile.setData(build_persistent_ini_data(source));
        iniFile.save();
    }
    catch (...)
    {
        iniFile.setData(previous_data);
        try
        {
            iniFile.load();
        }
        catch (...)
        {
        }
        throw;
    }
}
} // namespace

std::string serialize_config_ini_projection_for_management(const nlohmann::json &source)
{
    if(wsprrypi::application_database_selected())
        return wsprrypi::database_configuration_after_image(source);
    const auto data = build_persistent_ini_data(source);
    for (const auto &[section, values] : data)
        for (const auto &[key, value] : values)
            if (value.find_first_of(std::string("\r\n\0;#", 5)) != std::string::npos ||
                (!value.empty() && (std::isspace(static_cast<unsigned char>(value.front())) ||
                                   std::isspace(static_cast<unsigned char>(value.back())))))
                throw std::invalid_argument("Configuration value cannot round-trip through INI");
    if (source.contains("GPIO") && source.at("GPIO").is_object() &&
        source.at("GPIO").contains("Manual PPM") &&
        source.at("GPIO").at("Manual PPM").is_number())
        require_persistable_gpio_manual_ppm(source.at("GPIO").at("Manual PPM").get<double>());
    return iniFile.serialize_with_data(data);
}

void json_to_ini()
{
    std::lock_guard update_lock(config_update_mutex());
    if (!config.use_ini)
    {
        return;
    }

    persist_config_json(jConfig);
}

namespace {
std::string suppressed_generation;
}

std::string maintenance_suppressed_generation() { return suppressed_generation; }

bool apply_enable_on_boot_startup_policy()
{
    suppressed_generation.clear();
#ifndef _WIN32
    if (std::getenv("WSPRRYPI_UPGRADE_IDLE") != nullptr)
    {
        const bool requested = config.transmit;
        config.transmit = false;
        config_to_json();
        // A repeated inhibited startup must not look like an operator Stop.
        // Only attest a saved on -> off write made here before admission.
        auto db = wsprrypi::application_database();
        std::string source;
        if (db && db->role() == wsprrypi::StateRole::Pi && config.use_ini)
        {
            const auto record = db->record(wsprrypi::StateRecord::ManagedSettings);
            if (record.bytes)
            {
                const auto saved = nlohmann::json::parse(*record.bytes);
                const auto &enabled = saved.at("configuration").at("Operation").at("Transmit");
                if (!requested && enabled == false) return true;
                if (requested && enabled == true)
                    source = saved.at("configuration_generation").get<std::string>();
            }
        }
        json_to_ini();
        suppressed_generation = source;
        return true;
    }
#endif

    switch (config.enable_on_boot)
    {
    case EnableOnBootBehavior::Never:
        llog.logS(
            INFO,
            "Enable on Boot policy: Never.");
        config.transmit = false;
        config_to_json();
        json_to_ini();
        return true;
    case EnableOnBootBehavior::Follow:
        llog.logS(
            INFO,
            "Operation.Enable on Boot policy Follow: leaving Operation.Transmit=",
            config.transmit ? "true" : "false",
            ".");
        return false;
    case EnableOnBootBehavior::Always:
        llog.logS(
            INFO,
            "Operation.Enable on Boot policy Always: setting Operation.Transmit=true for startup.");
        config.transmit = true;
        config_to_json();
        json_to_ini();
        return true;
    }

    return false;
}

bool load_json(
    std::string filename,
    std::string *error_message,
    std::vector<std::string> *warning_messages)
{
    PreparedConfigCandidate candidate;
    prepare_ini_config_candidate(filename, candidate);

    if (!candidate.valid)
    {
        if (error_message != nullptr)
        {
            *error_message = candidate.error_reason;
        }

        if (warning_messages != nullptr)
        {
            *warning_messages = candidate.warnings;
        }

        return false;
    }

    if (warning_messages != nullptr)
    {
        *warning_messages = candidate.warnings;
    }

    commit_config_candidate(candidate);
    return true;
}

void prepare_ini_config_candidate(
    const std::string &filename,
    PreparedConfigCandidate &candidate_out)
{
    std::unique_lock update_lock(config_update_mutex());
    validate_config_ini_input(filename);
    const auto initial_revision = config_revision_locked();
    const auto file_stamp = config_file_stamp(filename);
    candidate_out = PreparedConfigCandidate{};

    if (!build_candidate_from_ini(
            filename,
            candidate_out.normalized_json,
            candidate_out.normalized_config,
            &candidate_out.error_reason,
            &candidate_out.error_details,
            &candidate_out.warnings,true))
    {
        candidate_out.valid = false;
        candidate_out.transmit_enabled = false;
        return;
    }

    update_lock.unlock();
    const bool ready = validate_config_candidate(
        candidate_out.normalized_config, &candidate_out.error_reason);
    update_lock.lock();
    if (!ready || config_revision_locked() != initial_revision ||
        file_stamp != config_file_stamp(filename))
    {
        if (ready) candidate_out.error_reason = "Configuration changed during validation; reload it.";
        candidate_out.valid = false;
        candidate_out.transmit_enabled = false;
        return;
    }
    candidate_out.prepared_revision = initial_revision;

    candidate_out.migration_required =
        candidate_out.normalized_json.contains("Meta") &&
        candidate_out.normalized_json.at("Meta").is_object() &&
        candidate_out.normalized_json.at("Meta").value(
            "Legacy GPIO Migration Required",
            false);
    if (candidate_out.normalized_json.contains("Meta") &&
        candidate_out.normalized_json.at("Meta").is_object())
    {
        candidate_out.normalized_json["Meta"].erase(
            "Legacy GPIO Migration Required");
    }

    candidate_out.valid = true;
    candidate_out.transmit_enabled = candidate_out.normalized_config.transmit;
    candidate_out.preserve_interactive_takeover = !file_stamp.empty() &&
        file_stamp == interactive_enable_file_stamp && file_stamp == config_file_stamp(filename);
}

void commit_config_candidate(const PreparedConfigCandidate &candidate)
{
    std::lock_guard update_lock(config_update_mutex());
    if (!candidate.valid)
    {
        throw std::invalid_argument(
            "Cannot commit an invalid configuration candidate.");
    }

    if (!candidate.prepared_revision.empty() &&
        candidate.prepared_revision != config_revision_locked())
        throw std::runtime_error("revision_conflict");

    if (candidate.migration_required)
    {
        if(wsprrypi::application_database_selected())
            throw std::logic_error("File migration cannot run against database state");
        iniFile.set_raw_passthrough_keys(
            {{"Security", "Privileged Network Safety"}});
        iniFile.set_filename(candidate.normalized_config.ini_filename);
        iniFile.erase_value("GPIO", "Use NTP");
        persist_config_json(candidate.normalized_json);
    }
    if(config_snapshot_validator&&candidate.normalized_config.use_ini)
        config_snapshot_validator(candidate.normalized_json);

    copy_config(candidate.normalized_config, config);
    wsprrypi::pi_configuration_committed(config);
    if (!candidate.preserve_interactive_takeover || !config.transmit)
        pi_config_transmit_committed(config.transmit);
    publish_test_tone_planning_config(config);
    jConfig = candidate.normalized_json;
    refresh_logger_level_from_config();
}

void copy_runtime_config(const ArgParserConfig &source, ArgParserConfig &target)
{
    copy_config(source, target);
    if (&target == &config)
    {
        publish_test_tone_planning_config(config);
    }
}

void dump_json(const nlohmann::json &j, std::string tag)
{
    llog.logS(DEBUG, tag, "JSON Dump: ", j.dump());
}

void patch_all_from_web(const nlohmann::json &j) { (void)patch_all_from_web_revision(j, {}); }

static std::string patch_all_from_web_revision_impl(const nlohmann::json &j, const std::string &expected_revision,
    LocalEnableAction action, bool confirmed,
    const std::string& observed_owner, const std::string& observed_job,
    const ConfigPersistenceCoordinator &coordinator, const std::function<void()> &maintenance_check = {},
    wsprrypi::Rp1GpclkRouteService *route_fixture = nullptr)
{
    std::unique_lock tone_transaction(test_tone_lifecycle_mutex());
    std::unique_lock update_lock(config_update_mutex());
    if (!expected_revision.empty() && expected_revision != config_revision_locked())
        throw std::runtime_error("revision_conflict");
    const auto initial_revision = config_revision_locked();
    if (maintenance_check) maintenance_check();
    const bool interactive = action != LocalEnableAction::Noninteractive;
    const bool writes_enable = j.contains("Operation") && j.at("Operation").is_object() &&
                               j.at("Operation").contains("Transmit");
    const bool retain_interactive_choice = !writes_enable &&
        !interactive_enable_file_stamp.empty() &&
        config_file_stamp(config.ini_filename) == interactive_enable_file_stamp;
    if (interactive && j != nlohmann::json{{"Operation", {{"Transmit", true}}}})
        throw std::runtime_error("Interactive Enable only changes local output enable");
    // Check retired sections on the input, before merge-patch can erase a null.
    config_handler_serialization::validate_configuration_sections(j);
    config_handler_deserialization::validate_drive_settings_patch(j);
    nlohmann::json candidate_json = jConfig;
    const auto previous = profile_mode(jConfig.at("Operation").at("Mode").get<std::string>());
    const auto requested = profile_mode(j.value("Operation", nlohmann::json::object()).value("Mode", previous));
    if (requested != previous && (requested == "WSPR" || requested == "QRSS" ||
                                  requested == "FSKCW" || requested == "DFCW"))
    {
        // CW remains the editable projection of the last modulation. Only the
        // two inactive records live in the private settings owner.
        auto &profiles = candidate_json["CW Profiles"];
        if (profiles.is_null())
        {
            const auto seed = previous == "FSKCW" || previous == "DFCW" ? previous : "QRSS";
            profiles = {{"Last", seed}};
            for (const auto *name : {"QRSS", "FSKCW", "DFCW"})
                if (seed != name) profiles[name] = jConfig.at("CW");
        }
        restore_cw_profile(candidate_json, requested);
    }
    auto candidate_public_json =
        config_handler_serialization::public_config_from_internal_json(candidate_json);
    candidate_public_json.merge_patch(j);

    config_handler_serialization::apply_public_config_to_internal_json(
        candidate_public_json, candidate_json);

    const auto pin = [](const ArgParserConfig &cfg) {
        return cfg.transmit_backend == TransmitBackendKind::RP1_GPCLK &&
               !cfg.simulated_backend_override ? cfg.gpio_tx_pin : 0;
    };
    const int old_pin = pin(config);
    int new_pin = 0;
    ArgParserConfig candidate_config;
    std::string error_message;
    nlohmann::json error_details;

    try
    {
        config_handler_deserialization::deserialize_json_to_runtime_config(
            candidate_json, candidate_config);
        if (wsprrypi::application_database_selected())
            validate_saved_onboard_backend(candidate_config.transmit_backend);
        candidate_config.enable_web = config.enable_web;
        candidate_config.rp1_development_confirmation_json = config.rp1_development_confirmation_json;
        candidate_config.simulated_backend_override = config.simulated_backend_override;
        if (candidate_config.simulated_backend_override)
            candidate_config.transmit_backend = TransmitBackendKind::SIMULATED;
        new_pin = pin(candidate_config);
        if (old_pin != new_pin) candidate_config.transmit = false;
        if (wsprrypi::application_database_selected()) {
            const auto saved = wsprrypi::database_configuration_input().settings;
            auto selector = saved.private_settings.band_selector;
            if (wsprrypi::pi_selector::saved_ptt(candidate_json) != wsprrypi::pi_selector::saved_ptt(saved.configuration)) {
                if (wsprrypi::pi_selector::uses_i2c() || (selector && selector->at("route") == "i2c"))
                    throw std::invalid_argument("Save Amp Control with the local band selector.");
                if (selector) (*selector)["confirmation"] = nullptr;
            }
            validate_selector_input(selector,candidate_json,candidate_config);
        }

        // Validate new selections against fresh host metadata, never client Platform data.
        // An unchanged unavailable bus must not prevent recovery to another backend.
        if (candidate_config.si5351_adapter_identity != config.si5351_adapter_identity ||
            candidate_config.si5351_i2c_bus != config.si5351_i2c_bus ||
            (candidate_config.transmit_backend == TransmitBackendKind::SI5351 &&
             config.transmit_backend != TransmitBackendKind::SI5351))
        {
#if defined(__APPLE__) && defined(WSPRRYPI_SI5351_TRANSPORT)
            mcp2221a::Endpoint endpoint;
            mcp2221a::resolve(native_si5351_inventory(), candidate_config.si5351_adapter_identity, endpoint, error_message);
#elif defined(_WIN32)
            error_message = "Local Si5351 transmission is unavailable on this host";
#else
            error_message = candidate_config.si5351_adapter_identity.empty()
                ? i2c_bus_inventory::selection_error(i2c_bus_inventory::discover(), candidate_config.si5351_i2c_bus)
                : linux_i2c_identity::resolve(linux_i2c_identity::discover(),
                    candidate_config.si5351_adapter_identity, candidate_config.si5351_i2c_bus).error;
#endif
            if (!error_message.empty()) throw std::runtime_error(error_message);
        }

        const bool si5351_selection_changed =
            candidate_config.si5351_adapter_identity != config.si5351_adapter_identity ||
            candidate_config.si5351_i2c_bus != config.si5351_i2c_bus ||
            candidate_config.si5351_i2c_address != config.si5351_i2c_address;
        const bool selecting_si5351 =
            candidate_config.transmit_backend == TransmitBackendKind::SI5351 &&
            config.transmit_backend != TransmitBackendKind::SI5351;
        update_lock.unlock(); // Physical validation must not block config snapshots or local updates.
        tone_transaction.unlock();
        if ((si5351_selection_changed || selecting_si5351) && !selector_owns_i2c_preflight(candidate_config))
        {
            if (candidate_config.si5351_i2c_address < 0x60 ||
                candidate_config.si5351_i2c_address > 0x6F)
            {
                throw std::runtime_error(
                    "Invalid Si5351 I2C address. Expected 0x60 through 0x6F.");
            }
            const auto inventory = discover_si5351_addresses(
                candidate_config.si5351_i2c_bus,
                candidate_config.si5351_reference_hz,
                candidate_config.si5351_adapter_identity.empty() ? -1 : candidate_config.si5351_i2c_address,
                candidate_config.si5351_adapter_identity);
            if (!inventory.error.empty()) throw std::runtime_error(inventory.error);
            if (!inventory.contains(candidate_config.si5351_i2c_address))
            {
                throw std::runtime_error(
                    "No register-compatible Si5351 device was detected at " +
                    config_handler_serialization::config_serialization_si5351_i2c_address(
                        candidate_config.si5351_i2c_address) +
                    " on I2C bus " +
                    std::to_string(candidate_config.si5351_i2c_bus) + ".");
            }
        }

        const bool require_live_backend = !(candidate_config.transmit_backend == TransmitBackendKind::SI5351 &&
            (si5351_selection_changed || selecting_si5351));
        if (!validate_config_candidate(candidate_config, &error_message, require_live_backend))
        {
            throw std::runtime_error(error_message);
        }

        tone_transaction.lock();
        update_lock.lock();
        if (config_revision_locked() != initial_revision)
            throw std::runtime_error("revision_conflict");

        const bool incomplete_disabled_cw = !candidate_config.transmit &&
            candidate_json.at("CW").at("Message") == "";
        if (!incomplete_disabled_cw && (candidate_config.mode == ModeType::QRSS ||
            candidate_config.mode == ModeType::FSKCW ||
            candidate_config.mode == ModeType::DFCW))
        {
            std::chrono::nanoseconds message_duration{};
            if (!compute_non_wspr_message_duration(
                    candidate_config,
                    message_duration,
                    &error_message))
            {
                throw std::runtime_error(error_message);
            }

            const auto repeat_interval =
                std::chrono::duration_cast<std::chrono::nanoseconds>(
                    std::chrono::minutes(
                        candidate_config.schedule_repeat_minutes));
            if (message_duration > repeat_interval)
            {
                validate_non_wspr_repeat_interval_policy(
                    candidate_config,
                    &error_message);
                throw ConfigValidationError(
                    error_message,
                    {
                        {"policy", "cw_duration_repeat_interval"},
                        {"field", "CW.Message"},
                        {"mode",
                         candidate_config.mode == ModeType::QRSS
                             ? "QRSS"
                             : (candidate_config.mode == ModeType::FSKCW
                                    ? "FSKCW"
                                    : "DFCW")},
                        {"message_duration_seconds",
                         std::chrono::duration<double>(message_duration).count()},
                        {"repeat_interval_seconds",
                         std::chrono::duration<double>(repeat_interval).count()},
                    });
            }
        }

        if (candidate_config.transmit &&
            !validate_wspr_semantics(
                candidate_config,
                &error_message,
                &error_details))
        {
            throw ConfigValidationError(error_message, error_details);
        }

        const auto reservation_error = management_configuration_error();
        if (!reservation_error.empty()) throw std::runtime_error(reservation_error);
        config_handler_serialization::serialize_runtime_config_to_json(
            candidate_config, candidate_json);
    }
    catch (const ConfigValidationError &)
    {
        throw;
    }
    catch (const std::exception &e)
    {
        if (std::string(e.what()) == "revision_conflict") throw;
        throw std::runtime_error(
            std::string("Configuration update rejected: ") + e.what());
    }

    // Validation may release the locks. Recheck the scheduler and the live
    // package grant under both locks immediately before owner persistence.
#ifdef WSPRRYPI_FIRMWARE_RESUME_FIXTURE
    extern void pause_before_resume_recheck();
    if (maintenance_check) pause_before_resume_recheck();
#endif
    if (maintenance_check) maintenance_check();

    const wsprrypi::FirmwareMutation mutation(runtime_firmware_busy);
    wsprrypi::FirmwareMutation::check();

    // Publish the candidate only after persistence succeeds.
    const bool managed_enable = interactive && candidate_config.use_ini && bool(config_interactive_enable_owner);
    if (old_pin != new_pin) {
        if (current_test_tone_status().owned)
            throw std::runtime_error("Stop Test Tone before changing the RP1 route.");
        if (!rp1_gpclk_application_idle_state().complete()) {
            // Stop takes the scheduler lock before the settings lock.
            auto stopped = jConfig;
            stopped["Operation"]["Transmit"] = false;
            const auto expected = config_revision_locked(stopped);
            update_lock.unlock();
            stop_transmission_by_user_request(false);
            update_lock.lock();
            if (config_revision_locked() != expected)
                throw std::runtime_error("revision_conflict");
            if (current_test_tone_status().state != "ended" || !transmitter_output_inactive_confirmed())
                throw std::runtime_error("Output shutdown is unconfirmed. The route has not changed.");
        }
    }
    auto persist = [&] {
        auto write = [&] {
            if (candidate_config.use_ini)
                persist_config_json(candidate_json, managed_enable ? config_interactive_enable_owner : config_persistence_owner);
        };
        if (old_pin != new_pin)
        {
            if (!rp1_gpclk_application_idle_state().complete())
                throw std::runtime_error("RP1 route change requires idle output.");
            if (old_pin) set_rp1_route_transaction_inhibited(true);
            auto &client = route_fixture ? *route_fixture : wsprrypi::productionRp1GpclkRouteService();
            client.change(old_pin, new_pin, write);
            set_rp1_route_transaction_inhibited(false);
        }
        else write();
        interactive_enable_file_stamp = (interactive || retain_interactive_choice) && candidate_config.use_ini
            ? config_file_stamp(candidate_config.ini_filename) : std::string{};
    };
    if (interactive)
        wsprrypi::pi_enable_interactive(action == LocalEnableAction::FinishCurrent,
                                           confirmed, persist, observed_owner, observed_job, managed_enable);
    else if (coordinator)
    {
        if (!candidate_config.use_ini)
            throw std::runtime_error("Configuration transaction requires an active INI");
        bool attempted = false, completed = false;
        coordinator(candidate_json, [&] {
            if (attempted) throw std::logic_error("Configuration persistence already attempted");
            attempted = true;
            ExplicitConfigPersistence owned;
            persist();
            completed = true;
        });
        if (!completed) throw std::logic_error("Configuration persistence was not completed");
    }
    else persist();
    // Persist edits during Test Tone, but do not replace its runtime backend,
    // mode, selectors, or reservation. End consumes the deferred INI candidate.
    if (!current_test_tone_status().owned) {
        copy_config(candidate_config, config);
        wsprrypi::pi_configuration_committed(config);
        if (!interactive && (writes_enable || !config.transmit))
            pi_config_transmit_committed(config.transmit);
        publish_test_tone_planning_config(config);
    }
    jConfig = candidate_json;
    refresh_logger_level_from_config();
    const auto revision = config_revision_locked();
    update_lock.unlock(); // set_config takes its own lock before reading config.
    if (!g_patch_all_from_web_runtime_apply_suppressed_for_test)
    {
        notify_saved_configuration_changed();
    }
    return revision;
}

void resume_maintenance_schedule(const std::function<void()> &check)
{
    if (!check) throw std::invalid_argument("Missing maintenance check");
    patch_all_from_web_revision_impl({{"Operation", {{"Transmit", true}}}}, {},
        LocalEnableAction::Noninteractive, false, {}, {}, {}, check);
}

std::string patch_all_from_web_revision(const nlohmann::json &j, const std::string &expected_revision,
    LocalEnableAction action, bool confirmed,
    const std::string &observed_owner, const std::string &observed_job)
{
    return patch_all_from_web_revision_impl(j, expected_revision, action, confirmed,
        observed_owner, observed_job, {});
}

std::string patch_config_with_persistence_coordinator(const nlohmann::json &j,
    const std::string &expected_revision, const ConfigPersistenceCoordinator &coordinator)
{
    if (!coordinator) throw std::invalid_argument("Configuration persistence coordinator required");
    return patch_all_from_web_revision_impl(j, expected_revision, LocalEnableAction::Noninteractive,
        false, {}, {}, coordinator);
}

void patch_route_for_test(const nlohmann::json &j, wsprrypi::Rp1GpclkRouteService &client)
{
    patch_all_from_web_revision_impl(j, {}, LocalEnableAction::Noninteractive, false, {}, {}, {}, {}, &client);
}

void set_patch_all_from_web_runtime_apply_suppressed_for_test(bool suppressed) noexcept
{
    g_patch_all_from_web_runtime_apply_suppressed_for_test = suppressed;
}


PreparedConfigCandidate prepare_saved_recovery_configuration(const wsprrypi::PersistentConfiguration &saved)
{
    std::lock_guard lock(config_update_mutex());
    PreparedConfigCandidate candidate;
    candidate.valid=build_candidate_from_database(config.ini_filename,saved,candidate.normalized_json,
        candidate.normalized_config,&candidate.error_reason,&candidate.error_details,false);
    return candidate;
}

namespace {
PreparedConfigCandidate prepare_ini_after_image(const std::string &filename,const std::string &bytes)
{
    if(wsprrypi::application_database_selected()) {
        PreparedConfigCandidate candidate;
        const auto saved=wsprrypi::decode_persistent_configuration(bytes,wsprrypi::StateRole::Pi);
        candidate.valid=build_candidate_from_database(filename,saved,candidate.normalized_json,
            candidate.normalized_config,&candidate.error_reason,&candidate.error_details,false);
        if(!candidate.valid)
            throw std::runtime_error("Configuration after-image rejected: "+candidate.error_reason);
        return candidate;
    }
#ifdef _WIN32
    throw std::runtime_error("Active configuration requires the SQLite settings owner");
#else
    // The component is a singleton. Use its existing parser on an exclusively
    // created private preparation file while holding the configuration lock;
    // restore the live parser before invoking the durable owner. No live file
    // or runtime setting changes during preparation.
    std::string pattern = filename + ".preview.XXXXXX";
    std::vector<char> path(pattern.begin(), pattern.end());path.push_back('\0');
    const int descriptor = ::mkstemp(path.data());
    if (descriptor < 0) throw std::runtime_error("Cannot prepare stock transaction");
    struct PreparedFile {
        int descriptor;const char *path;
        ~PreparedFile(){::close(descriptor);::unlink(path);}
    } prepared_file{descriptor,path.data()};
    if (::fcntl(descriptor,F_SETFD,FD_CLOEXEC) || ::fchmod(descriptor,0600))
        throw std::runtime_error("Cannot protect stock preparation");
    std::size_t offset=0;
    while(offset<bytes.size()) {
        const auto count=::write(descriptor,bytes.data()+offset,bytes.size()-offset);
        if(count<0&&errno==EINTR)continue;
        if(count<=0)throw std::runtime_error("Cannot write stock preparation");
        offset+=static_cast<std::size_t>(count);
    }
    PreparedConfigCandidate candidate;
    try {
        iniFile.set_filename(path.data());
        candidate.valid=build_candidate_from_ini(filename,candidate.normalized_json,candidate.normalized_config,
            &candidate.error_reason,&candidate.error_details,&candidate.warnings);
        iniFile.set_filename(filename);
    } catch (...) {
        iniFile.set_filename(filename);
        throw;
    }
    if (!candidate.valid) throw std::runtime_error("Configuration after-image rejected: " + candidate.error_reason);
    if (candidate.normalized_json.contains("Meta"))
        candidate.normalized_json["Meta"].erase("Legacy GPIO Migration Required");
    return candidate;
#endif
}
}

void persist_stock_configuration(bool preserve_compatible_values)
{
    std::lock_guard tone_transaction(test_tone_lifecycle_mutex());
    std::lock_guard update_lock(config_update_mutex());
    const bool database_mode=wsprrypi::application_database_selected();
    if (!config_stock_coordinator || !config.use_ini || (!database_mode&&iniFile.hasPendingChanges()))
        throw std::runtime_error("Stock transaction requires a current, settled configuration owner");
    const auto filename = config.ini_filename;
    if(database_mode) {
        validate_config_ini_input(filename);
        const auto database=wsprrypi::application_database();
        if(database->role()!=wsprrypi::StateRole::Pi)
            throw std::runtime_error("Local transmitter reset requires a native settings owner");
        const auto before=wsprrypi::database_configuration_input();
        auto defaults=installed_configuration_draft();
        auto policy=wsprrypi::PrivateConfiguration{};
        if(preserve_compatible_values) {
            defaults=before.settings.configuration;
            policy=before.settings.private_settings;
            canonicalize_pi_onboard_backend(defaults);
        }
        const auto bytes=wsprrypi::encode_persistent_configuration(defaults,policy,wsprrypi::StateRole::Pi);
        const auto candidate=prepare_ini_after_image(filename,bytes);
        if(wsprrypi::database_configuration_input().record_revision!=before.record_revision)
            throw std::runtime_error("revision_conflict");
        auto &domain=wsprrypi::pi_selector::domain();
        const bool changed=before.settings.private_settings.band_selector!=policy.band_selector ||
            (wsprrypi::pi_selector::uses_i2c() && wsprrypi::pi_selector::saved_ptt(before.settings.configuration)!=wsprrypi::pi_selector::saved_ptt(defaults));
        if (changed) {
            std::lock_guard guard(domain.mutex);
            if (domain.output_owned()) throw std::runtime_error("output_busy");
            domain.restart.store(true);
        }
        config_stock_coordinator(candidate.normalized_json,bytes);
        return;
    }
#ifdef _WIN32
    throw std::runtime_error("Active configuration requires the SQLite settings owner");
#else
    const auto inspect = [](const std::string &path) {
        struct stat info{};
        if (::lstat(path.c_str(), &info) || !S_ISREG(info.st_mode) ||
            info.st_uid != geteuid() || info.st_nlink != 1 ||
            (info.st_mode & 0022) || info.st_size < 0 || info.st_size > 1048576)
            throw std::runtime_error("Stock transaction input is unavailable or untrusted");
        return config_file_stamp(path);
    };
    const auto original_stamp = inspect(filename), stock_stamp = inspect(filename + ".stock");
    const auto revision = config_revision_locked();
    const auto bytes = iniFile.serialize_from_stock(get_raw_version_string(), preserve_compatible_values);
    if (bytes.size() > 1048576) throw std::runtime_error("Stock transaction exceeds INI capacity");
    const auto candidate=prepare_ini_after_image(filename,bytes);
    if (inspect(filename)!=original_stamp || inspect(filename+".stock")!=stock_stamp ||
        config_revision_locked()!=revision)
        throw std::runtime_error("Configuration changed during stock validation");
    config_stock_coordinator(candidate.normalized_json,bytes);
    iniFile.set_filename(filename);
#endif
}

void persist_recovery_configuration(const nlohmann::json &configuration,
    const nlohmann::json &preserved_internal)
{
    std::lock_guard tone_transaction(test_tone_lifecycle_mutex());
    std::lock_guard update_lock(config_update_mutex());
    if(!config_stock_coordinator||!config.use_ini||
        (!wsprrypi::application_database_selected()&&iniFile.hasPendingChanges()))
        throw std::runtime_error("Recovery requires a settled configuration owner");
    auto internal=jConfig;
    // Experimental settings are excluded from the public candidate and remain
    // server-owned. Preserve actual saved input rather than a rendered default.
    if(preserved_internal.is_object()&&preserved_internal.contains("Experimental"))
        internal["Experimental"]=preserved_internal["Experimental"];
    config_handler_serialization::apply_public_config_to_internal_json(configuration,internal);
    internal["Meta"]["Use INI"]=true;internal["Meta"]["INI Filename"]=config.ini_filename;
    const auto bytes=serialize_config_ini_projection_for_management(internal);
    if(bytes.size()>1048576)throw std::runtime_error("Recovery after-image exceeds INI capacity");
    const auto candidate=prepare_ini_after_image(config.ini_filename,bytes);
    if (wsprrypi::board::held()) {
        const auto &settings=candidate.normalized_config;
        const auto &operation=configuration.at("Operation");
        const auto backend=operation.at("Transmit Backend").get<std::string>();
        if (settings.transmit || operation.at("Transmit")!=false || operation.at("Enable on Boot")!="Never")
            throw std::invalid_argument("Board confirmation requires transmission off.");
        bool present=transmit_backend_is_compiled(settings.transmit_backend);
        if (present && backend=="si5351")
            present=discover_si5351_addresses(settings.si5351_i2c_bus,settings.si5351_reference_hz,
                settings.si5351_i2c_address,settings.si5351_adapter_identity).contains(settings.si5351_i2c_address);
        if (present && backend=="rp1-gpclk")
            present=wsprrypi::board::provider_present();
        if (!wsprrypi::board::compatible(pi_saved_settings_generation(),backend,settings.gpio_tx_pin,present))
            throw std::invalid_argument("The selected transmitter is unavailable on this Raspberry Pi.");
    }
    // The transaction owner compares the normalized complete candidate to the
    // authorized request and checks its fixed-file recovery precondition.
    config_stock_coordinator(candidate.normalized_json,bytes);
}

bool persist_owned_network_safety_ini(const std::string &path,const std::string &before,const std::string &after)
{
    std::lock_guard tone(test_tone_lifecycle_mutex());
    std::lock_guard lock(config_update_mutex());
    if(wsprrypi::application_database_selected())
        throw std::logic_error("File configuration writes are unavailable for database state");
    if(!config_persistence_owner)return false;
    if(!config_private_coordinator||!config.use_ini||path!=config.ini_filename||iniFile.hasPendingChanges()||
        before.size()>1048576||after.size()>1048576)
        throw std::runtime_error("Private configuration requires its managed owner");
    const auto value=read_privileged_network_ini_value(after);
    const auto canonical_before=render_privileged_network_ini(before,"enforced");
    if(!parse_privileged_network_mode(value).valid||!canonical_before||
        canonical_before!=render_privileged_network_ini(after,"enforced"))
        throw std::runtime_error("Private configuration changes only network safety");
    const auto candidate=prepare_ini_after_image(path,after);
    config_private_coordinator(candidate.normalized_json,before,after);
    // Refresh raw passthrough layout without applying runtime configuration.
    // Subsequent ordinary saves must preserve the newly committed private value.
    iniFile.set_filename(path);
    return true;
}

std::string persist_owned_network_safety_setting(const std::string &expected_revision,bool insecure_disabled)
{
    std::lock_guard tone(test_tone_lifecycle_mutex());
    std::lock_guard lock(config_update_mutex());
    if(!wsprrypi::application_database_selected()||!config_private_coordinator||!config.use_ini||
        config.ini_filename!=wsprrypi::application_configuration_namespace())
        throw std::runtime_error("Private settings require their durable owner");
    validate_config_ini_input(config.ini_filename);
    const auto database=wsprrypi::application_database();
    const auto saved=database->record(wsprrypi::StateRecord::Configuration);
    if(!saved.bytes||!saved.record_revision||*saved.record_revision!=expected_revision)
        throw std::runtime_error("revision_conflict");
    auto settings=wsprrypi::decode_persistent_configuration(*saved.bytes,wsprrypi::StateRole::Pi);
    settings.private_settings.network_safety=insecure_disabled?wsprrypi::SavedNetworkSafety::InsecureDisabled:
        wsprrypi::SavedNetworkSafety::Enforced;
    const auto after=wsprrypi::encode_persistent_configuration(settings.configuration,settings.private_settings,settings.role);
    const auto candidate=prepare_ini_after_image(config.ini_filename,after);
    const wsprrypi::FirmwareMutation mutation(runtime_firmware_busy);
    wsprrypi::FirmwareMutation::check();
    config_private_coordinator(candidate.normalized_json,*saved.bytes,after);
    const auto committed=database->record(wsprrypi::StateRecord::Configuration);
    if(committed.bytes!=after||!committed.record_revision||
        (after!=*saved.bytes&&*committed.record_revision==expected_revision))
        throw std::runtime_error("Private settings decision was not committed");
    return *committed.record_revision;
}

nlohmann::json local_band_selector_settings()
{
    using namespace wsprrypi;
    std::lock_guard tone(test_tone_lifecycle_mutex());
    std::lock_guard lock(config_update_mutex());
    if (!application_database_selected() || application_database()->role() != StateRole::Pi)
        throw std::runtime_error("The local Pi configuration is unavailable.");
    const auto record = application_database()->record(StateRecord::Configuration);
    if (!record.bytes || !record.record_revision) throw std::runtime_error("Local settings are unavailable.");
    const auto saved = decode_persistent_configuration(*record.bytes, StateRole::Pi);
    auto profile = saved.private_settings.band_selector.value_or(pi_selector::draft());
    if (!saved.private_settings.band_selector) profile["route"] = "native";
    auto &domain = pi_selector::domain();
    const auto tone_status = current_test_tone_status();
    const bool enabled = config.transmit || saved.configuration.at("Operation").at("Transmit") != false;
    std::string blocked;
    bool unconfirmed = false;
    {
        std::lock_guard guard(domain.mutex);
        if (enabled) blocked = "Disable transmissions to edit band selection.";
        else if (local_restore_output_held()) blocked = "Finish recovery before editing band selection.";
        else if (restore_maintenance_active()) blocked = "Wait for restore maintenance to finish before editing band selection.";
        else if (domain.restart.load()) blocked = "Restart WsprryPi to resolve the existing output hold.";
        else if (!domain.rf_quiesced.load()) unconfirmed = true;
        else if (tone_status.owned && tone_status.state == "active")
            blocked = "Stop Test Tone to edit band selection.";
        else if (tone_status.state == "unknown")
            blocked = "Test Tone output is unconfirmed. Check the controller log before retrying.";
        else if (!config_selector_coordinator || !domain.transmitter_idle || !domain.transmitter_idle() || domain.output_owned() ||
                 tone_status.owned || exiting_wspr.load())
            blocked = "Wait for local output and cleanup to finish.";
    }
    if (unconfirmed) {
        const auto backend = saved.configuration.at("Operation").value("Transmit Backend", "");
        if (operator_exposes_rp1_gpio() && (backend == "gpio" || backend == "rp1-gpclk")) {
            const int pin = saved.configuration.at("GPIO").value("Transmit Pin", 0);
            blocked = rp1_display_error(pin, platform_supports_gpio_clock_transmission(),
                                        rp1_route_transaction_inhibited_state());
        }
        if (blocked.empty())
            blocked = "RF output inactivity is unconfirmed. Check the controller log for startup or output errors.";
    }
    return {{"edit_blocked",blocked},{"revision", *record.record_revision}, {"band_selector", profile},
            {"ptt", pi_selector::saved_ptt(saved.configuration)}, {"status", pi_selector::selector_status()}};
}

std::string persist_owned_band_selector(const nlohmann::json &request)
{
    using namespace wsprrypi;
    pi_selector::fields(request, {"expected_revision","band_selector","ptt"});
    const auto &profile = request.at("band_selector");
    const auto &ptt = request.at("ptt");
    (void)pi_selector::confirmation_for(profile, ptt);
    (void)pi_selector::decode(profile, ptt);
    std::lock_guard tone(test_tone_lifecycle_mutex());
    std::lock_guard lock(config_update_mutex());
    if (!application_database_selected() || !config_selector_coordinator || !config.use_ini ||
        config.ini_filename != application_configuration_namespace())
        throw std::runtime_error("The local Pi settings owner is unavailable.");
    const auto tone_status = current_test_tone_status();
    if (exiting_wspr.load() || tone_status.owned || tone_status.state == "unknown")
        throw std::runtime_error("output_busy");
    validate_config_ini_input(config.ini_filename);
    const auto db = application_database();
    const auto record = db->record(StateRecord::Configuration);
    if (!record.bytes || !record.record_revision || request.at("expected_revision") != *record.record_revision)
        throw std::runtime_error("revision_conflict");
    auto saved = decode_persistent_configuration(*record.bytes, StateRole::Pi);
    const auto previous_ptt = pi_selector::saved_ptt(saved.configuration);
    const auto previous_profile = saved.private_settings.band_selector;
    saved.configuration["Operation"]["Use Amp"] = ptt.at("enabled");
    saved.configuration["Operation"]["Amp Pin"] = ptt.at("pin");
    saved.configuration["Operation"]["Amp Pin Active High"] = ptt.at("active_high");
    saved.private_settings.band_selector = profile;
    const auto after = encode_persistent_configuration(saved.configuration, saved.private_settings, StateRole::Pi);
    const auto candidate = prepare_ini_after_image(config.ini_filename, after);
    const bool ptt_bound = pi_selector::uses_i2c() || profile.at("route") == "i2c" ||
        (previous_profile && previous_profile->at("route") == "i2c");
    if (!ptt_bound && ptt != previous_ptt)
        throw std::invalid_argument("Use Pi Controls to change Amp Control on the native or manual route.");
    const wsprrypi::FirmwareMutation mutation(runtime_firmware_busy);
    wsprrypi::FirmwareMutation::check();
    config_selector_coordinator(candidate.normalized_json, *record.bytes, after);
    const auto committed = db->record(StateRecord::Configuration);
    if (committed.bytes != after || !committed.record_revision)
        throw std::runtime_error("Band selector save could not be confirmed. Check saved settings.");
    return *committed.record_revision;
}

std::string persist_owned_advanced_settings(const std::string &expected,const nlohmann::json &changes){
    using namespace wsprrypi;
    std::lock_guard tone(test_tone_lifecycle_mutex());
    std::lock_guard lock(config_update_mutex());
    if(!application_database_selected()||!config_advanced_coordinator||!config.use_ini||
        config.ini_filename!=application_configuration_namespace())
        throw LocalCommandRefused(LocalRefusal::StorageUnavailable);
    if(exiting_wspr.load())throw LocalCommandRefused(LocalRefusal::Busy);
    if(pi_managed_host_selected()){
        const auto state=pi_managed_host_state();
        if(state==PiHostReadiness::Starting)throw LocalCommandRefused(LocalRefusal::Busy);
        if(state==PiHostReadiness::StorageRecovery)throw LocalCommandRefused(LocalRefusal::StorageUnavailable);
    }
    const auto database=application_database();
    StateRecordSnapshot record;
    try{validate_config_ini_input(config.ini_filename);record=database->record(StateRecord::Configuration);}
    catch(...){throw LocalCommandRefused(LocalRefusal::StorageUnavailable);}
    if(!record.bytes||!record.record_revision)throw LocalCommandRefused(LocalRefusal::StorageUnavailable);
    if(*record.record_revision!=expected)throw LocalCommandRefused(LocalRefusal::RevisionConflict);
    const auto before=decode_persistent_configuration(*record.bytes,StateRole::Pi);
    const auto proposed=apply_advanced_changes(before,changes);
    const auto after=encode_persistent_configuration(proposed.configuration,proposed.private_settings,StateRole::Pi);
    PreparedConfigCandidate prepared;
    try{prepared=prepare_ini_after_image(config.ini_filename,after);}
    catch(...){throw LocalCommandRefused(LocalRefusal::InvalidRequest);}
    if(current_test_tone_status().owned)throw LocalCommandRefused(LocalRefusal::Busy);
    const bool active=!pi_managed_host_held();
    const wsprrypi::FirmwareMutation mutation(runtime_firmware_busy);
    wsprrypi::FirmwareMutation::check();
    config_advanced_coordinator(prepared.normalized_json,*record.bytes,after);
    const auto committed=database->record(StateRecord::Configuration);
    if(committed.bytes!=after||!committed.record_revision)throw std::runtime_error("Advanced settings decision was not confirmed");
    if(after!=*record.bytes&&active){
        // Publish only these explicit edits. Retain process overrides for
        // untouched private fields and all live startup/iteration counters.
        for(const auto &[name,value]:changes.items()){
            const auto &field=*advanced_field(name);
            jConfig[field.section][field.key]=value;
            if(name=="Meta.debug_logging")config.debug_logging=value.get<bool>();
            else if(name=="Operation.Web Port")config.web_port=value.get<int>();
            else if(name=="Operation.Socket Port")config.socket_port=value.get<std::uint16_t>();
            else if(name=="Experimental.Allow Unqualified Frequency")config.allow_unqualified_frequency=value.get<bool>();
            else if(name=="Experimental.Allow Non-Amateur Frequency")config.allow_non_amateur_frequency=value.get<bool>();
            else if(name=="Si5351.TX Output")config.si5351_tx_output=value.get<std::string>().back()-'0';
            else if(name=="CW.Fade Shape")config.cw_fade_shape=value.get<std::string>();
            else if(name=="CW.Fade In Ms")config.cw_fade_in_ms=value.get<int>();
            else if(name=="CW.Fade Out Ms")config.cw_fade_out_ms=value.get<int>();
            else if(name=="CW.Fade Slice Ms")config.cw_fade_slice_ms=value.get<int>();
        }
        ini_reload_generation.fetch_add(1,std::memory_order_release);
        pi_configuration_committed(config);
        publish_test_tone_planning_config(config);
        refresh_logger_level_from_config();
    }else if(after!=*record.bytes){
        if(const auto host=pi_managed_host())host->signal_saved_configuration();
    }
    return *committed.record_revision;
}

bool persist_owned_transmit_disabled(const ConfigPersistenceCoordinator &reserved_owner)
{
    std::lock_guard tone(test_tone_lifecycle_mutex());
    std::lock_guard lock(config_update_mutex());
    if(!config_persistence_owner){
        if(reserved_owner)throw std::runtime_error("Managed Stop owner unavailable");
        return false;
    }
    if(!config.use_ini||(!wsprrypi::application_database_selected()&&iniFile.hasPendingChanges()))
        throw std::runtime_error("Managed Stop requires an unchanged saved input");
    validate_config_ini_input(config.ini_filename);
    // Validate the actual saved input, not jConfig: Stop can restore a
    // temporary Test Tone mode, and unrelated runtime edits are not saves.
    const auto before=wsprrypi::application_database_selected()
        ?wsprrypi::application_database()->record(wsprrypi::StateRecord::Configuration).bytes.value()
        :wsprrypi::PiManagementJournal::read_ini_input(config.ini_filename).bytes;
    auto saved=prepare_ini_after_image(config.ini_filename,before);
    saved.normalized_json["Operation"]["Transmit"]=false;
    const auto after=serialize_config_ini_projection_for_management(saved.normalized_json);
    const auto candidate=prepare_ini_after_image(config.ini_filename,after);
    if(config_handler_serialization::saved_configuration_from_internal_json(candidate.normalized_json)!=
        config_handler_serialization::saved_configuration_from_internal_json(saved.normalized_json))
        throw std::runtime_error("Managed Stop changed unrelated saved settings");
    bool attempted=false,completed=false;
    const auto &owner=reserved_owner?reserved_owner:config_persistence_owner;
    owner(candidate.normalized_json,[&]{
        if(attempted)throw std::logic_error("Managed Stop persistence already attempted");
        attempted=true;
        ExplicitConfigPersistence raw;
        persist_config_json(candidate.normalized_json);completed=true;
    });
    if(!completed)throw std::logic_error("Managed Stop persistence was not completed");
    return true;
}

void repair_from_web(bool attempt_repair)
{
    const wsprrypi::FirmwareMutation mutation(runtime_firmware_busy);
    std::lock_guard tone_transaction(test_tone_lifecycle_mutex());
    const std::string filename = config.ini_filename;

    wsprrypi::FirmwareMutation::check();
    if (config_stock_coordinator)
    {
        persist_stock_configuration(attempt_repair);
    }
    else if (attempt_repair)
    {
        iniFile.repair_from_stock(get_raw_version_string());
    }
    else
    {
        iniFile.reset_to_stock(get_raw_version_string());
    }

    if (current_test_tone_status().owned) {
        // Keep the running tone's backend/mode/selector snapshot until End.
        // The saved-setting notification and scheduler reconcile the repair.
        ini_reload_pending.store(true, std::memory_order_release);
        llog.logS(INFO, "Configuration repair saved; runtime reload deferred until Test Tone ends.");
        return;
    }

    std::string load_error;
    std::vector<std::string> warning_messages;
    if (!load_json(filename, &load_error, &warning_messages))
    {
        for (const auto &warning_message : warning_messages)
        {
            llog.logS(WARN, warning_message);
        }

        llog.logS(
            ERROR,
            "Failed to reload repaired configuration; previous configuration remains loaded: ",
            load_error);
        return;
    }

    for (const auto &warning_message : warning_messages)
    {
        llog.logS(WARN, warning_message);
    }

    if (attempt_repair)
    {
        llog.logS(INFO, "Configuration file repaired from stock.");
    }
    else
    {
        llog.logS(INFO, "Configuration file restored from stock.");
    }

    send_ws_message("configuration", "reload");
}
