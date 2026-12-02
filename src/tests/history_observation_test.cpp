// SPDX-License-Identifier: MIT
#include "arg_parser.hpp"
#include "backend_capabilities.hpp"
#include "config_handler.hpp"
#include "gpio_output.hpp"
#include "history_observation_context.hpp"
#include "history_observation_protocol.hpp"
#include "native_recurrence.hpp"
#include "recurrence_admission.hpp"
#include "runtime_config_bridge.hpp"
#include "scheduling_internal.hpp"
#include "wspr_transmit.hpp"
#include "wtp_pi_control.hpp"

#include <algorithm>
#include <cassert>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <thread>
#ifndef _WIN32
#include <stdlib.h>
#endif

namespace wsprrypi::history {
struct StoreTestAccess {
    static auto block_publisher(Store &store) { return std::unique_lock(store.replay_mutex_); }
    static Snapshot view_during_block(const Store &store) { return store.snapshot_locked(); }
    static void set_head(Store &store, std::uint64_t sequence)
    {
        auto lock = block_publisher(store);
        assert(store.replay_size_ == 0);
        store.head_ = sequence;
    }
};
}

namespace {
using namespace std::chrono_literals;
using namespace wsprrypi;
using namespace wsprrypi::history;
constexpr std::string_view executor = "123456789012345678901234567890ab";
constexpr TerminalEvidence complete{SourceOutcome::Complete, Cleanup::Confirmed};

template <typename Predicate>
void until(Predicate condition)
{
    const auto deadline = std::chrono::steady_clock::now() + 8s;
    while (!condition())
    {
        assert(std::chrono::steady_clock::now() < deadline);
        std::this_thread::sleep_for(1ms);
    }
}

void wait_head(Store &store, std::uint64_t sequence)
{
    until([&] { return store.snapshot().window.head.sequence >= sequence; });
}

std::vector<Record> retained(Store &store)
{
    const auto expected = store.snapshot().window;
    auto cursor = expected.oldest_start;
    std::vector<Record> records;
    for (;;)
    {
        auto page = store.read(cursor);
        assert(page.status == ReadStatus::Ready && page.next);
        records.insert(records.end(), page.records.begin(), page.records.end());
        cursor = *page.next;
        if (!page.more)
            return records;
    }
}

std::vector<Record> terminals(Store &store)
{
    auto records = retained(store);
    std::erase_if(records, [](const Record &record) { return record.kind != RecordKind::Terminal; });
    return records;
}

// Drive the selector and publish each captured execution through the production read path.
void verify_correction_sources(std::ostream *samples)
{
    Store store(executor);
    const auto saved = config;
    config.transmit_backend = TransmitBackendKind::RP1_GPCLK;
    config.gpio_frequency_residual_ppm = 0.25;
    set_scheduler_execution_suppressed_for_test(true);
    ::TransmissionRequest legacy;
    legacy.hardware_profile = HardwareProfile::RP1_GPCLK;
    legacy.actual_rf_frequency_hz = 14097100;
    legacy.dial_frequency_hz = 14095600;
    auto &payload = legacy.payload;
    payload.plan_type = "Type1Single";
    payload.frame_callsign = payload.callsign_normalized = "AA0NT";
    payload.frame_locator = "EM18";
    payload.locator_normalized = "EM18IG";
    payload.frames.emplace_back().payload50 = 0x115d9ff30c465ULL;
    SystemClockFrequencyEstimate estimate;
    using Q = FrequencyEstimateQualification;
    unsigned count = 0;
    auto frame = [&](const char *provider, Q qualification, bool automatic, double manual, const char *source) {
        estimate.provider_name = provider;
        estimate.qualification = qualification;
        estimate.frequency_ppm = qualification == Q::Unavailable ? std::nullopt : std::optional(2.0);
        set_current_frequency_estimate_for_test(estimate);
        config.use_system_clock_frequency_estimate = automatic;
        config.gpio_manual_ppm = manual;
        // With no attached reference, configured direct PPS must select its real fallback.
        config.gpio_use_direct_pps_calibration = automatic && qualification == Q::Unavailable;
        const auto selected = gpio_frequency_correction_for_request(config);
        assert(selected.valid);
        const auto slot = std::chrono::system_clock::time_point{std::chrono::seconds(1795881600 + 120 * count)};
        commit_execution_request(legacy, slot);
        auto committed = current_tx_runtime_status_snapshot().gpio_correction_committed;
        assert(committed.available);
        const auto context = capture_context(*current_controller_request_for_test(),
            current_transmission_request_for_test(), {}, &committed);
        assert(context);
        const auto id = store.admit(*context);
        committed.provider_name = "changed after admission";
        store.started(id);
        store.terminal(id, complete, true);
        wait_head(store, ++count * 3);
        const auto descriptor = nlohmann::json::parse(wire::dispatch(store,
            R"({"contract":"wsprrypi.history-observation","major":1,"op":"describe"})"));
        nlohmann::json read{{"contract","wsprrypi.history-observation"},{"major",1},{"op","read"},
            {"position",descriptor.at("window").at("oldest_start")}};
        bool found = false;
        nlohmann::json page;
        do {
            page = nlohmann::json::parse(wire::dispatch(store,read.dump()));
            for (const auto &row : page.at("records")) {
                if (!row.contains("terminal")) continue;
                const auto &ctx = row.at("terminal").at("context");
                const auto &gpio = ctx.at("correction").at("value").at("committed_gpio").at("value");
                if (ctx.at("key").at("run") == std::to_string(id)) {
                    found = true;
                    if (samples) *samples << row.dump() << '\n';
                    assert(gpio.at("source") == source && gpio.at("mode") == committed.correction_mode);
                    assert(gpio.at("effective_ppm") == selected.effective_ppm);
                } else if (ctx.at("key").at("run") == "1") {
                    assert(gpio.at("source") == "host_clock");
                }
            }
            read["position"] = page.at("next");
        } while (page.at("more").get<bool>());
        assert(found && terminals(store).size() == count);
    };
    frame("chrony", Q::Qualified, true, 1, "host_clock");
    frame("RP1 PPS", Q::Qualified, true, 1, "direct_rp1_pps");
    frame("RP1 PPS", Q::Unavailable, true, 1, "manual");
    frame("RP1 PPS", Q::Stale, true, 1, "direct_rp1_pps");
    frame("chrony", Q::Qualified, false, 0, "manual");
    frame("RP1 PPS", Q::Unavailable, true, 0, "uncalibrated");
    frame("unidentified", Q::Qualified, true, 0, "unknown");
    assert(!capture_context(*current_controller_request_for_test(),legacy,{},nullptr)->correction.value->gpio.value);
    set_scheduler_execution_suppressed_for_test(false);
    set_current_frequency_estimate_for_test({});
    reset_current_transmission_request_for_test();
    reset_current_controller_request_for_test();
    config = saved;
}

void verify_store()
{
    Store store(executor);
    const auto fresh = store.snapshot();
    assert(fresh.status == SnapshotStatus::Ready && fresh.window.head == fresh.window.oldest_start);
    assert(!fresh.active && store.read(fresh.window.head).records.empty());
    const auto generation = store.admit({});
    assert(generation);
    wait_head(store, 1);
    auto snapshot = store.snapshot();
    assert(snapshot.status == SnapshotStatus::Ready && snapshot.active &&
           snapshot.active->run == generation && !snapshot.started);

    store.started(generation);
    store.terminal(generation, complete, true);
    wait_head(store, 3);
    snapshot = store.snapshot();
    const auto page = store.read(fresh.window.head);
    const auto retry = store.read(fresh.window.head);
    assert(!snapshot.active && snapshot.window.head == *page.next && *page.next == *retry.next);
    assert(page.records.size() == 3 && retry.records.size() == 3 && !page.more);
    assert(page.records[0].context == page.records[2].context &&
           page.records[2].terminal.outcome == Outcome::Complete);

    store.terminal(generation, complete, false);
    store.terminal(generation, {SourceOutcome::Complete, Cleanup::Failed}, false);
    wait_head(store, 4);
    assert(terminals(store).size() == 1);
    const auto replacement = store.admit({});
    assert(replacement);
    store.terminal(generation, {SourceOutcome::Failed, Cleanup::Unavailable}, false);
    wait_head(store, 6);
    auto results = terminals(store);
    assert(results.size() == 2 && results.back().context.run == generation &&
           results.back().terminal.outcome == Outcome::Conflict &&
           results.back().terminal.source == SourceOutcome::Failed);
    assert(store.snapshot().active->run == replacement);
    store.retire(replacement);
    wait_head(store, 7);

    const auto stale = store.admit({});
    assert(stale);
    store.retire(stale);
    const auto next = store.admit({});
    assert(next);
    store.terminal(stale, complete, false);
    store.terminal(next, {SourceOutcome::Complete, Cleanup::Failed}, true);
    wait_head(store, 12);
    results = terminals(store);
    assert(results.size() == 5 && results[3].context.run == stale &&
           results[3].terminal.outcome == Outcome::Unknown);
    assert(results[4].context.run == next && results[4].terminal.outcome == Outcome::Failed &&
           results[4].terminal.reason == Reason::SchedulerCleanupFailed);
    assert(store.snapshot().window.loss_epoch && !store.snapshot().window.unknown_loss_range);

    auto current = store.snapshot().window.head;
    auto wrong = current;
    ++wrong.sequence;
    assert(store.read(wrong).status == ReadStatus::Future && !store.read(wrong).next);
    wrong = current;
    wrong.epoch[0] ^= 1;
    assert(store.read(wrong).status == ReadStatus::StreamChanged);
    wrong = current;
    ++wrong.policy;
    assert(store.read(wrong).status == ReadStatus::PolicyChanged);
    Store restarted(executor);
    assert(restarted.read(current).status == ReadStatus::BootChanged && !restarted.read(current).next);
}

void verify_frame_selectors()
{
    Store store(executor);
    Context context;
    for (unsigned index = 1; index <= 2; ++index) {
        context.frame = {index, 2};
        auto generation = store.admit(context, 9);
        store.started(generation, 0, {Selector::Selected, index == 1 ? 17 : 21, index == 2});
        store.terminal(generation, complete, true);
    }
    const auto next = store.admit({});
    store.started(next);
    store.terminal(next, complete, true);
    wait_head(store, 9);
    const auto rows = terminals(store);
    assert(rows.size() == 3 && rows[0].context.run == rows[1].context.run);
    assert(rows[0].terminal.selector.state == Selector::Selected && rows[0].terminal.selector.gpio == 17 && !rows[0].terminal.selector.high);
    assert(rows[1].terminal.selector.state == Selector::Selected && rows[1].terminal.selector.gpio == 21 && rows[1].terminal.selector.high);
    assert(rows[2].terminal.selector.state == Selector::Unknown);
}

void verify_replay_bounds()
{
    Store store(executor);
    const auto empty = store.snapshot().window.head;
    for (std::uint64_t i = 1; i <= 86; ++i)
    {
        const auto generation = store.admit({});
        assert(generation);
        store.started(generation);
        store.terminal(generation, complete, true);
        wait_head(store, i * 3);
    }
    const auto range = store.snapshot().window;
    assert(range.head.sequence == 258 && range.oldest_start.sequence == 2);
    const auto expired = store.read(empty);
    assert(expired.status == ReadStatus::Expired && expired.records.empty() && !expired.next);
    const auto page = store.read(range.oldest_start);
    assert(page.more && page.records.size() == Store::page_capacity);
    const auto records = retained(store);
    assert(records.size() == Store::replay_capacity && records.front().sequence == 3 &&
           records.front().kind == RecordKind::Terminal &&
           records.front().context.run && records.front().terminal.outcome == Outcome::Complete);

    const auto expired_generation = records.front().context.run;
    const auto new_generation = store.admit({});
    assert(new_generation);
    wait_head(store, 259);
    store.terminal(expired_generation, {SourceOutcome::Failed, Cleanup::Unavailable}, true);
    wait_head(store, 260);
    const auto after_late_terminal = store.read(range.head);
    assert(after_late_terminal.records.size() == 2 &&
           after_late_terminal.records.back().kind == RecordKind::Loss &&
           after_late_terminal.records.back().loss == Loss::AttributionLost);
    const auto active_after_loss = store.snapshot().active;
    assert(active_after_loss && active_after_loss->run == new_generation);
    store.retire(new_generation);
    wait_head(store, 261);
    const auto before_block = store.snapshot().window.head;

    {
        auto blocked = StoreTestAccess::block_publisher(store);
        assert(store.admit({}));
        const auto pending = StoreTestAccess::view_during_block(store);
        assert(pending.status == SnapshotStatus::Pending && !pending.active && pending.window.head == before_block);
        // Hold the replay lock across more reservations than the handoff can
        // retain. The caller must make progress even with a blocked producer.
        for (std::size_t i = 1; i < Store::handoff_capacity; ++i)
            store.started(0);
        assert(!store.admit({}));
        const auto uncertain = StoreTestAccess::view_during_block(store);
        assert(uncertain.status == SnapshotStatus::Uncertain && uncertain.window.unknown_loss_range &&
               uncertain.window.head == before_block);
    }
    until([&] { return store.snapshot().window.unknown_loss_range; });
    const auto after_loss = store.snapshot();
    assert(after_loss.status == SnapshotStatus::Uncertain && !after_loss.active &&
           after_loss.window.loss_epoch > 0);

    Store near_limit(executor);
    const auto max = std::numeric_limits<std::uint64_t>::max();
    StoreTestAccess::set_head(near_limit, max - 1);
    const auto before = near_limit.snapshot().window.head;
    assert(near_limit.admit({}));
    wait_head(near_limit, max);
    const auto last = near_limit.read(before);
    assert(last.next && last.next->sequence == max && !last.more && last.records.size() == 1);
    assert(near_limit.read(*last.next).status == ReadStatus::Exhausted);
    assert(near_limit.snapshot().status == SnapshotStatus::Uncertain);
}

void verify_snapshot_consistency()
{
    Store store(executor);
    const auto origin = store.snapshot().window.head;
    std::atomic_bool published{};
    std::thread writer([&] {
        for (std::uint64_t frame = 0; frame < 8; ++frame)
        {
            const auto generation = store.admit({});
            assert(generation);
            wait_head(store, frame * 3 + 1);
            store.started(generation);
            wait_head(store, frame * 3 + 2);
            store.terminal(generation, complete, true);
            wait_head(store, frame * 3 + 3);
        }
        published.store(true, std::memory_order_release);
    });
    do
    {
        const auto snapshot = store.snapshot();
        assert(snapshot.status != SnapshotStatus::Uncertain);
        if (snapshot.status == SnapshotStatus::Ready && snapshot.window.head.sequence)
        {
            // The page may include newer records. Only the committed prefix at
            // the snapshot watermark determines its active state.
            const auto replay = store.read(origin);
            const auto &last = replay.records.at(snapshot.window.head.sequence - 1);
            assert(last.sequence == snapshot.window.head.sequence);
            if (last.kind == RecordKind::Terminal)
                assert(!snapshot.active);
            else
                assert(snapshot.active == last.context && snapshot.started == (last.kind == RecordKind::Started));
        }
        std::this_thread::yield();
    } while (!published.load(std::memory_order_acquire));
    writer.join();
    const auto final = store.snapshot();
    assert(final.status == SnapshotStatus::Ready && final.window.head.sequence == 24 && !final.active);
}

void verify_unbound_evidence()
{
    Store store(executor);
    Context first;
    first.frame = {1, 2};
    const auto generation = store.admit(first, 101);
    store.started(generation);
    store.terminal(generation, complete, true);
    wait_head(store, 3);

    Context other_pair = first;
    other_pair.frame.index = 2;
    const auto missing_first = store.admit(other_pair, 102);
    store.terminal(missing_first, complete, true);
    wait_head(store, 5);
    assert(terminals(store).size() == 1 && store.snapshot().window.loss_epoch);

    Context gpio;
    gpio.backend = BackendKind::RPI_CLOCK_GPIO;
    const auto retried = store.admit(gpio);
    store.started(retried);
    store.started(retried);
    store.terminal(retried, complete, true);
    wait_head(store, 9);
    assert(terminals(store).back().terminal.outcome == Outcome::Unknown);

    const auto lost_start = store.admit(gpio);
    store.note_loss();
    store.started(lost_start);
    store.terminal(lost_start, complete, true);
    wait_head(store, 12);
    assert(terminals(store).back().terminal.outcome == Outcome::Unknown);
}

void verify_fenced_native_terminal()
{
    Store store(executor);
    const auto generation = store.admit({});
    assert(generation);
    store.terminal(generation, complete, true);
    wait_head(store, 2);
    const auto replacement = store.admit({});
    assert(replacement);

    transmitter_set_history_store(&store);
    bool called_scheduler = false;
    transmitter_set_callbacks([&](auto, auto, const auto &, auto) { called_scheduler = true; });
    const auto plan = std::make_shared<NativeOccurrence>();
    plan->accepted = true;
    plan->resolved = true;
    auto callback = native_execution_callback(plan);
    assert(bind_native_history_generation(callback, generation));
    callback(WsprTransmissionCallbackEvent::COMPLETE, WsprTransmitLogLevel::INFO, "", 0);
    callback(WsprTransmissionCallbackEvent::FAILED, WsprTransmitLogLevel::ERROR, "", 0);
    transmitter_set_callbacks({});
    transmitter_set_history_store(nullptr);

    wait_head(store, 4);
    const auto page = retained(store);
    assert(page.size() == 4 && page.back().terminal.outcome == Outcome::Conflict &&
           page.back().terminal.source == SourceOutcome::Failed &&
           page.back().context.run == generation);
    const auto snapshot = store.snapshot();
    assert(!called_scheduler && snapshot.active->run == replacement && snapshot.window.loss_epoch == 0);
}

#if WSPRRYPI_BACKEND_SIMULATED
struct Fixture {
    explicit Fixture(ModeType mode) : store(executor)
    {
        char pattern[] = "/tmp/pi-history-observation-XXXXXX";
        const auto *created = mkdtemp(pattern);
        assert(created);
        root = created;
        init_default_config();
        clear_current_wspr_runtime_state_for_test();
        reset_current_transmission_request_for_test();
        reset_managed_reload_runtime_for_test();
        clear_wtp_pi_control_hooks();
        set_wtp_pi_management_readiness({});
        set_legacy_recurrence_admission({});
        ini_reload_pending = false;
        ppm_reload_pending = false;
        exiting_wspr = false;
        web_test_tone = false;
        config.mode = mode;
        config.use_ini = false;
        config.transmit = true;
        config.use_amp = config.use_led = config.use_shutdown = false;
        config.transmit_backend = TransmitBackendKind::SIMULATED;
        config.simulated_backend_override = true;
        config.use_offset = false;
        config.callsign = config.wspr.callsign = "AA0NT/12";
        config.grid_square = config.wspr.grid_square = "EM18IG";
        config.power_dbm = config.wspr.power_dbm = 20;
        config.frequencies = config.wspr.frequencies = "20m";
        config.wspr_planner_preference = config.wspr.planner_preference = WsprPlannerPreference::RequirePaired;
        config.use_system_clock_frequency_estimate = config.gpio_use_direct_pps_calibration = false;
        config.qrss.message = "E";
        config.qrss.frequency_hz = 14097000;
        config.modulation_dot_seconds = config.qrss.dot_seconds = 0.02;
        resolve_backend_specific_config(config);
        assert(set_frequencies(config));
        set_band_gpio_selector_for_test(false, false);
        wsprTransmitter.setTransmitNow(true);
        transmitter_clear_soft_off();
        callback_fixture = this;
        transmitter_set_callbacks(dispatch);
        testing::select_native_history_store(&store);
    }

