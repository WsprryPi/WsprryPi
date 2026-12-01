/**
 * @file transmitter_runtime_bridge.cpp
 * @brief Adapts scheduler operations to the concrete transmitter runtime.
 */

#include "transmitter_runtime_bridge.hpp"
#include "pi_band_selector_domain.hpp"
#include "pi_band_selector_hardware.hpp"

#include "wspr_transmit.hpp"
#include "wtp_pi_control.hpp"
#include "logging.hpp"
#include "scheduling.hpp"
#include "history_observation_context.hpp"
#include "native_recurrence.hpp"
#include <mutex>
#include <stdexcept>
#include <utility>

namespace {
std::mutex callback_mutex;
TransmitterRuntimeCallback runtime_callback;

namespace history = wsprrypi::history;
std::atomic<history::Store *> history_store{};
std::atomic<history::Generation> active_observation{};
std::atomic<std::uint64_t> preparation_revision{};
std::atomic<bool> preparation_exhausted{false};
thread_local history::Generation callback_observation{};

struct PreparedHistory {
    std::uint64_t revision;
    history::Context context;
    TransmitterRuntimeCallback callback;
    std::uint64_t pair_binding;
};
std::mutex preparation_mutex;
std::optional<PreparedHistory> prepared_history;

struct DirectHistoryCallback {
    using Function = decltype(&transmitter_cb);
    Function target;
    history::Generation observation;

    void operator()(WsprTransmissionCallbackEvent event, WsprTransmitLogLevel level,
                    const std::string &message, double value) const
    {
        transmitter_with_history_generation(observation, target, event, level, message, value);
    }
};

void retire_history(history::Store &store, bool launch_refused = false) noexcept
{
    if (const auto generation = active_observation.exchange(0, std::memory_order_acq_rel))
        store.retire(generation, launch_refused);
}

std::uint64_t fence_history(history::Store &store) noexcept
{
    const auto revision = preparation_revision.fetch_add(1, std::memory_order_acq_rel) + 1;
    retire_history(store);
    if (!revision)
    {
        preparation_exhausted.store(true, std::memory_order_release);
        store.note_loss();
    }
    return revision;
}

void stage_history(history::Store &store, std::uint64_t revision, history::Context context,
                   TransmitterRuntimeCallback callback, std::uint64_t pair_binding = 0) noexcept
{
    std::unique_lock lock(preparation_mutex, std::try_to_lock);
    if (!lock.owns_lock() || revision != preparation_revision.load(std::memory_order_acquire))
    {
        store.note_loss();
        return;
    }
    prepared_history = PreparedHistory{revision, context, std::move(callback), pair_binding};
}

void arm_history(history::Store &store) noexcept
{
    std::optional<PreparedHistory> candidate;
    {
        std::unique_lock lock(preparation_mutex, std::try_to_lock);
        if (!lock.owns_lock())
        {
            store.note_loss();
            return;
        }
        candidate = std::move(prepared_history);
        prepared_history.reset();
    }
    if (!candidate || candidate->revision != preparation_revision.load(std::memory_order_acquire) ||
        preparation_exhausted.load(std::memory_order_acquire))
        return;

    auto &callback = candidate->callback;
    const auto *direct = callback.target<DirectHistoryCallback::Function>();
    if (!direct && !wsprrypi::bind_native_history_generation(callback, 0))
    {
        store.note_loss();
        return;
    }
    const auto generation = store.admit(candidate->context, candidate->pair_binding);
    if (!generation)
        return;
    active_observation.store(generation, std::memory_order_release);
    if (candidate->revision != preparation_revision.load(std::memory_order_acquire))
    {
        auto expected = generation;
        if (active_observation.compare_exchange_strong(expected, 0))
            store.retire(generation);
        return;
    }
    try
    {
        if (direct)
            callback = DirectHistoryCallback{*direct, generation};
        else
            wsprrypi::bind_native_history_generation(callback, generation);
        wsprTransmitter.setTransmissionCallbacks(std::move(callback));
    }
    catch (...)
    {
        retire_history(store);
        store.note_loss();
    }
}
} // namespace

WsprTransmitState transmitter_state() noexcept
{
    return wsprTransmitter.getState();
}

