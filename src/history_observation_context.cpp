// SPDX-License-Identifier: MIT
#include "history_observation_context.hpp"

#include "solar_policy.hpp"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <ranges>

namespace wsprrypi::history {
namespace {
template <typename T>
Field<T> known(T value) noexcept
{
    return {value};
}

template <typename T>
Field<T> unavailable(Unavailable reason) noexcept
{
    return {{}, reason};
}

template <std::size_t Size>
Field<Text<Size>> text(std::string_view value) noexcept
{
    if (value.empty())
        return {};
    if (value.size() > Size)
        return unavailable<Text<Size>>(Unavailable::OutOfRange);
    Text<Size> result;
    std::copy(value.begin(), value.end(), result.bytes.begin());
    result.length = static_cast<std::uint8_t>(value.size());
    return known(result);
}

bool alpha(char ch) noexcept { return ch >= 'A' && ch <= 'Z'; }
bool digit(char ch) noexcept { return ch >= '0' && ch <= '9'; }

Field<Text<17>> callsign(std::string_view value) noexcept
{
    if (value.empty())
        return {};
    auto body = value;
    if (body.size() >= 2 && body.front() == '<' && body.back() == '>')
        body = body.substr(1, body.size() - 2);
    if (body.empty() || body.size() > 15 || !std::ranges::all_of(body, [](char ch) {
            return alpha(ch) || digit(ch) || ch == '/';
        }))
        return unavailable<Text<17>>(Unavailable::OutOfRange);
    return text<17>(value);
}

Field<Text<6>> locator(std::string_view value) noexcept
{
    if (value.empty())
        return {};
    if ((value.size() != 4 && value.size() != 6) ||
        !alpha(value[0]) || !alpha(value[1]) || !digit(value[2]) || !digit(value[3]) ||
        (value.size() == 6 && (!alpha(value[4]) || !alpha(value[5]))))
        return unavailable<Text<6>>(Unavailable::OutOfRange);
    return text<6>(value);
}

Field<std::uint64_t> frequency(double hz) noexcept
{
    if (const auto value = solar_frequency_nhz(hz))
        return known(*value);
    return unavailable<std::uint64_t>(Unavailable::OutOfRange);
}

Field<WsprContext> wspr_context(const ::TransmissionRequest &request, FramePlan frame) noexcept
{
    const auto &payload = request.payload;
    WsprContext result;
    if (payload.plan_type == "Type1Single") result.plan = WsprPlan::Type1;
    else if (payload.plan_type == "Type2Single") result.plan = WsprPlan::Type2;
    else if (payload.plan_type == "Type3Single") result.plan = WsprPlan::Type3;
    else if (payload.plan_type == "Type2Type3Paired") result.plan = WsprPlan::Paired;
    else return {};

    result.callsign = callsign(payload.callsign_normalized);
    result.locator = locator(payload.locator_normalized);
    result.frame_callsign = callsign(payload.frame_callsign);
    const bool compound_type2 = result.plan == WsprPlan::Type2 ||
                                 (result.plan == WsprPlan::Paired && frame.index == 1);
    result.frame_locator = compound_type2
        ? unavailable<Text<6>>(Unavailable::NotEncoded) : locator(payload.frame_locator);
    const bool type3 = result.plan == WsprPlan::Type3 ||
                       (result.plan == WsprPlan::Paired && frame.index == 2);
    if (!compound_type2) result.alternate_call.reason = Unavailable::NotApplicable;
    if (!type3) result.call_hash.reason = Unavailable::NotApplicable;
    // The scheduler commits a single prepared frame for each accepted slot.
    if (payload.frames.size() == 1 && payload.frames.front().payload50)
    {
        const auto &encoded = payload.frames.front();
        result.payload50 = known(*encoded.payload50);
        if (compound_type2)
            result.alternate_call = encoded.alternate_call.empty()
                ? unavailable<Text<17>>(Unavailable::NotApplicable) : callsign(encoded.alternate_call);
        if (type3)
            result.call_hash = known(static_cast<std::uint16_t>((*encoded.payload50 >> 7) & 0x7fff));
    }
    constexpr std::array powers{0, 3, 7, 10, 13, 17, 20, 23, 27, 30,
                                33, 37, 40, 43, 47, 50, 53, 57, 60};
    int advertised = payload.power_dbm;
    if (result.payload50.value) {
        const int field = *result.payload50.value & 127;
        if (type3)
            advertised = 63 - field;
        else if (compound_type2)
            advertised = std::ranges::find(powers, field - 65) != powers.end() ? field - 65 : field - 66;
        else
            advertised = field - 64;
    }
    result.advertised_dbm = std::ranges::find(powers, advertised) != powers.end()
        ? known(advertised) : unavailable<int>(Unavailable::OutOfRange);
    result.dial_nhz = frequency(request.dial_frequency_hz);
    if (std::isfinite(request.applied_offset_hz) && std::abs(request.applied_offset_hz) <= 80.0)
        result.placement_nhz = known(static_cast<std::int64_t>(
            std::llround(request.applied_offset_hz * 1'000'000'000.0)));
    else
        result.placement_nhz = unavailable<std::int64_t>(Unavailable::OutOfRange);
    return known(result);
}

Field<std::uint64_t> utc_seconds(std::string_view text) noexcept
{
    if (text.empty())
        return {};
    using namespace std::chrono;
    const auto invalid = unavailable<std::uint64_t>(Unavailable::OutOfRange);
    if (text.size() != 20 || text[4] != '-' || text[7] != '-' || text[10] != 'T' ||
        text[13] != ':' || text[16] != ':' || text[19] != 'Z')
        return invalid;
    const auto number = [text](std::size_t offset, std::size_t count) {
        unsigned value{};
        const auto *end = text.data() + offset + count;
        const auto result = std::from_chars(text.data() + offset, end, value);
        return result.ec == std::errc{} && result.ptr == end ? value : 10'000U;
    };
    const auto yyyy = number(0, 4), mm = number(5, 2), dd = number(8, 2);
    const auto hh = number(11, 2), min = number(14, 2), ss = number(17, 2);
    if (yyyy < 1970 || yyyy > 9999 || mm < 1 || mm > 12 || dd < 1 || dd > 31 ||
        hh > 23 || min > 59 || ss > 59)
        return invalid;
    const year_month_day date{year(static_cast<int>(yyyy)), month(mm), day(dd)};
    if (!date.ok())
        return invalid;
    return known(static_cast<std::uint64_t>(
        (sys_days(date).time_since_epoch() + hours(hh) + minutes(min) + seconds(ss)).count()));
}

bool ppm_valid(double value) noexcept
{
    return std::isfinite(value) && std::abs(value) <= 1'000'000.0;
}

Field<GpioCorrection> committed_gpio(
    const WsprRuntimeStatusSnapshot::GpioCorrectionProvenance *source) noexcept
{
    if (!source || !source->available)
        return {};
    for (const auto ppm : {source->intrinsic_ppm, source->additional_ppm, source->final_ppm,
                           source->selected_component_ppm, source->conducted_residual_ppm})
        if (!ppm_valid(ppm))
            return unavailable<GpioCorrection>(Unavailable::OutOfRange);

    CorrectionMode mode;
    if (source->correction_mode == "fixed_manual") mode = CorrectionMode::FixedManual;
    else if (source->correction_mode == "qualified_estimate_plus_residual") mode = CorrectionMode::QualifiedEstimate;
    else if (source->correction_mode == "stale_estimate_plus_residual") mode = CorrectionMode::StaleEstimate;
    else if (source->correction_mode == "uncalibrated") mode = CorrectionMode::Uncalibrated;
    else return {};

    CorrectionSource applied = CorrectionSource::Unknown;
    if (mode == CorrectionMode::FixedManual) applied = CorrectionSource::Manual;
    else if (mode == CorrectionMode::Uncalibrated) applied = CorrectionSource::Uncalibrated;
    else if (source->provider_name == "chrony") applied = CorrectionSource::HostClock;
    else if (source->provider_name == "RP1 PPS") applied = CorrectionSource::DirectRp1Pps;

    Field<ClockParent> parent;
    if (source->selected_parent == "PLLD") parent = known(ClockParent::PllD);
    else if (source->selected_parent == "oscillator") parent = known(ClockParent::Oscillator);
    else if (source->selected_parent == "PLL_SYS") parent = known(ClockParent::PllSys);

    Field<std::uint64_t> rate;
    if (std::isfinite(source->nominal_rate_hz) && source->nominal_rate_hz > 0.0 &&
        source->nominal_rate_hz < std::ldexp(1.0, 64))
        rate = known(static_cast<std::uint64_t>(std::round(source->nominal_rate_hz)));
    else if (source->nominal_rate_hz != 0.0)
        rate = unavailable<std::uint64_t>(Unavailable::OutOfRange);
    return known(GpioCorrection{source->intrinsic_ppm, source->additional_ppm, source->final_ppm,
        source->selected_component_ppm, source->conducted_residual_ppm, mode, parent, rate,
        utc_seconds(source->provider_snapshot_time), applied});
}
} // namespace

std::optional<Context> capture_context(
    const TransmissionRequest &request, const ::TransmissionRequest &legacy, FramePlan frame,
    const WsprRuntimeStatusSnapshot::GpioCorrectionProvenance *provenance) noexcept
{
    if (request.mode != TransmissionMode::WSPR && request.mode != TransmissionMode::QRSS &&
        request.mode != TransmissionMode::FSKCW && request.mode != TransmissionMode::DFCW)
        return {};
    if (request.output.backend == BackendKind::WTP)
        return {};
    Context result;
    result.mode = request.mode;
    result.backend = request.output.backend;
    result.skip_window = legacy.isSkipWindow();
    result.frame = result.skip_window ? FramePlan{} : frame;
    if (request.policy.hardware_profile != HardwareProfile::UNSPECIFIED)
        result.profile = known(request.policy.hardware_profile);
    else if (result.backend == BackendKind::SIMULATED)
        result.profile.reason = Unavailable::NotApplicable;
    if (request.slot.start_time != std::chrono::system_clock::time_point{})
    {
        const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
            request.slot.start_time.time_since_epoch()).count();
        result.planned_start_utc_ns = ns >= 0 ? known(static_cast<std::uint64_t>(ns))
            : unavailable<std::uint64_t>(Unavailable::OutOfRange);
    }
    if (result.skip_window)
        result.frequency_nhz.reason = Unavailable::NotApplicable;
    else
        result.frequency_nhz = frequency(legacy.actual_rf_frequency_hz);
    if (result.mode == TransmissionMode::WSPR && !result.skip_window)
        result.wspr = wspr_context(legacy, frame);
    else
        result.wspr.reason = Unavailable::NotApplicable;

    if (result.skip_window || result.backend == BackendKind::SIMULATED)
        result.correction.reason = Unavailable::NotApplicable;
    else if (result.backend == BackendKind::RPI_CLOCK_GPIO || result.backend == BackendKind::RP1_GPCLK)
        result.correction = ppm_valid(request.calibration.ppm)
            ? known(Correction{request.calibration.ppm, committed_gpio(provenance)})
            : unavailable<Correction>(Unavailable::OutOfRange);
    // Si5351 calibration is owned by the selected backend construction. The
    // scheduler's generic ppm member is not proof of that accepted input.
    return result;
}
} // namespace wsprrypi::history