    ~Fixture()
    {
        transmitter_set_callbacks({});
        transmitter_stop_and_join();
        testing::select_native_history_store(nullptr);
        callback_fixture = nullptr;
        clear_wtp_pi_control_hooks();
        std::filesystem::remove_all(root);
    }

    void select(WsprTransmitter::SimulatedRuntimeConfig options = {})
    {
        options.trace_path = root + "/trace.json";
        wsprTransmitter.selectBackend(BackendKind::SIMULATED, WsprTransmitter::Si5351RuntimeConfig{}, options);
    }

    void wait(unsigned number)
    {
        until([&] { return terminal_callbacks.load() >= number; });
    }

    bool has_trace_event(std::string_view kind) const
    {
        std::ifstream stream(root + "/trace.json");
        nlohmann::json trace;
        stream >> trace;
        return std::ranges::any_of(trace.at("events"), [&](const auto &event) {
            return event.at("kind") == kind;
        });
    }

    static void dispatch(WsprTransmissionCallbackEvent event, WsprTransmitLogLevel level,
                         const std::string &message, double value)
    {
        auto &fixture = *callback_fixture;
        const bool ended = event == WsprTransmissionCallbackEvent::COMPLETE ||
                           event == WsprTransmissionCallbackEvent::CANCELLED ||
                           event == WsprTransmissionCallbackEvent::FAILED ||
                           event == WsprTransmissionCallbackEvent::SKIPPED;
        if (ended && fixture.terminal_callbacks.load() + 1 >= fixture.stop_after)
            exiting_wspr = true;
        transmitter_cb(event, level, message, value);
        if (ended)
            ++fixture.terminal_callbacks;
    }

