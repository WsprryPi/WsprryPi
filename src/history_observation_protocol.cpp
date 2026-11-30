// SPDX-License-Identifier: MIT
#include "history_observation_protocol.hpp"
#include "json.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <stdexcept>

namespace wsprrypi::history::wire {
namespace {
using Json = nlohmann::json;
using namespace std::literals::string_view_literals;
constexpr auto contract = "wsprrypi.history-observation"sv;
constexpr auto max_body = response_wire_bytes - header_bytes;
constexpr std::array clock_parents{"plld", "oscillator", "pll_sys"};
constexpr std::array hardware_profiles{"unspecified", "bcm2835", "bcm2836_bcm2837", "bcm2711",
                                        "rp1_gpclk", "si5351"};

template <typename T>
void hex(std::string &out, T value, unsigned width)
{
    while (width)
        out += "0123456789abcdef"[(value >> (4 * --width)) & 15];
}

template <std::size_t Size>
std::string hex(const std::array<std::uint8_t, Size> &bytes)
{
    std::string result;
    result.reserve(Size * 2);
    for (auto byte : bytes)
        hex(result, byte, 2);
    return result;
}

std::string position(const Position &cursor)
{
    std::string result = "01.";
    result.reserve(78);
    hex(result, cursor.policy, 8);
    result += '.' + hex(cursor.boot) + '.' + hex(cursor.epoch) + '.';
    hex(result, cursor.sequence, 16);
    return result;
}

template <typename T>
bool parse_hex(std::string_view text, T &output)
{
    if (text.find_first_not_of("0123456789abcdef") != text.npos)
        return false;
    const auto end = text.data() + text.size();
    const auto result = std::from_chars(text.data(), end, output, 16);
    return result.ec == std::errc{} && result.ptr == end;
}

template <std::size_t Size>
bool parse_bytes(std::string_view text, std::array<std::uint8_t, Size> &output)
{
    for (auto &byte : output)
    {
        if (!parse_hex(text.substr(0, 2), byte))
            return false;
        text.remove_prefix(2);
    }
    return true;
}

std::optional<Position> parse_position(std::string_view text)
{
    if (text.size() != 78 || !text.starts_with("01.") ||
        text[11] != '.' || text[44] != '.' || text[61] != '.')
        return {};
    Position cursor;
    if (!parse_hex(text.substr(3, 8), cursor.policy) ||
        !parse_bytes(text.substr(12, 32), cursor.boot) ||
        !parse_bytes(text.substr(45, 16), cursor.epoch) ||
        !parse_hex(text.substr(62, 16), cursor.sequence))
        return {};
    return cursor;
}

// Scan complete syntax without building a caller-sized JSON DOM. Only the
// four root fields are retained. Every nested value is outside the contract.
struct RequestScan : nlohmann::json_sax<Json> {
    static constexpr std::array keys{"contract"sv, "major"sv, "op"sv, "position"sv};
    std::array<std::string, keys.size()> values;
    unsigned seen{}, strings{}, depth{};
    std::size_t field = keys.size();
    bool object{}, extra{}, integer_major{}, current_major{};

