/**
 * @file transmitter_runtime_bridge.hpp
 * @brief Narrow scheduler-facing access to the concrete transmitter runtime.
 */

#ifndef TRANSMITTER_RUNTIME_BRIDGE_HPP
#define TRANSMITTER_RUNTIME_BRIDGE_HPP

#include "transmission_backend.hpp"
#include "transmission_request.hpp"
#include "wspr_transmit_types.hpp"
#include "history_observation.hpp"
#include "scheduling.hpp"

#include <functional>
#include <string>

struct TransmitterRuntimeStatus
{
    wsprrypi::TransmissionMode mode{wsprrypi::TransmissionMode::WSPR};
    std::string cw_message;
    int cw_active_char_index{-1};
};

using TransmitterRuntimeCallback = std::function<void(
    WsprTransmissionCallbackEvent,
    WsprTransmitLogLevel,
    const std::string &,
    double)>;

WsprTransmitState transmitter_state() noexcept;
std::string transmitter_state_string_lower(WsprTransmitState state);
bool transmitter_active_execution_is_tone() noexcept;
TransmitterRuntimeStatus transmitter_runtime_status();
std::string transmitter_reload_defer_debug_state();
void transmitter_clear_execution_state_after_stop() noexcept;
void transmitter_configure_execution(
    const TransmissionRequest &request,
    wsprrypi::BackendKind skip_backend = wsprrypi::BackendKind::WTP);
void transmitter_configure_execution(
    const wsprrypi::TransmissionRequest &request,
    const TransmissionRequest &legacy_request,
    std::function<bool()> launch_guard = {}, TransmitterRuntimeCallback callback = {},
    wsprrypi::history::OwnerFrame frame = {},
    const WsprRuntimeStatusSnapshot::GpioCorrectionProvenance *correction = nullptr);
TransmitterRuntimeCallback transmitter_callbacks();
wsprrypi::StartupQuiesceResult transmitter_quiesce_for_startup();
void transmitter_set_thread_scheduling(int policy, int priority);
void transmitter_set_callbacks(TransmitterRuntimeCallback callback);
std::string transmitter_format_frequency_mhz(double frequency_hz);
void transmitter_start_async();
wsprrypi::CleanupResult transmitter_stop_and_join();
bool transmitter_output_inactive_confirmed() noexcept;
void transmitter_shutdown_for_process_exit();
void transmitter_clear_soft_off() noexcept;
void transmitter_poll_events();

// Observation is attached by the backend owner before admission and detached
// after transmitter callbacks are quiescent.
void transmitter_set_history_store(wsprrypi::history::Store *) noexcept;
namespace wsprrypi::testing {
inline void select_native_history_store(history::Store *store) noexcept
{
    transmitter_set_history_store(store);
}
}
wsprrypi::history::Time transmitter_history_start_time() noexcept;
void transmitter_history_start(wsprrypi::history::Time, wsprrypi::history::Selector) noexcept;
void transmitter_history_callback_fenced(
    wsprrypi::history::Generation, WsprTransmissionCallbackEvent) noexcept;
void transmitter_history_output_replaced() noexcept;
void transmitter_history_terminal(wsprrypi::history::SourceOutcome, bool scheduler_clean) noexcept;
void transmitter_with_history_generation(
    wsprrypi::history::Generation, const TransmitterRuntimeCallback &,
    WsprTransmissionCallbackEvent, WsprTransmitLogLevel, const std::string &, double);

#endif // TRANSMITTER_RUNTIME_BRIDGE_HPP