    Store store;
    std::string root;
    std::atomic<unsigned> terminal_callbacks{};
    unsigned stop_after = 1;
    static inline Fixture *callback_fixture{};
};

void verify_qrss()
{
    Fixture fixture(ModeType::QRSS);
    fixture.select();
    assert(start_non_wspr_transmission_now(config));
    fixture.wait(1);
    wait_head(fixture.store, 3);
    const auto outcomes = terminals(fixture.store);
    assert(outcomes.size() == 1 && outcomes[0].context.mode == wsprrypi::TransmissionMode::QRSS);
    assert(outcomes[0].terminal.outcome == Outcome::Complete &&
           outcomes[0].terminal.cleanup == Cleanup::Confirmed &&
           outcomes[0].context.frequency_nhz.value == 14097000000000000ULL);
    assert(fixture.has_trace_event("complete") && fixture.has_trace_event("cleanup"));
}

void verify_skip()
{
    Fixture fixture(ModeType::WSPR);
    fixture.select();
    const auto skip = make_skip_window_request(config, 0.0, 0.0, {});
    commit_execution_request(skip);
    transmitter_start_async();
    fixture.wait(1);
    wait_head(fixture.store, 2);
    const auto outcomes = terminals(fixture.store);
    assert(outcomes.size() == 1 && outcomes[0].context.skip_window &&
           outcomes[0].terminal.outcome == Outcome::Skipped && !outcomes[0].terminal.start_observed);
}

void verify_launch_refusal()
{
    Fixture fixture(ModeType::QRSS);
    fixture.select();
    WtpPiControlHooks hooks;
    hooks.begin_scheduled = [] { return false; };
    set_wtp_pi_control_hooks(std::move(hooks));
    bool refused = false;
    try { start_non_wspr_transmission_now(config); }
    catch (const std::runtime_error &) { refused = true; }
    assert(refused);
    wait_head(fixture.store, 2);
    const auto outcomes = terminals(fixture.store);
    assert(outcomes.size() == 1 && outcomes[0].terminal.outcome == Outcome::NotExecuted &&
           outcomes[0].terminal.reason == Reason::LaunchRefused && !outcomes[0].terminal.start_observed);
}

void verify_cancelled_before_launch()
{
    Fixture fixture(ModeType::WSPR);
    fixture.select();
    PreparedWsprTransmission plan;
    std::size_t index{};
    double dial{};
    WsprFrequencyEntry saved_entry;
    bool continuing = false;
    std::optional<WsprPlanPlacement> placement;
    ::TransmissionRequest request;
    const auto selected = config.wspr_frequency_entries.front();
    assert(configure_current_wspr_transmission(config, 0.0, selected.dial_frequency_hz, selected,
        plan, index, dial, saved_entry, continuing, placement, request));
    commit_execution_request(request, {}, [] { return false; }, {}, {{1, 2}, 1});
    transmitter_start_async();
    fixture.wait(1);
    wait_head(fixture.store, 2);
    const auto outcomes = terminals(fixture.store);
    assert(outcomes.size() == 1 && outcomes[0].terminal.source == SourceOutcome::Cancelled &&
           outcomes[0].terminal.outcome == Outcome::NotExecuted &&
           outcomes[0].terminal.reason == Reason::StoppedBeforeStart &&
           !outcomes[0].terminal.start_observed);
}

void verify_scheduler_pair(std::string call, std::string alternate, std::string second_payload, unsigned hash)
{
    Fixture fixture(ModeType::WSPR);
    fixture.stop_after = 2;
    GPIOOutput::setTestMode(true);
    const bool selected = GPIOOutput::testModeEnabled() && call == "AA0NT/Q";
    if (selected) {
        config.frequencies = config.wspr.frequencies = "20m@17L";
        assert(set_frequencies(config));
    }
    config.callsign = config.wspr.callsign = call;
    config.power_dbm = config.wspr.power_dbm = 37;
    fixture.select();
    assert(set_config(true));
    fixture.wait(2);
    wait_head(fixture.store, 6);
    const auto outcomes = terminals(fixture.store);
    assert(outcomes.size() == 2);
    assert(outcomes[0].context.run == outcomes[1].context.run &&
           outcomes[0].context.frame.index == 1 && outcomes[1].context.frame.index == 2);
    assert(outcomes[0].terminal.outcome == Outcome::Complete && outcomes[1].terminal.outcome == Outcome::Complete);
    const auto first = outcomes[0].context.planned_start_utc_ns.value;
    const auto second = outcomes[1].context.planned_start_utc_ns.value;
    assert(first && second && *second > *first);

    nlohmann::json query{{"contract", "wsprrypi.history-observation"}, {"major", 1}, {"op", "describe"}};
    const auto descriptor = nlohmann::json::parse(wire::dispatch(fixture.store, query.dump()));
    query["op"] = "read";
    query["position"] = descriptor.at("window").at("oldest_start");
    const auto page = nlohmann::json::parse(wire::dispatch(fixture.store, query.dump()));
    const auto &frames = page.at("records");
    assert(frames.size() == 6);
    for (unsigned i = 0; i < 2; ++i)
    {
        const auto &terminal = frames.at(3 * i + 2).at("terminal");
        const nlohmann::json expected_selector = selected
            ? nlohmann::json{{"state", "selected"}, {"gpio", 17}, {"high", false}}
            : nlohmann::json{{"state", "none"}};
        assert(terminal.at("selector") == expected_selector);
        const auto &ctx = terminal.at("context");
        const auto &wspr = ctx.at("wspr").at("value");
        assert(ctx.at("planned_start_utc_ns").at("value") == std::to_string(i ? *second : *first));
        assert(wspr.at("payload50").at("value") == (i ? second_payload : "115d9ff353d67"));
        if (i == 0)
        {
            assert(wspr.at("alternate_call").at("value") == alternate);
            assert(wspr.at("call_hash").at("reason") == "not_applicable");
        }
        else
        {
            assert(wspr.at("alternate_call").at("reason") == "not_applicable");
            assert(wspr.at("call_hash").at("value") == hash);
        }
    }
    transmitter_stop_and_join();
    assert(stop_active_transmission_selectors());
    release_idle_selector_gpio_reservations();
    GPIOOutput::setTestMode(false);
}

void verify_scheduler_single_frame()
{
    Fixture fixture(ModeType::WSPR);
    fixture.select();
    config.callsign = config.wspr.callsign = "AA0NT";
    config.grid_square = config.wspr.grid_square = "EM18";
    config.wspr_planner_preference = config.wspr.planner_preference = WsprPlannerPreference::Auto;
    assert(set_config(true));
    fixture.wait(1);
    wait_head(fixture.store, 3);
    const auto outcomes = terminals(fixture.store);
    assert(outcomes.size() == 1 && outcomes[0].terminal.outcome == Outcome::Complete &&
           outcomes[0].context.frame == FramePlan{} &&
           outcomes[0].context.wspr.value->plan == WsprPlan::Type1);
}

void verify_partial_pair()
{
    Fixture fixture(ModeType::WSPR);
    fixture.select();
    PreparedWsprTransmission plan;
    std::size_t index{};
    double dial{};
    WsprFrequencyEntry saved_entry;
    bool continuing = false;
    std::optional<WsprPlanPlacement> placement;
    const auto selected = config.wspr_frequency_entries.front();
    auto prepared = [&] {
        ::TransmissionRequest request;
        assert(configure_current_wspr_transmission(config, 0.0, selected.dial_frequency_hz, selected,
            plan, index, dial, saved_entry, continuing, placement, request));
        return request;
    };

    auto first = prepared();
    commit_execution_request(first, {}, {}, {}, {{1, 2}, 2});
    // A new settings value must not be substituted for the committed frame.
    config.callsign = config.wspr.callsign = "W1XYZ";
    transmitter_start_async();
    fixture.wait(1);
    wait_head(fixture.store, 3);
    transmitter_stop_and_join();
    exiting_wspr = false;

    WsprTransmitter::SimulatedRuntimeConfig failing;
    failing.fail_event = 0;
    fixture.select(failing);
    index = 1;
    auto second = prepared();
    commit_execution_request(second, {}, {}, {}, {{2, 2}, 2});
    transmitter_start_async();
    fixture.wait(2);
    wait_head(fixture.store, 6);

    const auto outcomes = terminals(fixture.store);
    assert(outcomes.size() == 2 && outcomes[0].context.run == outcomes[1].context.run);
    assert(outcomes[0].context.frame == (FramePlan{1, 2}) && outcomes[1].context.frame == (FramePlan{2, 2}));
    assert(outcomes[0].context.wspr.value->callsign.value->view() == "AA0NT/12");
    assert(outcomes[1].context.wspr.value->callsign.value->view() == "AA0NT/12");
    assert(outcomes[0].terminal.outcome == Outcome::Complete &&
           outcomes[1].terminal.outcome == Outcome::Unknown &&
           outcomes[1].terminal.source == SourceOutcome::Failed);
    assert(fixture.has_trace_event("execution_failure"));
}

void verify_simulator_failure(WsprTransmitter::SimulatedRuntimeConfig injected, std::string_view trace_kind)
{
    Fixture fixture(ModeType::QRSS);
    fixture.select(injected);
    assert(start_non_wspr_transmission_now(config));
    fixture.wait(1);
    wait_head(fixture.store, 3);
    const auto outcomes = terminals(fixture.store);
    assert(outcomes.size() == 1 && outcomes[0].terminal.outcome == Outcome::Unknown &&
           outcomes[0].terminal.source == SourceOutcome::Failed &&
           outcomes[0].terminal.reason == Reason::ExecutionOrCleanupFailed);
    assert(fixture.has_trace_event(trace_kind));
}
#endif
} // namespace