    bool open(bool is_object)
    {
        if (!depth)
            object = is_object;
        return ++depth <= json_depth;
    }
    bool start_object(std::size_t) override { return open(true); }
    bool start_array(std::size_t) override { return open(false); }
    bool end_object() override { --depth; return true; }
    bool end_array() override { --depth; return true; }
    bool key(string_t &key) override
    {
        if (depth != 1)
            return true;
        const auto it = std::find(keys.begin(), keys.end(), key);
        field = static_cast<std::size_t>(it - keys.begin());
        if (it == keys.end())
        {
            extra = true;
            return true;
        }
        const unsigned mask = 1U << field;
        if (seen & mask)
            return false;
        seen |= mask;
        return true;
    }
    bool string(string_t &value) override
    {
        if (depth == 1 && field < keys.size())
        {
            values[field] = std::move(value);
            strings |= 1U << field;
        }
        return true;
    }
    template <typename T>
    bool integer(T value)
    {
        if (depth == 1 && field == 1)
        {
            integer_major = true;
            current_major = value == 1;
        }
        return true;
    }
    bool number_integer(number_integer_t value) override { return integer(value); }
    bool number_unsigned(number_unsigned_t value) override { return integer(value); }
    bool number_float(number_float_t, const string_t &) override { return true; }
    bool null() override { return true; }
    bool boolean(bool) override { return true; }
    bool binary(binary_t &) override { return false; }
    bool parse_error(std::size_t, const std::string &, const nlohmann::detail::exception &) override { return false; }
};

Json envelope(std::string_view kind, const Window &window, const Store& store)
{
    const auto &head = window.head;
    Json coverage{{"state", window.loss_epoch ? "known_loss" : "continuous"},
                  {"loss_epoch", std::to_string(window.loss_epoch)}};
    if (window.loss_epoch)
        coverage["range"] = window.unknown_loss_range ? "unknown" : "sequenced";
    return {{"contract", contract}, {"major", 1}, {"kind", kind},
            {"stream", {{"incarnation", hex(head.boot)}, {"executor_id",store.executor_id()}, {"stream_epoch", hex(head.epoch)}, {"policy", head.policy}}},
            {"window", {{"oldest_start", position(window.oldest_start)}, {"head", position(head)}}},
            {"coverage", std::move(coverage)}};
}

Json sources(const Json &pico)
{
    return Json::array({
        {{"source", "native_pi"}, {"state", "available"}, {"eligibility", "owner_confirmed_finite_frame"}},
        {{"source", "managed_pi"}, {"state", "unavailable"}, {"eligibility", "no_bound_remote_terminal"}},
        {{"source", "usb_pico"}, {"state", "unavailable"}, {"eligibility", "journal_only"}},
        {{"source", "network_pico"}, {"state", pico.at("state")},
                          {"eligibility", "device_confirmed_finite_completion"}}
    });
}

template <typename Enum, std::size_t Size>
const char *name(Enum value, const std::array<const char *, Size> &names)
{
    return names.at(static_cast<std::size_t>(value));
}

Json missing(std::string_view reason) { return {{"state", "unavailable"}, {"reason", reason}}; }
Json known(Json value) { return {{"state", "known"}, {"value", std::move(value)}}; }
template <typename T, typename Encode>
Json field(const Field<T> &input, Encode encode)
{
    static constexpr std::array reasons{"not_captured", "not_applicable", "not_encoded", "out_of_range"};
    return input.value ? known(encode(*input.value)) : missing(name(input.reason, reasons));
}
Json decimal(std::uint64_t value) { return std::to_string(value); }
template <typename T>
Json numeric(T value) { return value; }
template <std::size_t Size>
Json text(const Text<Size> &value)
{
    if (value.length > Size)
        throw std::invalid_argument("Invalid typed observation text length");
    return value.view();
}

Json time(const Time &value, bool observed = true)
{
    const auto clock = [observed](const std::optional<ClockReading> &reading) {
        return reading ? known({{"ns", decimal(reading->ns)}, {"resolution_ns", decimal(reading->resolution_ns)}})
                       : missing(observed ? "clock_unavailable" : "not_observed");
    };
    return {{"realtime", clock(value.realtime)}, {"monotonic", clock(value.monotonic)}};
}

Json wspr(const WsprContext &value, std::size_t count)
{
    static constexpr std::array plans{"type1_single", "type2_single", "type3_single", "type2_type3_paired"};
    return {{"plan", name(value.plan, plans)}, {"frame_count", count}, {"callsign", field(value.callsign, text<17>)},
        {"locator", field(value.locator, text<6>)}, {"frame_callsign", field(value.frame_callsign, text<17>)},
        {"payload50", field(value.payload50, [](std::uint64_t bits) {
            std::string encoded;
            hex(encoded, bits, 13);
            return encoded;
        })},
        {"alternate_call", field(value.alternate_call, text<17>)}, {"call_hash", field(value.call_hash, numeric<std::uint16_t>)},
        {"frame_locator", field(value.frame_locator, text<6>)}, {"advertised_dbm", field(value.advertised_dbm, numeric<int>)},
        {"nominal_dial_nhz", field(value.dial_nhz, decimal)}, {"placement_offset_nhz", field(value.placement_nhz, numeric<std::int64_t>)}};
}

Json correction(const Correction &value)
{
    return {{"input_ppm", value.input_ppm}, {"committed_gpio", field(value.gpio, [](const GpioCorrection &gpio) {
        static constexpr std::array modes{"fixed_manual", "qualified_estimate_plus_residual",
                                          "stale_estimate_plus_residual", "uncalibrated"};
        return Json{{"intrinsic_ppm", gpio.intrinsic_ppm}, {"additional_ppm", gpio.additional_ppm},
            {"effective_ppm", gpio.effective_ppm}, {"selected_component_ppm", gpio.selected_component_ppm},
            {"residual_ppm", gpio.residual_ppm}, {"mode", name(gpio.mode, modes)},
            {"parent", field(gpio.parent, [](auto parent) { return name(parent, clock_parents); })},
            {"nominal_parent_hz", field(gpio.nominal_parent_hz, decimal)},
            {"reference_observed_utc_s", field(gpio.reference_observed_utc_s, decimal)}};
    })}};
}

Json context(const Context &value)
{
    static constexpr std::array backends{"rpi_gpio", "rp1_gpclk", "si5351", "simulated"};
    const char *mode;
    const char *meaning;
    switch (value.mode)
    {
    case TransmissionMode::WSPR: mode = "wspr"; meaning = "wspr_nominal_center"; break;
    case TransmissionMode::QRSS: mode = "qrss"; meaning = "qrss_carrier"; break;
    case TransmissionMode::FSKCW: mode = "fskcw"; meaning = "fskcw_mark"; break;
    case TransmissionMode::DFCW: mode = "dfcw"; meaning = "dfcw_dot"; break;
    default: throw std::invalid_argument("Invalid typed observation mode");
    }
    return {{"source", "native_pi"}, {"executor_id", std::string(value.executor.data(), value.executor.size())},
            {"key", {{"run", decimal(value.run)}, {"frame", value.frame.index}}},
            {"lifecycle", value.skip_window ? "skip_window" : "finite_frame"}, {"mode", mode},
            {"backend", name(value.backend, backends)},
            {"trust", value.backend == BackendKind::SIMULATED ? "software_fixture" : "local_execution_owner"},
            {"profile", field(value.profile, [](auto profile) { return name(profile, hardware_profiles); })},
            {"accepted_observed", time(value.accepted_observed)},
            {"planned_start_utc_ns", field(value.planned_start_utc_ns, decimal)},
            {"frequency", field(value.frequency_nhz, [meaning](auto nhz) {
                return Json{{"meaning", meaning}, {"nhz", decimal(nhz)}};
            })},
            {"wspr", field(value.wspr, [&value](const WsprContext &data) { return wspr(data, value.frame.count); })},
            {"correction", field(value.correction, correction)}};
}

Json loss(std::uint64_t sequence, std::string_view reason)
{
    return {{"seq", decimal(sequence)}, {"kind", "loss"}, {"loss", {{"reason", reason}}}};
}

std::string_view loss_reason(Loss reason)
{
    static constexpr std::array reasons{"observation_invalid", "attribution_lost", "observation_oversized"};
    return name(reason, reasons);
}

Json record(const Record &value)
{
    if (value.kind == RecordKind::Loss)
        return loss(value.sequence, loss_reason(value.loss));
    if (value.kind != RecordKind::Terminal)
        return {{"seq", decimal(value.sequence)}, {"kind", "context"},
                {"phase", value.kind == RecordKind::Started ? "started" : "admitted"}, {"context", context(value.context)}};
    static constexpr std::array outcomes{"complete", "skipped", "cancelled", "failed", "not_executed", "unknown", "conflict"};
    static constexpr std::array sources{"complete", "skipped", "cancelled", "failed", "unavailable"};
    static constexpr std::array reasons{"confirmed", "skip_window", "stopped", "scheduler_cleanup_failed",
        "execution_or_cleanup_failed", "launch_refused", "stopped_before_start", "attribution_unavailable", "contradictory_terminal"};
    static constexpr std::array cleanups{"confirmed", "failed", "unavailable", "not_required"};
    const auto &terminal = value.terminal;
    Json selector = {{"state", terminal.selector.state == Selector::None ? "none" : "unknown"}};
    if (terminal.selector.state == Selector::Selected)
        selector = {{"state", "selected"}, {"gpio", terminal.selector.gpio}, {"high", terminal.selector.high}};
    return {{"seq", decimal(value.sequence)}, {"kind", "terminal"},
            {"terminal", {{"context", context(value.context)}, {"outcome", name(terminal.outcome, outcomes)},
                {"source_outcome", name(terminal.source, sources)}, {"reason", name(terminal.reason, reasons)},
                {"cleanup", name(terminal.cleanup, cleanups)}, {"selector", std::move(selector)},
                {"start_observed", time(terminal.start_observed.value_or(Time{}), terminal.start_observed.has_value())},
                {"terminal_observed", time(terminal.terminal_observed)}}}};
}

Json pico_status(const PicoReader &pico, std::optional<std::string_view> position = std::nullopt)
{
    return pico ? Json::parse(pico(position)) : Json{{"state", "unavailable"}};
}

std::string describe(Store &store, const PicoReader &pico)
{
    auto response = envelope("descriptor", store.snapshot().window, store);
    response["executor_id"] = store.executor_id();
    response["framing"] = "u32be_utf8_json_half_close";
    response["limits"] = {{"request_wire_bytes", request_wire_bytes}, {"record_json_bytes", record_json_bytes},
        {"response_wire_bytes", response_wire_bytes}, {"page_items", Store::page_capacity},
        {"position_bytes", position_bytes}, {"json_depth", json_depth}, {"request_deadline_ms", deadline_ms},
        {"outstanding_requests", 1}, {"retention_seconds", 604800},
        {"history_store_bytes", 268435456}, {"snapshot_contexts", 1}, {"handoff_entries", Store::handoff_capacity}};
    response["units"] = {{"time", "ns"}, {"frequency", "nHz"}, {"correction", "ppm"}, {"advertised_power", "dBm"}};
    response["pico"] = pico_status(pico);
    response["sources"] = sources(response["pico"]);
    return response.dump();
}

std::string snapshot(Store &store, const PicoReader &pico)
{
    const auto view = store.snapshot();
    auto response = envelope("snapshot", view.window, store);
    response["process_boot"] = store.process_boot();
    response["pico"] = pico_status(pico);
    response["sources"] = sources(response["pico"]);
    if (view.status == SnapshotStatus::Ready)
    {
        response["state"] = "ready";
        response["active"] = Json::array();
        if (view.active)
            response["active"].push_back({{"phase", view.started ? "started" : "admitted"},
                                          {"context", context(*view.active)}});
    }
    else
    {
        response["state"] = "retry";
        response["reason"] = view.status == SnapshotStatus::Pending ? "publication_pending" : "baseline_uncertain";
    }
    return response.dump();
}

std::string read(Store &store, Position after)
{
    const auto page = store.read(after);
    if (page.status == ReadStatus::Exhausted)
        return error("sequence_exhausted");
    if (page.status != ReadStatus::Ready)
    {
        static constexpr std::array reasons{"", "boot_changed", "policy_changed", "stream_changed",
                                            "position_expired", "position_future"};
        auto response = envelope("resync", page.window, store);
        response["reason"] = name(page.status, reasons);
        response["after"] = position(after);
        return response.dump();
    }

    // Budget for the largest possible envelope, including the loss form.
    auto window = page.window;
    window.loss_epoch = UINT64_MAX;
    window.unknown_loss_range = true;
    auto response = envelope("page", window, store);
    response["next"] = position(after);
    response["more"] = false;
    constexpr auto records_open = ",\"records\":["sv;
    const auto overhead = response.dump().size() + records_open.size() + 1;
    std::string entries;
    entries.reserve(max_body);
    window = page.window;
    for (const auto &item : page.records)
    {
        const auto encoded = encode(item,store.process_boot()).payload;
        if (overhead + entries.size() + encoded.size() + (entries.empty() ? 0 : 1) > max_body)
            break;
        if (!entries.empty())
            entries += ',';
        entries += encoded;
        after.sequence = item.sequence;
    }
    for (const auto& encoded : page.encoded) {
        if (overhead + entries.size() + encoded.size() + (entries.empty() ? 0 : 1) > max_body)
            break;
        if (!entries.empty())
            entries += ',';
        entries += encoded;
        ++after.sequence;
    }
    response = envelope("page", window, store);
    response["next"] = position(after);
    response["more"] = after.sequence < page.window.head.sequence;
    auto prefix = response.dump();
    prefix.pop_back();
    prefix += records_open;
    entries.insert(0, prefix);
    entries += "]}";
    return entries;
}
} // namespace

Encoded encode(const Record& value, std::string_view process) {
    std::optional<Loss> replacement;
    try {
        auto doc = record(value);
        doc["process_boot"] = process;
        auto payload = doc.dump();
        if (payload.size() <= record_json_bytes)
            return {std::move(payload),{}};
        replacement = Loss::OversizedObservation;
    } catch (const std::logic_error&) {
        replacement = Loss::InvalidObservation;
    } catch (const Json::exception&) {
        replacement = Loss::InvalidObservation;
    }
    auto doc = loss(value.sequence,loss_reason(*replacement));
    doc["process_boot"] = process;
    return {doc.dump(),replacement};
}

std::string conflict(std::string_view prior, std::uint64_t sequence, SourceOutcome outcome, const Time& observed) {
    auto doc = Json::parse(prior);
    auto& terminal = doc.at("terminal");
    if (terminal.at("outcome") == "conflict")
        return {};
    static constexpr std::array sources{"complete","skipped","cancelled","failed","unavailable"};
    doc["seq"] = decimal(sequence);
    terminal.update(Json{{"outcome","conflict"},{"source_outcome",name(outcome,sources)},
                         {"reason","contradictory_terminal"},{"cleanup","unavailable"},
                         {"terminal_observed",time(observed)},{"selector",{{"state","unknown"}}}});
    return doc.dump();
}

std::string error(std::string_view reason)
{
    return Json{{"contract", contract}, {"major", 1}, {"kind", "error"}, {"reason", reason}}.dump();
}

std::string dispatch(Store &store, std::string_view request, const PicoReader &pico)
{
    if (request.empty() || request.size() > request_wire_bytes - header_bytes)
        return error("malformed_frame");
    RequestScan scan;
    if (request.starts_with("\xef\xbb\xbf") || request.find('\0') != request.npos ||
        !Json::sax_parse(request.begin(), request.end(), &scan))
        return error("invalid_json");
    constexpr unsigned base_fields = 0b0111;
    constexpr unsigned base_strings = 0b0101;
    if (!scan.object || scan.extra || !scan.integer_major ||
        (scan.seen & base_fields) != base_fields || (scan.strings & base_strings) != base_strings)
        return error("invalid_request");
    const auto &op = scan.values[2];
    const bool reading = op == "read" || op == "read_pico";
    if (scan.seen != (reading ? 0b1111U : base_fields) ||
        scan.strings != (reading ? 0b1101U : base_strings))
        return error("invalid_request");
    if (scan.values[0] != contract || !scan.current_major)
        return error("unsupported_version");
    try
    {
        if (op == "describe")
            return describe(store, pico);
        if (op == "snapshot")
            return snapshot(store, pico);
        if (op == "read_pico")
        {
            const auto &position = scan.values[3];
            if (position.size() < 37 || position.size() > 55 || !position.starts_with("01.") ||
                position[35] != '.' || position.substr(3, 32).find_first_not_of("0123456789abcdef") != position.npos ||
                position.substr(36).find_first_not_of("0123456789") != position.npos ||
                (position.size() > 37 && position[36] == '0'))
                return error("invalid_position");
            return Json{{"contract", contract}, {"major", 1}, {"kind", "pico_page"},
                        {"pico", pico_status(pico, position)}}.dump();
        }
        if (reading)
        {
            const auto cursor = parse_position(scan.values[3]);
            return cursor ? read(store, *cursor) : error("invalid_position");
        }
        return error("unsupported_operation");
    }
    catch (const std::exception &)
    {
        return error("source_unavailable");
    }
}
} // namespace wsprrypi::history::wire
