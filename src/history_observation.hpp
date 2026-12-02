// SPDX-License-Identifier: MIT
#pragma once

#include "transmission_request.hpp"
#include "history_publication.hpp"
#include <memory>

#include <array>
#include <atomic>
#include <condition_variable>
#include <cstdint>
#include <mutex>
#include <optional>
#include <string_view>
#include <vector>
#ifdef _WIN32
#include <thread>
#else
#include <pthread.h>
#endif

namespace wsprrypi::history {
using Generation = std::uint64_t;
using ExecutorId = std::array<char, 32>;

enum class Unavailable { NotCaptured, NotApplicable, NotEncoded, OutOfRange };

template <typename T>
struct Field {
    std::optional<T> value;
    Unavailable reason = Unavailable::NotCaptured;
    bool operator==(const Field &) const = default;
};

template <std::size_t Size>
struct Text {
    std::array<char, Size> bytes{};
    std::uint8_t length{};
    std::string_view view() const noexcept { return {bytes.data(), length}; }
    bool operator==(const Text &) const = default;
};

struct ClockReading {
    std::uint64_t ns;
    std::uint64_t resolution_ns;
    bool operator==(const ClockReading &) const = default;
};

struct Time {
    std::optional<ClockReading> realtime;
    std::optional<ClockReading> monotonic;
    bool operator==(const Time &) const = default;
};

struct FramePlan {
    std::size_t index = 1;
    std::size_t count = 1;
    bool operator==(const FramePlan &) const = default;
};
struct OwnerFrame {
    FramePlan frame;
    std::uint64_t pair_binding{};
};

enum class WsprPlan { Type1, Type2, Type3, Paired };
struct WsprContext {
    WsprPlan plan{};
    Field<Text<17>> callsign;
    Field<Text<6>> locator;
    Field<Text<17>> frame_callsign;
    Field<Text<6>> frame_locator;
    Field<std::uint64_t> payload50;
    Field<Text<17>> alternate_call;
    Field<std::uint16_t> call_hash;
    Field<int> advertised_dbm;
    Field<std::uint64_t> dial_nhz;
    Field<std::int64_t> placement_nhz;
    bool operator==(const WsprContext &) const = default;
};

enum class CorrectionMode { FixedManual, QualifiedEstimate, StaleEstimate, Uncalibrated };
enum class CorrectionSource { Unknown, Manual, HostClock, DirectRp1Pps, Uncalibrated };
enum class ClockParent { PllD, Oscillator, PllSys };
struct GpioCorrection {
    double intrinsic_ppm;
    double additional_ppm;
    double effective_ppm;
    double selected_component_ppm;
    double residual_ppm;
    CorrectionMode mode;
    Field<ClockParent> parent;
    Field<std::uint64_t> nominal_parent_hz;
    Field<std::uint64_t> reference_observed_utc_s;
    CorrectionSource source = CorrectionSource::Unknown;
    bool operator==(const GpioCorrection &) const = default;
};
struct Correction {
    double input_ppm;
    Field<GpioCorrection> gpio;
    bool operator==(const Correction &) const = default;
};

struct Context {
    ExecutorId executor{};
    std::uint64_t run{};
    FramePlan frame;
    TransmissionMode mode = TransmissionMode::WSPR;
    BackendKind backend = BackendKind::SIMULATED;
    bool skip_window{};
    Field<HardwareProfile> profile;
    Time accepted_observed;
    Field<std::uint64_t> planned_start_utc_ns;
    Field<std::uint64_t> frequency_nhz;
    Field<WsprContext> wspr;
    Field<Correction> correction;
    bool operator==(const Context &) const = default;
};

enum class SourceOutcome { Complete, Skipped, Cancelled, Failed, Unavailable };
enum class Outcome { Complete, Skipped, Cancelled, Failed, NotExecuted, Unknown, Conflict };
enum class Cleanup { Confirmed, Failed, Unavailable, NotRequired };
enum class Reason {
    Confirmed, SkipWindow, Stopped, SchedulerCleanupFailed, ExecutionOrCleanupFailed,
    LaunchRefused, StoppedBeforeStart, AttributionUnavailable, ContradictoryTerminal
};
enum class Loss { InvalidObservation, AttributionLost, OversizedObservation };

struct TerminalEvidence {
    SourceOutcome source;
    Cleanup scheduler_cleanup;
    bool operator==(const TerminalEvidence &) const = default;
};

struct Selector {
    enum State { Unknown, None, Selected } state = Unknown;
    int gpio{};
    bool high{};
};
struct Terminal {
    Outcome outcome{};
    SourceOutcome source{};
    Reason reason{};
    Cleanup cleanup{};
    std::optional<Time> start_observed;
    Time terminal_observed;
    Selector selector{};
};

enum class RecordKind { Admitted, Started, Terminal, Loss };
struct Record {
    std::uint64_t sequence{};
    RecordKind kind{};
    Context context;
    Terminal terminal;
    Loss loss{};
};

struct Position {
    std::array<std::uint8_t, 16> boot{};
    std::array<std::uint8_t, 8> epoch{};
    std::uint32_t policy = 1;
    std::uint64_t sequence{};
    bool operator==(const Position &) const = default;
};

struct Window {
    Position oldest_start;
    Position head;
    std::uint64_t loss_epoch{};
    bool unknown_loss_range{};
};

enum class ReadStatus { Ready, BootChanged, PolicyChanged, StreamChanged, Expired, Future, Exhausted };
struct Page {
    Window window;
    ReadStatus status = ReadStatus::Ready;
    std::optional<Position> next;
    bool more{};
    std::vector<Record> records;
    std::vector<std::string> encoded;
};

enum class SnapshotStatus { Ready, Pending, Uncertain };
struct Snapshot {
    Window window;
    SnapshotStatus status = SnapshotStatus::Ready;
    std::optional<Context> active;
    bool started{};
};

class Store {
public:
    static constexpr std::size_t handoff_capacity = 64;
    static constexpr std::size_t replay_capacity = 256;
    static constexpr std::size_t page_capacity = 32;
    static constexpr std::size_t publisher_stack_bytes = 256 * 1024;