int main(int argc, char **argv)
{
    if (argc == 2 && std::string_view(argv[1]) == "--correction-records") {
        verify_correction_sources(&std::cout);
        return 0;
    }
    verify_correction_sources(nullptr);
    verify_store();
    verify_frame_selectors();
    verify_replay_bounds();
    verify_snapshot_consistency();
    verify_unbound_evidence();
    verify_fenced_native_terminal();
    wsprrypi::TransmissionRequest tone;
    tone.mode = wsprrypi::TransmissionMode::TONE;
    tone.output.backend = BackendKind::SIMULATED;
    assert(!capture_context(tone, {}, {}, nullptr));
#if WSPRRYPI_BACKEND_SIMULATED
    verify_qrss();
    verify_skip();
    verify_launch_refusal();
    verify_cancelled_before_launch();
    verify_scheduler_single_frame();
    verify_scheduler_pair("AA0NT/Q", "AA0NT/00", "2540b8d23001a", 17920);
    verify_scheduler_pair("AA0NT/00", "AA0NT/Q", "2540b8d1b3b9a", 13943);
    verify_partial_pair();
    WsprTransmitter::SimulatedRuntimeConfig cancelled;
    cancelled.cancel_event = 0;
    verify_simulator_failure(cancelled, "cancelled");
    WsprTransmitter::SimulatedRuntimeConfig cleanup;
    cleanup.fail_cleanup = true;
    verify_simulator_failure(cleanup, "cleanup_failure");
    transmitter_shutdown_for_process_exit();
#endif
    std::cout << "History observation store and native simulator paths passed\n";
}
