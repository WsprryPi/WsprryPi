// SPDX-License-Identifier: MIT
#include "history_observation.hpp"

#include "native_random.hpp"

#include <algorithm>
#include <chrono>
#include <limits>
#include <stdexcept>
#include <system_error>
#ifndef _WIN32
#include <time.h>
#endif

namespace wsprrypi::history {
namespace {
std::atomic<Generation> generation_source{0};
constexpr auto exhausted = std::numeric_limits<std::uint64_t>::max();

std::uint64_t next_loss(std::uint64_t epoch) noexcept
{
    return epoch == exhausted ? epoch : epoch + 1;
}

#ifndef _WIN32
constexpr std::uint64_t ns_per_second = 1'000'000'000;

std::optional<std::uint64_t> nanoseconds(const timespec &time) noexcept
{
    if (time.tv_sec < 0 || time.tv_nsec < 0 ||
        static_cast<std::uint64_t>(time.tv_nsec) >= ns_per_second)
        return {};
    const auto seconds = static_cast<std::uint64_t>(time.tv_sec);
    const auto remainder = static_cast<std::uint64_t>(time.tv_nsec);
    if (seconds > (exhausted - remainder) / ns_per_second)
        return {};
    return seconds * ns_per_second + remainder;
}

std::uint64_t resolution(clockid_t clock) noexcept
{
    timespec value{};
    return ::clock_getres(clock, &value) == 0 ? nanoseconds(value).value_or(0) : 0;
}

std::optional<ClockReading> sample(clockid_t clock, std::uint64_t grain) noexcept
{
    timespec value{};
    if (grain && ::clock_gettime(clock, &value) == 0)
        if (const auto ns = nanoseconds(value))
            return ClockReading{*ns, grain};
    return {};
}
#endif
} // namespace

Store::Store(std::string_view executor)
{
    static_assert(sizeof(Input) <= 1024);
    static_assert(sizeof(Entry) * replay_capacity <= 4 * 1024 * 1024);
    // The closed major-1 schema's compact record ceiling also fits every slot.
    static_assert(2800 * replay_capacity <= 4 * 1024 * 1024);
    if (executor.size() != executor_.size() ||
        executor.find_first_not_of("0123456789abcdef") != std::string_view::npos)
        throw std::invalid_argument("Invalid history executor identity");
    if (!generation_source.is_lock_free() || !reserved_.is_lock_free() ||
        !consumed_.is_lock_free() || !loss_revision_.is_lock_free())
        throw std::runtime_error("Lock-free observation counters are unavailable");
    std::copy(executor.begin(), executor.end(), executor_.begin());
    native_random(identity_.boot);
    native_random(identity_.epoch);
#ifndef _WIN32
    realtime_resolution_ = resolution(CLOCK_REALTIME);
    monotonic_resolution_ = resolution(CLOCK_MONOTONIC);
    pthread_attr_t attributes;
    if (const int error = ::pthread_attr_init(&attributes))
        throw std::system_error(error, std::generic_category(), "History publisher attributes");
    int error = ::pthread_attr_setstacksize(&attributes, publisher_stack_bytes);
    if (!error)
        error = ::pthread_create(&publisher_, &attributes, [](void *owner) -> void * {
            static_cast<Store *>(owner)->run();
            return nullptr;
        }, this);
    ::pthread_attr_destroy(&attributes);
    if (error)
        throw std::system_error(error, std::generic_category(), "History publisher startup");
#else
    publisher_ = std::thread(&Store::run, this);
#endif
}

Store::~Store()
{
    stopping_.store(true, std::memory_order_release);
    wake_.notify_one();
#ifndef _WIN32
    ::pthread_join(publisher_, nullptr);
#else
    publisher_.join();
#endif
}

Time Store::now() const noexcept
{
#ifndef _WIN32
    return {sample(CLOCK_REALTIME, realtime_resolution_),
            sample(CLOCK_MONOTONIC, monotonic_resolution_)};
#else
    return {};
#endif
}

void Store::note_loss() noexcept
{
    auto revision = loss_revision_.load(std::memory_order_relaxed);
    if (revision != exhausted)
        // A failed exchange already observes another producer's loss.
        loss_revision_.compare_exchange_strong(revision, revision + 1, std::memory_order_release);
    pending_loss_.store(true, std::memory_order_release);
    wake_.notify_one();
}

bool Store::offer(const Input &input) noexcept
{
    const auto consumed = consumed_.load(std::memory_order_acquire);
    auto ticket = reserved_.load(std::memory_order_relaxed);
    if (ticket == exhausted || ticket - consumed >= handoff_capacity ||
        !reserved_.compare_exchange_strong(ticket, ticket + 1, std::memory_order_acq_rel))
    {
        note_loss();
        return false;
    }
    // A slot cannot be reused until the sole publisher has applied its
    // input and advanced consumed_. Only this reservation writes the slot.
    auto &slot = inbox_[ticket % handoff_capacity];
    slot.input = input;
    slot.ready.store(true, std::memory_order_release);
    wake_.notify_one();
    return true;
}

Generation Store::admit(Context context, std::uint64_t pair_binding) noexcept
{
    auto previous = generation_source.load(std::memory_order_relaxed);
    if (previous == exhausted ||
        !generation_source.compare_exchange_strong(previous, previous + 1, std::memory_order_relaxed))
    {
        note_loss();
        return 0;
    }
    context.executor = executor_;
    context.accepted_observed = now();
    Input input{.action = Action::Admit, .generation = previous + 1, .context = context, .time = {},
                .pair_binding = pair_binding, .loss_revision = loss_revision_.load(std::memory_order_acquire)};
    return offer(input) ? input.generation : 0;
}

void Store::started(Generation generation, std::int64_t scheduled_start_ns, Selector selector, std::optional<Time> observed) noexcept
{
    Input input{.action = Action::Start, .selector = selector, .generation = generation, .context = {}, .time = observed ? *observed : now()};
    if (scheduled_start_ns > 0)
        input.context.planned_start_utc_ns.value = static_cast<std::uint64_t>(scheduled_start_ns);
    offer(input);
}

void Store::terminal(Generation generation, TerminalEvidence evidence, bool current) noexcept
{
    offer({.action = Action::Terminal, .generation = generation, .context = {}, .time = now(),
           .evidence = evidence, .current = current,
           .loss_revision = loss_revision_.load(std::memory_order_acquire)});
}

void Store::retire(Generation generation, bool launch_refused) noexcept
{
    offer({.action = launch_refused ? Action::Refuse : Action::Retire, .generation = generation,
           .context = {}, .time = now()});
}

void Store::run() noexcept
{
    for (;;)
    {
        const auto ticket = consumed_.load(std::memory_order_relaxed);
        auto &slot = inbox_[ticket % handoff_capacity];
        const bool ready = slot.ready.load(std::memory_order_acquire);
        if (ready || pending_loss_.load(std::memory_order_acquire))
        {
            std::lock_guard lock(replay_mutex_);
            if (pending_loss_.exchange(false, std::memory_order_acq_rel))
            {
                loss_epoch_ = next_loss(loss_epoch_);
                unknown_range_ = true;
                baseline_uncertain_ = true;
            }
            if (ready)
            {
                apply(slot.input);
                slot.ready.store(false, std::memory_order_relaxed);
                consumed_.store(ticket + 1, std::memory_order_release);
            }
            continue;
        }
        // The owner detaches only after callbacks can no longer submit. Poll
        // as a backstop since producers never take the waiter's mutex.
        if (stopping_.load(std::memory_order_acquire) &&
            ticket == reserved_.load(std::memory_order_acquire))
            return;
        std::unique_lock lock(wake_mutex_);
        wake_.wait_for(lock, std::chrono::milliseconds(10), [&] {
            return slot.ready.load(std::memory_order_acquire) ||
                   pending_loss_.load(std::memory_order_acquire) ||
                   stopping_.load(std::memory_order_acquire);
        });
    }
}

void Store::append(Entry entry) noexcept
{
    if (head_ == exhausted)
    {
        baseline_uncertain_ = true;
        return;
    }
    entry.record.sequence = ++head_;
    if (replay_size_ == replay_capacity)
    {
        replay_[replay_first_] = entry;
        replay_first_ = (replay_first_ + 1) % replay_capacity;
        return;
    }
    replay_[(replay_first_ + replay_size_) % replay_capacity] = entry;
    ++replay_size_;
}

void Store::publish_loss(Loss reason, bool uncertain) noexcept
{
    loss_epoch_ = next_loss(loss_epoch_);
    baseline_uncertain_ |= uncertain;
    Record record;
    record.kind = RecordKind::Loss;
    record.loss = reason;
    append({.record = record});
}

void Store::apply(const Input &input) noexcept
{
    if (input.action == Action::Admit)
    {
        auto context = input.context;
        if (active_)
        {
            // A dropped retirement cannot let a later admission reuse the old key.
            publish_loss(Loss::AttributionLost, true);
            active_.reset();
        }
        const bool linked = pair_ && pair_->binding == input.pair_binding;
        if (context.frame.index == 0 || context.frame.index > context.frame.count ||
            context.frame.count > 2 ||
            (context.frame.count == 2 && (!input.pair_binding || context.mode != TransmissionMode::WSPR)) ||
            (context.frame.index == 2 && !linked))
        {
            publish_loss(Loss::InvalidObservation, true);
            pair_.reset();
            return;
        }
        context.run = context.frame.index == 2 ? pair_->run : input.generation;
        pair_.reset();
        if (context.frame.index == 1 && context.frame.count == 2)
            pair_ = Pair{context.run, input.pair_binding};
        active_ = Active{input.generation, context, {}, loss_epoch_, input.loss_revision};
        Record record;
        record.kind = RecordKind::Admitted;
        record.context = context;
        append({.record = record, .generation = input.generation});
        return;
    }

    if (!active_ || active_->generation != input.generation)
    {
        if (input.action == Action::Retire || input.action == Action::Refuse)
            return; // A published terminal already ended this generation.
        if (input.action == Action::Terminal)
        {
            for (std::size_t i = replay_size_; i > 0; --i)
            {
                auto &prior = replay_[(replay_first_ + i - 1) % replay_capacity];
                if (prior.generation != input.generation || prior.record.kind != RecordKind::Terminal)
                    continue;
                if (prior.record.terminal.outcome == Outcome::Conflict || prior.evidence == input.evidence ||
                    (!input.current && input.evidence.scheduler_cleanup == Cleanup::Unavailable &&
                     prior.evidence.source == input.evidence.source))
                    return;
                // A retired callback can still contradict the transmitter's
                // outcome for its retained generation. Scheduler cleanup for
                // that callback may belong to the current execution.
                if (prior.evidence.source == SourceOutcome::Unavailable ||
                    input.evidence.source == SourceOutcome::Unavailable ||
                    (!input.current && prior.evidence.source == input.evidence.source))
                    break;
                auto conflict = prior.record;
                conflict.terminal = {Outcome::Conflict, input.evidence.source,
                    Reason::ContradictoryTerminal, Cleanup::Unavailable,
                    prior.record.terminal.start_observed, input.time};
                append({.record = conflict, .generation = input.generation, .evidence = input.evidence});
                return;
            }
        }
        publish_loss(Loss::AttributionLost);
        return;
    }

    if (input.action == Action::Start)
    {
        if (active_->start || active_->context.skip_window)
        {
            // A legacy watchdog can restart the transmitter without requesting
            // a new parent generation. Two starts cannot prove one execution.
            active_->repeated_start = true;
            publish_loss(Loss::AttributionLost, true);
        }
        else
        {
            active_->start = input.time;
            active_->selector = input.selector;
            if (active_->context.wspr.value && !active_->context.planned_start_utc_ns.value &&
                active_->context.planned_start_utc_ns.reason == Unavailable::NotCaptured &&
                input.context.planned_start_utc_ns.value)
                active_->context.planned_start_utc_ns = input.context.planned_start_utc_ns;
            Record record;
            record.kind = RecordKind::Started;
            record.context = active_->context;
            append({.record = record, .generation = input.generation});
        }
        return;
    }

    const auto &evidence = input.evidence;
    Terminal terminal{Outcome::Unknown, evidence.source, Reason::AttributionUnavailable,
                      Cleanup::Unavailable, active_->start, input.time};
    if (input.action == Action::Refuse)
    {
        terminal.outcome = Outcome::NotExecuted;
        terminal.reason = Reason::LaunchRefused;
        terminal.cleanup = Cleanup::NotRequired;
    }
    else if (input.action == Action::Terminal && input.current)
    {
        const bool attributable = !active_->repeated_start &&
            (active_->context.backend != BackendKind::RPI_CLOCK_GPIO ||
             (active_->start && input.loss_revision != exhausted &&
              active_->loss_revision == input.loss_revision));
        if (evidence.scheduler_cleanup == Cleanup::Failed)
        {
            terminal.outcome = Outcome::Failed;
            terminal.reason = Reason::SchedulerCleanupFailed;
            terminal.cleanup = Cleanup::Failed;
        }
        else if (evidence.source == SourceOutcome::Complete &&
                 attributable && !active_->context.skip_window &&
                 evidence.scheduler_cleanup == Cleanup::Confirmed)
        {
            // The bridge binds Complete only to canonical finite execution, whose
            // controller has already confirmed backend cleanup.
            terminal.outcome = Outcome::Complete;
            terminal.reason = Reason::Confirmed;
            terminal.cleanup = Cleanup::Confirmed;
        }
        else if (evidence.source == SourceOutcome::Skipped && active_->context.skip_window)
        {
            terminal.outcome = Outcome::Skipped;
            terminal.reason = Reason::SkipWindow;
            terminal.cleanup = evidence.scheduler_cleanup;
        }
        else if (evidence.source == SourceOutcome::Cancelled)
        {
            const bool before_start = !active_->start && active_->loss_epoch == loss_epoch_ &&
                active_->loss_revision == input.loss_revision && input.loss_revision != exhausted;
            terminal.outcome = before_start ? Outcome::NotExecuted : Outcome::Cancelled;
            terminal.reason = before_start ? Reason::StoppedBeforeStart : Reason::Stopped;
            terminal.cleanup = evidence.scheduler_cleanup;
        }
        else if (evidence.source == SourceOutcome::Failed)
        {
            terminal.reason = Reason::ExecutionOrCleanupFailed;
        }
    }
    Record record;
    record.kind = RecordKind::Terminal;
    record.context = active_->context;
    if (terminal.outcome == Outcome::Complete)
        terminal.selector = active_->selector;
    record.terminal = terminal;
    append({.record = record, .generation = input.generation, .evidence = evidence});
    active_.reset();
}

Window Store::window() const noexcept
{
    auto head = identity_;
    head.sequence = head_;
    auto oldest = head;
    oldest.sequence -= replay_size_;
    const bool pending_loss = pending_loss_.load(std::memory_order_acquire);
    return {oldest, head, pending_loss ? next_loss(loss_epoch_) : loss_epoch_,
            unknown_range_ || pending_loss};
}

Snapshot Store::snapshot() const
{
    std::lock_guard lock(replay_mutex_);
    return snapshot_locked();
}

Snapshot Store::snapshot_locked() const
{
    // The publisher advances consumed under this same lock. A producer may
    // reserve concurrently, so sample reservation before declaring readiness.
    const bool pending = reserved_.load(std::memory_order_acquire) !=
                         consumed_.load(std::memory_order_relaxed);
    Snapshot result{.window = window(), .active = {}};
    if (baseline_uncertain_ || result.window.unknown_loss_range || publication_exhausted())
        result.status = SnapshotStatus::Uncertain;
    else if (pending)
        result.status = SnapshotStatus::Pending;
    else if (active_)
    {
        result.active = active_->context;
        result.started = active_->start.has_value();
    }
    return result;
}

bool Store::publication_exhausted() const noexcept
{
    const auto reserved = reserved_.load(std::memory_order_acquire);
    return head_ == exhausted || (reserved == consumed_.load(std::memory_order_relaxed) &&
        (reserved == exhausted || generation_source.load(std::memory_order_relaxed) == exhausted));
}

Page Store::read(const Position &position) const
{
    Page page;
    page.records.reserve(page_capacity);
    std::lock_guard lock(replay_mutex_);
    page.window = window();
    if (position.policy != identity_.policy)
        page.status = ReadStatus::PolicyChanged;
    else if (position.boot != identity_.boot)
        page.status = ReadStatus::BootChanged;
    else if (position.epoch != identity_.epoch)
        page.status = ReadStatus::StreamChanged;
    else if (position.sequence < page.window.oldest_start.sequence)
        page.status = ReadStatus::Expired;
    else if (position.sequence > head_)
        page.status = ReadStatus::Future;
    else if (position.sequence == head_ && publication_exhausted())
        page.status = ReadStatus::Exhausted;
    if (page.status != ReadStatus::Ready)
        return page;

    const auto offset = static_cast<std::size_t>(position.sequence - page.window.oldest_start.sequence);
    const auto count = std::min(page_capacity, replay_size_ - offset);
    for (std::size_t i = 0; i < count; ++i)
        page.records.push_back(replay_[(replay_first_ + offset + i) % replay_capacity].record);
    page.next = position;
    page.next->sequence += count;
    page.more = page.next->sequence < head_;
    return page;
}

Window Store::reject_record(std::uint64_t sequence, Loss reason)
{
    std::lock_guard lock(replay_mutex_);
    const auto oldest_start = head_ - replay_size_;
    if (sequence > oldest_start && sequence <= head_)
    {
        const auto offset = static_cast<std::size_t>(sequence - oldest_start - 1);
        auto &entry = replay_[(replay_first_ + offset) % replay_capacity];
        if (entry.record.kind != RecordKind::Loss)
        {
            if (active_ && entry.generation == active_->generation)
                baseline_uncertain_ = true;
            Record loss;
            loss.kind = RecordKind::Loss;
            loss.sequence = sequence;
            loss.loss = reason;
            entry = {.record = loss};
            loss_epoch_ = next_loss(loss_epoch_);
            last_wire_rejection_ = std::max(last_wire_rejection_, sequence);
        }
    }
    else if (sequence <= oldest_start && sequence > last_wire_rejection_)
    {
        // The publisher may evict a record while its copied page is encoded.
        // The page still carries the rejected sequence.
        loss_epoch_ = next_loss(loss_epoch_);
        last_wire_rejection_ = sequence;
    }
    return window();
}
} // namespace wsprrypi::history