    explicit Store(std::string_view executor, std::shared_ptr<NativeJournal> journal = {});
    std::string_view process_boot() const noexcept { return process_; }
    ~Store();
    Store(const Store &) = delete;
    Store &operator=(const Store &) = delete;

    Generation admit(Context, std::uint64_t pair_binding = 0) noexcept;
    Time now() const noexcept;
    void started(Generation, std::int64_t scheduled_start_ns = 0, Selector = {}, std::optional<Time> observed = {}) noexcept;
    void terminal(Generation, TerminalEvidence, bool current) noexcept;
    void retire(Generation, bool launch_refused = false) noexcept;
    void note_loss() noexcept;

    Page read(const Position &) const;
    Snapshot snapshot() const;
    std::string_view executor_id() const noexcept { return {executor_.data(), executor_.size()}; }

private:
    enum class Action { Admit, Start, Terminal, Retire, Refuse };
    struct Input {
        Action action;
        Selector selector{};
        Generation generation{};
        Context context;
        Time time;
        TerminalEvidence evidence{SourceOutcome::Unavailable, Cleanup::Unavailable};
        bool current{};
        std::uint64_t pair_binding{};
        std::uint64_t loss_revision{};
    };
    struct Slot {
        Input input{};
        std::atomic<bool> ready{false};
    };
    struct Entry {
        Record record;
        Generation generation{};
        TerminalEvidence evidence{SourceOutcome::Unavailable, Cleanup::Unavailable};
    };
    struct Active {
        Generation generation;
        Context context;
        std::optional<Time> start;
        std::uint64_t loss_epoch;
        std::uint64_t loss_revision;
        bool repeated_start{};
        Selector selector{};
    };
    struct Pair {
        std::uint64_t run;
        std::uint64_t binding;
    };

    bool offer(const Input &) noexcept;
    void run() noexcept;
    void apply(const Input &);
    void append(Entry);
    void publish_loss(Loss, bool uncertain = false);
    Window window() const;
    Snapshot snapshot_locked() const;
    bool publication_exhausted() const noexcept;
    friend struct StoreTestAccess;

    ExecutorId executor_{};
    Position identity_;
    std::string process_;
    std::shared_ptr<NativeJournal> journal_;
    std::vector<NativePublication> staged_;
    bool storage_failed_{};
    std::uint64_t realtime_resolution_{};
    std::uint64_t monotonic_resolution_{};

    std::mutex wake_mutex_;
    std::condition_variable wake_;
    std::array<Slot, handoff_capacity> inbox_{};
    std::atomic<std::uint64_t> reserved_{0};
    std::atomic<std::uint64_t> consumed_{0};
    std::atomic<bool> stopping_{false};
    std::atomic<bool> pending_loss_{false};
    std::atomic<std::uint64_t> loss_revision_{0};

    mutable std::mutex replay_mutex_;
    std::array<Entry, replay_capacity> replay_{};
    std::size_t replay_first_{};
    std::size_t replay_size_{};
    std::uint64_t head_{};
    std::uint64_t loss_epoch_{};
    bool unknown_range_{};
    bool baseline_uncertain_{};
    std::optional<Active> active_;
    std::optional<Pair> pair_;
#ifdef _WIN32
    std::thread publisher_;
#else
    pthread_t publisher_{};
#endif
};
} // namespace wsprrypi::history