std::string transmitter_state_string_lower(WsprTransmitState state)
{
    return wsprTransmitter.stateToStringLower(state);
}

bool transmitter_active_execution_is_tone() noexcept
{
    return wsprTransmitter.activeExecutionIsTone();
}

TransmitterRuntimeStatus transmitter_runtime_status()
{
    const auto status = wsprTransmitter.runtimeExecutionStatusSnapshot();
    return {status.mode, status.cw_message, status.cw_active_char_index};
}

std::string transmitter_reload_defer_debug_state()
{
    return wsprTransmitter.reloadDeferDebugState();
}

void transmitter_clear_execution_state_after_stop() noexcept
{
    wsprTransmitter.clearExecutionStateAfterStop();
}

void transmitter_configure_execution(const TransmissionRequest &request, wsprrypi::BackendKind skip_backend)
{
    wsprrypi::pi_selector::require_local_admission();
    auto *store = history_store.load(std::memory_order_acquire);
    const auto revision = store ? fence_history(*store) : 0;
    auto callback = transmitter_callbacks();
    if (store && request.isSkipWindow())
    {
        wsprrypi::TransmissionRequest skip;
        skip.output.backend = skip_backend;
        const auto context = history::capture_context(skip, request, {}, nullptr);
        if (context)
        {
            try { wsprTransmitter.setTransmissionCallbacks(callback); }
            catch (...)
            {
                store->note_loss();
                wsprTransmitter.setTransmissionCallbacks(std::move(callback));
            }
            wsprTransmitter.configureExecution(request);
            if (callback)
                stage_history(*store, revision, *context, std::move(callback));
            return;
        }
    }
    wsprTransmitter.setTransmissionCallbacks(std::move(callback));
    wsprTransmitter.configureExecution(request);
}

void transmitter_configure_execution(
    const wsprrypi::TransmissionRequest &request,
    const TransmissionRequest &legacy_request, std::function<bool()> launch_guard,
    TransmitterRuntimeCallback callback, history::OwnerFrame frame,
    const WsprRuntimeStatusSnapshot::GpioCorrectionProvenance *correction)
{
    wsprrypi::pi_selector::require_local_admission();
    auto *store = history_store.load(std::memory_order_acquire);
    const auto revision = store ? fence_history(*store) : 0;
    if (!callback)
        callback = transmitter_callbacks();
    const auto context = store ? history::capture_context(request, legacy_request, frame.frame, correction)
                               : std::nullopt;
    TransmitterRuntimeCallback observation_callback;
    if (context)
    {
        try { observation_callback = callback; }
        catch (...) { store->note_loss(); }
    }
    wsprTransmitter.setTransmissionCallbacks(std::move(callback));
    wsprTransmitter.configureExecution(request, legacy_request, std::move(launch_guard));
    if (context && observation_callback)
        stage_history(*store, revision, *context, std::move(observation_callback), frame.pair_binding);
}
TransmitterRuntimeCallback transmitter_callbacks(){std::lock_guard lock(callback_mutex);return runtime_callback;}

wsprrypi::StartupQuiesceResult transmitter_quiesce_for_startup()
{
    return wsprTransmitter.quiesceForStartup();
}

void transmitter_set_thread_scheduling(int policy, int priority)
{
    wsprTransmitter.setThreadScheduling(policy, priority);
}

void transmitter_set_callbacks(TransmitterRuntimeCallback callback)
{
    { std::lock_guard lock(callback_mutex); runtime_callback = callback; }
    wsprTransmitter.setTransmissionCallbacks(std::move(callback));
}

std::string transmitter_format_frequency_mhz(double frequency_hz)
{
    return WsprTransmitter::formatFrequencyMHz(frequency_hz);
}

void transmitter_start_async()
{
    wsprrypi::pi_selector::require_local_admission();
    auto *store = history_store.load(std::memory_order_acquire);
    if (store)
        arm_history(*store);
    if (!wtp_pi_begin_scheduled())
    {
        if (store)
            retire_history(*store, true);
        throw std::runtime_error("Local output is not available for transmission");
    }
    try {
        // A save may have acquired the configuration gate since the first check.
        wsprrypi::pi_selector::require_local_admission();
        wsprTransmitter.startAsync();
    } catch (...) {
        if (store)
            fence_history(*store);
        wsprTransmitter.stopAndJoin();
        wtp_pi_end_scheduled(transmitter_output_inactive_confirmed());
        throw;
    }
}

wsprrypi::CleanupResult transmitter_stop_and_join()
{
    if (auto *store = history_store.load(std::memory_order_acquire))
        fence_history(*store);
    wsprTransmitter.stopAndJoin();
    wtp_pi_end_scheduled(transmitter_output_inactive_confirmed());
    return wsprTransmitter.lastCleanupResult();
}

bool transmitter_output_inactive_confirmed() noexcept
{
    return wsprTransmitter.lastCleanupResult().ok &&
           wsprTransmitter.getState() != WsprTransmitState::TRANSMITTING;
}

void transmitter_shutdown_for_process_exit()
{
    wsprrypi::pi_selector::cancel_output();
    wsprTransmitter.shutdownForProcessExit();
    wsprrypi::pi_selector::shutdown_outputs(transmitter_output_inactive_confirmed());
    if (auto *store = history_store.load(std::memory_order_acquire))
        fence_history(*store);
    wtp_pi_end_scheduled(transmitter_output_inactive_confirmed());
}

void transmitter_clear_soft_off() noexcept
{
    wsprTransmitter.clearSoftOff();
}

void transmitter_poll_events() {}

void transmitter_set_history_store(history::Store *store) noexcept
{
    std::lock_guard lock(preparation_mutex);
    prepared_history.reset();
    active_observation.store(0, std::memory_order_release);
    history_store.store(store, std::memory_order_release);
}

void transmitter_with_history_generation(
    history::Generation generation, const TransmitterRuntimeCallback &callback,
    WsprTransmissionCallbackEvent event, WsprTransmitLogLevel level, const std::string &message, double value)
{
    struct Scope {
        history::Generation previous;
        ~Scope() { callback_observation = previous; }
    } scope{std::exchange(callback_observation, generation)};
    callback(event, level, message, value);
}

history::Time transmitter_history_start_time() noexcept
{
    if (callback_observation)
        if (auto *store = history_store.load(std::memory_order_acquire))
            return store->now();
    return {};
}

void transmitter_history_start(history::Time observed, history::Selector selector) noexcept
{
    if (callback_observation)
        if (auto *store = history_store.load(std::memory_order_acquire))
            store->started(callback_observation, WsprTransmitter::callbackScheduledStartNs(), selector, observed);
}

void transmitter_history_callback_fenced(
    history::Generation generation, WsprTransmissionCallbackEvent event) noexcept
{
    if (auto *store = history_store.load(std::memory_order_acquire))
    {
        using Event = WsprTransmissionCallbackEvent;
        using Source = history::SourceOutcome;
        Source source;
        switch (event)
        {
        case Event::STARTING: source = Source::Unavailable; break;
        case Event::COMPLETE: source = Source::Complete; break;
        case Event::FAILED: source = Source::Failed; break;
        case Event::CANCELLED: source = Source::Cancelled; break;
        case Event::SKIPPED: source = Source::Skipped; break;
        default: return;
        }
        if (source == Source::Unavailable)
            store->note_loss();
        else
            store->terminal(generation, {source, history::Cleanup::Unavailable}, false);
        auto expected = generation;
        if (active_observation.compare_exchange_strong(expected, 0))
            store->retire(generation);
    }
}

void transmitter_history_output_replaced() noexcept
{
    if (auto *store = history_store.load(std::memory_order_acquire))
    {
        const auto generation = active_observation.load(std::memory_order_acquire);
        if (generation && generation != callback_observation)
            fence_history(*store);
    }
}

void transmitter_history_terminal(history::SourceOutcome source, bool scheduler_clean) noexcept
{
    if (callback_observation)
        if (auto *store = history_store.load(std::memory_order_acquire))
            store->terminal(callback_observation,
                {source, scheduler_clean ? history::Cleanup::Confirmed : history::Cleanup::Failed},
                callback_observation == active_observation.load(std::memory_order_acquire));
}
