// SPDX-License-Identifier: MIT
#include "history_udp/receipts.hpp"

#include <algorithm>
#include <cerrno>
#include <charconv>
#include <filesystem>
#include <fstream>
#ifdef __linux__
#include <sys/timex.h>
#endif
#include <chrono>
#include <limits>
#include <stdexcept>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <unistd.h>
#include <sqlite3.h>

namespace wsprrypi::history_udp {
namespace {

class StorageFault : public std::runtime_error {
public:
    StorageFault() : std::runtime_error("history_receipt_storage_hold") {}
};

void require(bool condition) {
    if (!condition)
        throw StorageFault{};
}

void execute(sqlite3* db, const char* sql) {
    require(sqlite3_exec(db, sql, nullptr, nullptr, nullptr) == SQLITE_OK);
}

class Statement {
public:
    Statement(sqlite3* db, const char* sql) {
        require(sqlite3_prepare_v2(db, sql, -1, &stmt_, nullptr) == SQLITE_OK);
    }
    ~Statement() { sqlite3_finalize(stmt_); }
    Statement(const Statement&) = delete;
    Statement& operator=(const Statement&) = delete;
    void put(int index, std::string_view value) {
        require(sqlite3_bind_text(stmt_, index, value.data(), static_cast<int>(value.size()),
                                  SQLITE_TRANSIENT) == SQLITE_OK);
    }
    void put(int index, std::span<const unsigned char> value) {
        require(sqlite3_bind_blob(stmt_, index, value.data(), static_cast<int>(value.size()),
                                  SQLITE_TRANSIENT) == SQLITE_OK);
    }
    void put(int index, std::uint64_t value) {
        std::array<unsigned char, 8> bytes;
        for (auto it = bytes.rbegin(); it != bytes.rend(); ++it) {
            *it = static_cast<unsigned char>(value);
            value >>= 8;
        }
        put(index, bytes);
    }
    bool row() {
        const auto step = sqlite3_step(stmt_);
        require(step == SQLITE_ROW || step == SQLITE_DONE);
        return step == SQLITE_ROW;
    }
    void done() { require(!row()); }
    void put_position(int index, std::int64_t value) {
        require(sqlite3_bind_int64(stmt_, index, value) == SQLITE_OK);
    }
    std::string string(int index) {
        const auto* text = sqlite3_column_text(stmt_, index);
        const auto size = sqlite3_column_bytes(stmt_, index);
        return text ? std::string(reinterpret_cast<const char*>(text), size) : std::string{};
    }
    std::span<const unsigned char> blob(int index) {
        const auto* bytes = reinterpret_cast<const unsigned char*>(sqlite3_column_blob(stmt_, index));
        return {bytes, static_cast<std::size_t>(sqlite3_column_bytes(stmt_, index))};
    }
    std::uint64_t number(int index) {
        const auto bytes = blob(index);
        require(bytes.size() == 8);
        std::uint64_t result = 0;
        for (auto byte : bytes)
            result = result << 8 | byte;
        return result;
    }
    auto integer(int index) { return sqlite3_column_int64(stmt_, index); }
private:
    sqlite3_stmt* stmt_ = nullptr;
};

class Transaction {
public:
    explicit Transaction(sqlite3* db) : db_(db) { execute(db_, "BEGIN IMMEDIATE"); }
    ~Transaction() { if (active_) (void)sqlite3_exec(db_, "ROLLBACK", nullptr, nullptr, nullptr); }
    void commit(const Receipts::Retention& retention, Receipts::Write write) {
        if (retention.observe_commit)
            retention.observe_commit(write, Receipts::Phase::BeforeCommit);
        commit();
        if (retention.observe_commit)
            retention.observe_commit(write, Receipts::Phase::AfterCommit);
    }
    void commit() {
        execute(db_, "COMMIT");
        active_ = false;
    }
private:
    sqlite3* db_;
    bool active_ = true;
};

constexpr auto schema = R"SQL(
PRAGMA application_id=1464354896;
PRAGMA user_version=1;
CREATE TABLE meta (pi TEXT NOT NULL, incarnation TEXT NOT NULL,
                   fence INTEGER NOT NULL CHECK(fence IN(0,1)));
CREATE TABLE authority (
    pico TEXT PRIMARY KEY, assignment TEXT NOT NULL UNIQUE, operation TEXT NOT NULL,
    epoch BLOB NOT NULL, key BLOB NOT NULL, route BLOB NOT NULL, profile TEXT NOT NULL, ssid TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN('pending','active','retired')),
    generation BLOB NOT NULL, boot TEXT NOT NULL, completion BLOB NOT NULL, gap BLOB NOT NULL);
CREATE TABLE publication (
    position INTEGER PRIMARY KEY AUTOINCREMENT, pico TEXT NOT NULL,
    assignment TEXT NOT NULL, epoch BLOB NOT NULL, boot TEXT NOT NULL,
    sequence BLOB NOT NULL, kind TEXT NOT NULL, occurrence TEXT,
    digest TEXT NOT NULL, payload TEXT NOT NULL,
    UNIQUE(pico,assignment,epoch,boot,sequence,kind));
CREATE UNIQUE INDEX occurrence ON publication(pico,boot,occurrence) WHERE occurrence IS NOT NULL;
CREATE INDEX coverage ON publication(pico,assignment,kind);
)SQL";

// The trial store could skip a position on INSERT ... ON CONFLICT DO NOTHING.
// Above the migrated prefix every committed publication advances both counters once.
constexpr auto retention_schema = R"SQL(
CREATE TABLE lane (
    name TEXT PRIMARY KEY CHECK(name IN ('native','pico')),
    head INTEGER NOT NULL CHECK(head>=0), ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 0 AND head),
    floor INTEGER NOT NULL CHECK(floor BETWEEN 0 AND head),
    floor_ordinal INTEGER NOT NULL CHECK(floor_ordinal BETWEEN 0 AND ordinal),
    migrated_head INTEGER NOT NULL, migrated_count INTEGER NOT NULL);
CREATE TABLE issued (
    position INTEGER PRIMARY KEY CHECK(position>0), ordinal INTEGER NOT NULL UNIQUE CHECK(ordinal>0));
CREATE TABLE timeline (
    commit_order INTEGER PRIMARY KEY, lane TEXT NOT NULL REFERENCES lane(name),
    position INTEGER NOT NULL CHECK(position>0), ordinal INTEGER NOT NULL CHECK(ordinal>0),
    committed INTEGER NOT NULL, UNIQUE(lane,position), UNIQUE(lane,ordinal));
CREATE TABLE age_clock (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1), age INTEGER NOT NULL CHECK(age>=0),
    boot TEXT NOT NULL, wall INTEGER NOT NULL, elapsed INTEGER NOT NULL, trusted INTEGER NOT NULL);
CREATE TABLE native_session (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1), process TEXT NOT NULL,
    clean INTEGER NOT NULL, loss BLOB NOT NULL, uncertain INTEGER NOT NULL);
CREATE TABLE native_record (
    position INTEGER PRIMARY KEY, process TEXT NOT NULL, generation BLOB NOT NULL,
    terminal INTEGER NOT NULL, source INTEGER NOT NULL, cleanup INTEGER NOT NULL, payload TEXT NOT NULL);
CREATE INDEX native_terminal ON native_record(process,generation,position) WHERE terminal=1;
CREATE TABLE assigned (assignment TEXT PRIMARY KEY, pico TEXT NOT NULL) WITHOUT ROWID;
CREATE INDEX assignments_by_pico ON assigned(pico);
CREATE TABLE disposition_guard (
    pico TEXT NOT NULL, assignment TEXT NOT NULL, epoch BLOB NOT NULL, boot TEXT NOT NULL,
    sequence BLOB NOT NULL, kind TEXT NOT NULL, PRIMARY KEY(pico,assignment,epoch,boot,sequence,kind)) WITHOUT ROWID;
CREATE INDEX guarded_assignment ON disposition_guard(assignment);
CREATE TABLE retry (
    pico TEXT NOT NULL, assignment TEXT NOT NULL, epoch BLOB NOT NULL, boot TEXT NOT NULL,
    sequence BLOB NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL,
    PRIMARY KEY(pico,assignment,epoch,boot,kind,sequence)) WITHOUT ROWID;
CREATE TABLE occurrence_run (
    pico TEXT NOT NULL, boot TEXT NOT NULL, first BLOB NOT NULL, last BLOB NOT NULL,
    assignment TEXT NOT NULL, epoch BLOB NOT NULL, first_sequence BLOB NOT NULL, last_sequence BLOB NOT NULL,
    PRIMARY KEY(pico,boot,first)) WITHOUT ROWID;
CREATE INDEX admitted_sequences ON occurrence_run(pico,assignment,epoch,boot,first_sequence);
CREATE TABLE gap_projection (position INTEGER PRIMARY KEY REFERENCES publication(position) ON DELETE CASCADE,
                             missing TEXT NOT NULL);
PRAGMA user_version=2;
)SQL";

constexpr std::int64_t receipt_capacity = 2048, reserve_capacity = 256;
constexpr auto wal_threshold = 8 * 1024 * 1024;

std::array<unsigned char, 14> route_bytes(const Route& route) {
    std::array<unsigned char, 14> bytes{};
    for (std::size_t offset = 0; offset < 4; ++offset)
        bytes[offset] = static_cast<unsigned char>(route.ifindex >> ((3 - offset) * 8));
    std::copy(route.source.begin(), route.source.end(), bytes.begin() + 4);
    std::copy(route.destination.begin(), route.destination.end(), bytes.begin() + 8);
    bytes[12] = static_cast<unsigned char>(route.destination_port >> 8);
    bytes[13] = static_cast<unsigned char>(route.destination_port);
    return bytes;
}

bool private_file(const std::string& path, bool missing = false) {
    struct stat metadata{};
    if (lstat(path.c_str(), &metadata))
        return missing && errno == ENOENT;
    return S_ISREG(metadata.st_mode) && (metadata.st_mode & 07777) == 0600 &&
           metadata.st_uid == geteuid() && metadata.st_nlink == 1;
}

std::int64_t count(sqlite3* db, std::string_view pico, bool receipts) {
    const auto* select = receipts
        ? "SELECT count(*) FROM publication WHERE pico=? AND kind IN ('completion','gap')"
        : "SELECT count(*) FROM disposition_guard WHERE pico=?";
    Statement statement(db, select);
    statement.put(1, pico);
    require(statement.row());
    return statement.integer(0);
}

// Runs are exact affine mappings within one Pico boot and delivery binding.
// Reordering creates another run. Filling the hole joins compatible neighbors.
struct OccurrenceRun {
    std::uint64_t first, last, epoch, sequence, last_sequence;
    std::string assignment;
};

std::optional<OccurrenceRun> preceding_run(sqlite3* db, std::string_view pico, std::string_view boot,
                                           std::uint64_t occurrence) {
    Statement find(db, "SELECT first,last,epoch,first_sequence,last_sequence,assignment FROM occurrence_run"
                       " WHERE pico=? AND boot=? AND first<=? ORDER BY first DESC LIMIT 1");
    find.put(1, pico);
    find.put(2, boot);
    find.put(3, occurrence);
    if (!find.row())
        return {};
    return OccurrenceRun{find.number(0),find.number(1),find.number(2),find.number(3),find.number(4),find.string(5)};
}

std::uint64_t decimal(std::string_view digits) {
    std::uint64_t value{};
    const auto parsed = std::from_chars(digits.data(), digits.data() + digits.size(), value);
    require(parsed.ec == std::errc{} && parsed.ptr == digits.data()+digits.size() &&
            std::to_string(value) == digits);
    return value;
}

std::optional<Record> verified_receipt(std::string_view payload, std::string_view kind,
        std::string_view pico, std::string_view pi, std::string_view assignment, std::string_view boot,
        std::uint64_t epoch, std::uint64_t sequence, std::string_view occurrence, std::string_view expected_digest) {
    auto receipt = decode_stored(payload);
    if (!receipt) {
        auto saved = Json::parse(payload,nullptr,false);
        require(kind == "completion" && saved.is_array() && saved.size() == 11 && saved.dump() == payload &&
                saved[0] == version && saved[1] == kind && saved[2] == pico && saved[3] == pi &&
                saved[4] == assignment && saved[5] == boot && saved[7] == std::to_string(epoch) &&
                saved[8] == std::to_string(sequence) && saved[9].is_array() && saved[9].size() == 8 &&
                saved[9][2] == "wspr" && saved[9][1] == occurrence);
        saved.erase(10);
        require(digest(saved.dump()) == expected_digest);
    } else {
        require(kind == name(receipt->kind) && receipt->pi == pi && receipt->pico == pico &&
                receipt->assignment == assignment && receipt->boot == boot && receipt->epoch == epoch &&
                receipt->sequence == sequence && receipt->digest == expected_digest);
        require(kind == "completion" ? receipt->completion.at("occurrence") == occurrence : occurrence.empty());
    }
    return receipt;
}

void bind_occurrence(sqlite3* db, std::string_view pico, std::string_view boot, std::string_view assignment,
                     std::uint64_t epoch, std::uint64_t occurrence, std::uint64_t sequence) {
    auto first = occurrence, last = occurrence, first_seq = sequence, last_seq = sequence;
    const auto prior = preceding_run(db, pico, boot, occurrence);
    require(!prior || prior->last < occurrence);
    const auto erase = [&](std::uint64_t start) {
        Statement del(db, "DELETE FROM occurrence_run WHERE pico=? AND boot=? AND first=?");
        del.put(1,pico);
        del.put(2,boot);
        del.put(3,start);
        del.done();
        require(sqlite3_changes(db) == 1);
    };
    if (prior && prior->last == occurrence-1 && sequence && prior->last_sequence == sequence-1 &&
        prior->assignment == assignment && prior->epoch == epoch) {
        first = prior->first;
        first_seq = prior->sequence;
        erase(first);
    }
    if (occurrence != UINT64_MAX && sequence != UINT64_MAX) {
        const auto next = preceding_run(db, pico, boot, occurrence+1);
        if (next && next->first == occurrence+1 && next->sequence == sequence+1 &&
            next->assignment == assignment && next->epoch == epoch) {
            last = next->last;
            last_seq = next->last_sequence;
            erase(next->first);
        }
    }
    if (first == occurrence && last == occurrence) {
        Statement size(db, "SELECT count(*) FROM occurrence_run WHERE pico=?");
        size.put(1,pico);
        require(size.row() && size.integer(0) < 4096);
    }
    Statement insert(db, "INSERT INTO occurrence_run VALUES(?,?,?,?,?,?,?,?)");
    insert.put(1,pico);
    insert.put(2,boot);
    insert.put(3,first);
    insert.put(4,last);
    insert.put(5,assignment);
    insert.put(6,epoch);
    insert.put(7,first_seq);
    insert.put(8,last_seq);
    insert.done();
}

Json missing_at_receipt(sqlite3* db, const Record& gap) {
    if (gap.body[1].is_null())
        return nullptr;
    auto first = decimal(gap.body[1].get_ref<const std::string&>());
    const auto last = decimal(gap.body[2].get_ref<const std::string&>());
    Statement ranges(db, "SELECT first_sequence,last_sequence FROM occurrence_run"
                         " WHERE pico=? AND assignment=? AND epoch=? AND boot=?"
                         " AND first_sequence<=? AND last_sequence>=? ORDER BY first_sequence");
    ranges.put(1,gap.pico);
    ranges.put(2,gap.assignment);
    ranges.put(3,gap.epoch);
    ranges.put(4,gap.boot);
    ranges.put(5,last);
    ranges.put(6,first);
    Json missing = Json::array();
    while (ranges.row()) {
        const auto begin = ranges.number(0), end = ranges.number(1);
        if (first < begin)
            missing.push_back(Json::array({std::to_string(first),std::to_string(begin-1)}));
        if (missing.size() > 32)
            return nullptr;
        if (end >= last)
            return missing;
        first = end+1;
    }
    missing.push_back(Json::array({std::to_string(first),std::to_string(last)}));
    return missing.size() <= 32 ? missing : Json(nullptr);
}

void freeze_gap(sqlite3* db, std::int64_t position, const Record& gap) {
    Statement save(db, "INSERT INTO gap_projection VALUES(?,?)");
    save.put_position(1,position);
    save.put(2,missing_at_receipt(db,gap).dump());
    save.done();
}

void trim_retry(sqlite3* db, std::string_view pico) {
    Statement trim(db, "DELETE FROM retry WHERE pico=? AND NOT EXISTS"
                       " (SELECT 1 FROM authority AS a WHERE a.pico=retry.pico AND a.state='active'"
                       " AND a.assignment=retry.assignment AND a.epoch=retry.epoch AND a.boot=retry.boot"
                       " AND ((retry.kind='gap' AND retry.sequence=a.gap)"
                       " OR (retry.kind='completion' AND retry.sequence>=?)))");
    Statement high(db, "SELECT completion FROM authority WHERE pico=?");
    high.put(1,pico);
    require(high.row());
    const auto maximum = high.number(0);
    trim.put(1,pico);
    trim.put(2,maximum >= 255 ? maximum-255 : 0);
    trim.done();
}

Receipts::ClockSample station_clock() {
#ifdef __linux__
    static const std::string boot = [] {
        std::ifstream source("/proc/sys/kernel/random/boot_id");
        std::string id;
        std::getline(source,id);
        return id;
    }();
    timespec elapsed{};
    timex state{};
    const auto status = adjtimex(&state);
    const bool trusted = status >= 0 && status != TIME_ERROR && !(state.status & STA_UNSYNC);
    const bool valid = !boot.empty() && clock_gettime(CLOCK_BOOTTIME,&elapsed) == 0;
    return {boot,static_cast<std::int64_t>(time(nullptr)),elapsed.tv_sec,valid && trusted};
#else
    return {{},0,0,false};
#endif
}

// Advance a logical clock only for verifiable intervals. A rejected interval
// never enters an admission timestamp. Re-anchor before trusting later samples.
void sample_age(sqlite3* db, const Receipts::ClockSample& now) {
    Statement read(db, "SELECT age,boot,wall,elapsed,trusted FROM age_clock WHERE singleton=1");
    require(read.row());
    auto age = read.integer(0);
    const auto boot = read.string(1);
    const auto old_wall = read.integer(2), old_elapsed = read.integer(3);
    const auto prior_trust = read.integer(4);
    require(now.realtime >= 0 && now.elapsed >= 0 && old_wall >= 0 && old_elapsed >= 0);
    const auto wall = now.realtime-old_wall, elapsed = now.elapsed-old_elapsed;
    const bool same = !boot.empty() && boot == now.boot;
    const bool steady = same && elapsed >= 0 && wall >= 0 &&
                        (std::max(wall,elapsed)-std::min(wall,elapsed) <= 2);
    // A new OS boot proves no monotonic interval across the outage.
    // Resume at the new anchor after a matching synchronized sample.
    if (prior_trust && now.synchronized && steady) {
        require(age <= INT64_MAX-elapsed);
        age += elapsed;
    }
    const bool trusted = now.synchronized && (!same || steady);
    Statement save(db, "UPDATE age_clock SET age=?,boot=?,wall=?,elapsed=?,trusted=? WHERE singleton=1");
    save.put_position(1,age);
    save.put(2,now.boot);
    save.put_position(3,now.realtime);
    save.put_position(4,now.elapsed);
    save.put_position(5,trusted);
    save.done();
}

void index_publication(sqlite3* db) {
    if (!sqlite3_changes(db))
        return;
    execute(db, "UPDATE lane SET head=head+1,ordinal=ordinal+1 WHERE name='pico' AND head<9223372036854775807");
    require(sqlite3_changes(db) == 1);
    Statement entry(db, "INSERT INTO timeline(lane,position,ordinal,committed)"
                        " SELECT name,head,ordinal,age FROM lane,age_clock WHERE name='pico'");
    entry.done();
}

void disposition(sqlite3* db, std::string_view pico, std::string_view assignment,
                 std::uint32_t epoch, std::string_view boot, std::uint64_t sequence,
                 std::string_view kind, std::string_view digest = "") {
    Statement guard(db, "INSERT INTO disposition_guard VALUES(?,?,?,?,?,?) ON CONFLICT DO NOTHING");
    guard.put(1,pico);
    guard.put(2,assignment);
    guard.put(3,epoch);
    guard.put(4,boot);
    guard.put(5,sequence);
    guard.put(6,kind);
    guard.done();
    if (!sqlite3_changes(db))
        return;
    Statement capacity(db,"SELECT head FROM lane WHERE name='pico'");
    require(capacity.row() && capacity.integer(0) < INT64_MAX);
    Statement stmt(db, "INSERT INTO publication(position,pico,assignment,epoch,boot,sequence,kind,digest,payload)"
                        "VALUES((SELECT head+1 FROM lane WHERE name='pico'),?,?,?,?,?,?,?,'') ON CONFLICT DO NOTHING");
    stmt.put(1, pico);
    stmt.put(2, assignment);
    stmt.put(3, epoch);
    stmt.put(4, boot);
    stmt.put(5, sequence);
    stmt.put(6, kind);
    stmt.put(7, digest);
    stmt.done();
    index_publication(db);
}

struct Authority {
    std::string assignment, operation, state, boot, profile, ssid;
    std::uint32_t epoch = 0;
    Key key{};
    std::array<unsigned char, 14> route{};
    std::uint64_t generation = 0, completion = 0, gap = 0;
};

std::optional<Authority> authority(sqlite3* db, std::string_view pico) {
    Statement read(db, "SELECT assignment,operation,state,boot,epoch,key,route,generation,completion,gap,profile,ssid"
                        " FROM authority WHERE pico=?");
    read.put(1, pico);
    if (!read.row())
        return {};
    Authority result;
    result.assignment = read.string(0);
    result.operation = read.string(1);
    result.state = read.string(2);
    result.boot = read.string(3);
    const auto epoch = read.number(4);
    require(epoch && epoch <= UINT32_MAX);
    result.epoch = static_cast<std::uint32_t>(epoch);
    const auto key = read.blob(5);
    const auto route = read.blob(6);
    require(key.size() == result.key.size() && route.size() == result.route.size());
    std::copy(key.begin(), key.end(), result.key.begin());
    std::copy(route.begin(), route.end(), result.route.begin());
    result.generation = read.number(7);
    result.completion = read.number(8);
    result.gap = read.number(9);
    result.profile = read.string(10);
    result.ssid = read.string(11);
    const bool empty_key = std::all_of(key.begin(),key.end(),[](unsigned char n) { return n == 0; });
    require(id(pico) && id(result.assignment) && id(result.operation) &&
            (result.state == "retired") == empty_key &&
            (result.generation ? id(result.boot) : result.boot.empty()) &&
            (result.state != "active" || result.generation > 0));
    return result;
}

bool matches(const Authority& current, const Candidate& candidate) {
    return current.assignment == candidate.assignment && current.epoch == candidate.epoch &&
           current.operation == candidate.operation && current.key == candidate.key &&
           current.route == route_bytes(candidate.route) &&
           current.profile == candidate.profile && current.ssid == candidate.ssid;
}

bool previously_accepted(sqlite3* db, std::string_view pico, std::string_view assignment,
                         std::string_view boot) {
    Statement stmt(db, "SELECT 1 FROM disposition_guard WHERE pico=? AND assignment=? AND boot=? AND kind='boot'");
    stmt.put(1, pico);
    stmt.put(2, assignment);
    stmt.put(3, boot);
    return stmt.row();
}

void advance(sqlite3* db, std::string_view pico, std::string_view boot, std::uint64_t generation,
             std::uint64_t completion, std::uint64_t gap) {
    Statement update(db, "UPDATE authority SET state='active',boot=?,generation=?,completion=?,gap=? WHERE pico=?");
    update.put(1, boot);
    update.put(2, generation);
    update.put(3, completion);
    update.put(4, gap);
    update.put(5, pico);
    update.done();
}

} // namespace

Receipts::Directory::~Directory() {
    if (fd >= 0)
        close(fd);
}

Receipts::~Receipts() = default;

void Receipts::Close::operator()(sqlite3* db) const { sqlite3_close(db); }

Receipts::Receipts(const std::string& directory, std::string pi, std::string incarnation, Open mode)
    : Receipts(directory,std::move(pi),std::move(incarnation),mode,Retention{station_clock,false,30720}) {}

Receipts::Receipts(const std::string& directory, std::string pi, std::string incarnation, Open mode,
                   Retention retention)
    : pi_(std::move(pi)), incarnation_(incarnation), path_(directory + "/history-receipts.sqlite3"),
      retention_(std::move(retention)) {
    require(retention_.clock && retention_.ordinary_pages > 0 && retention_.ordinary_pages <= 30720);
    require(id(pi_) && id(incarnation));
    struct stat entry{};
    require(!lstat(directory.c_str(), &entry) && S_ISDIR(entry.st_mode) &&
            (entry.st_mode & 07777) == 0700 && entry.st_uid == geteuid());
    directory_.fd = open(directory.c_str(),O_DIRECTORY|O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    require(directory_.fd >= 0 && flock(directory_.fd,LOCK_EX|LOCK_NB) == 0);
    // Creation publishes the entire intent in one directory operation. A crash
    // cannot leave a partially written identity that prevents recovery.
    constexpr std::string_view marker = "retirement.pending.";
    for (const auto& file : std::filesystem::directory_iterator(directory)) {
        const auto name = file.path().filename().string();
        if (!name.starts_with(marker))
            continue;
        require(mode == Open::Existing && retirement_intent_.empty() && private_file(file.path().string()) &&
                file.file_size() == 0 && name.size() <= marker.size()+160);
        retirement_intent_ = name.substr(marker.size());
        require(retirement_intent_.starts_with(pi_+"."+incarnation+"."));
        held_ = true;
    }
    if (mode == Open::Initialize) {
        const auto fd = open(path_.c_str(), O_CREAT | O_EXCL | O_NOFOLLOW | O_WRONLY | O_CLOEXEC, 0600);
        require(fd >= 0);
        close(fd);
    }
    require(private_file(path_) && private_file(path_ + "-wal", true) && private_file(path_ + "-shm", true));
    sqlite3* handle = nullptr;
    const auto status = sqlite3_open_v2(path_.c_str(), &handle,
        SQLITE_OPEN_READWRITE | SQLITE_OPEN_NOFOLLOW | SQLITE_OPEN_FULLMUTEX, nullptr);
    db_.reset(handle);
    require(status == SQLITE_OK);
    auto* db = db_.get();
    require(sqlite3_busy_timeout(db, 25) == SQLITE_OK &&
            sqlite3_db_config(db, SQLITE_DBCONFIG_DEFENSIVE, 1, nullptr) == SQLITE_OK);
    execute(db, "PRAGMA trusted_schema=OFF; PRAGMA foreign_keys=ON; PRAGMA wal_autocheckpoint=0;");
    if (mode == Open::Initialize)
        execute(db, "PRAGMA page_size=4096; PRAGMA journal_mode=WAL");
    execute(db, "PRAGMA synchronous=FULL; PRAGMA max_page_count=32768; PRAGMA cache_spill=OFF");
    {
        Statement page(db, "PRAGMA page_size"), mode_check(db, "PRAGMA journal_mode"),
                  sync(db, "PRAGMA synchronous"), capacity(db, "PRAGMA max_page_count");
        require(page.row() && page.integer(0) == 4096 && mode_check.row() && mode_check.string(0) == "wal" &&
                sync.row() && sync.integer(0) == 2 && capacity.row() && capacity.integer(0) == 32768);
    }
    // Pin the source schema and rows for the entire verification and conversion.
    Transaction tx(db);
    if (mode == Open::Initialize) {
        execute(db, schema);
        Statement meta(db, "INSERT INTO meta VALUES(?,?,0)");
        meta.put(1, pi_);
        meta.put(2, incarnation);
        meta.done();
    }
    const auto verify = [&](int expected_version) {
        sqlite3* memory = nullptr;
        const auto opened = sqlite3_open(":memory:", &memory);
        const std::unique_ptr<sqlite3, Close> reference(memory);
        require(opened == SQLITE_OK);
        execute(reference.get(), schema);
        if (expected_version == 2)
            execute(reference.get(), retention_schema);
        constexpr auto listing = "SELECT type,name,tbl_name,coalesce(sql,'') FROM sqlite_schema ORDER BY name";
        Statement expected(reference.get(), listing), saved(db, listing);
        while (expected.row()) {
            require(saved.row());
            for (int column = 0; column < 4; ++column)
                require(expected.string(column) == saved.string(column));
        }
        require(!saved.row());
        Statement schema_id(db, "PRAGMA application_id"), version(db, "PRAGMA user_version"),
                  integrity(db, "PRAGMA integrity_check"), meta(db, "SELECT pi,incarnation,fence FROM meta");
        require(schema_id.row() && schema_id.integer(0) == 1464354896 && version.row() &&
                version.integer(0) == expected_version &&
                integrity.row() && integrity.string(0) == "ok" && !integrity.row());
        require(meta.row() && meta.string(0) == pi_ && meta.string(1) == incarnation &&
                (meta.integer(2) == 0 || meta.integer(2) == 1) && !meta.row());
    };
    int version;
    {
        Statement current(db, "PRAGMA user_version");
        require(current.row());
        version = current.integer(0);
    }
    require(version == 1 || version == 2);
    verify(version);
    if (version == 1) {
        Statement pages(db, "PRAGMA page_count");
        require(pages.row());
        const auto source_bytes = static_cast<std::uintmax_t>(pages.integer(0)) * 4096;
        // Reserve space for all source pages again, their WAL frames, and
        // index roots even for an empty database. SQLite can still return FULL
        // if another process consumes the free space after this sample.
        const auto required_bytes = 3 * source_bytes + 4 * 1024 * 1024;
        const auto available = std::filesystem::space(directory).available;
        // The database cap includes free pages. Bound the migration WAL before
        // any schema change and fail the transaction if the estimate cannot fit.
        std::error_code error;
        auto wal = std::filesystem::file_size(path_+"-wal",error);
        if (error == std::errc::no_such_file_or_directory)
            wal = 0;
        else
            require(!error);
        if (available < required_bytes || required_bytes+source_bytes+wal > 268435456)
            throw std::runtime_error("History migration requires " + std::to_string(required_bytes) +
                                     " available bytes and must fit the 256 MiB History budget");
        execute(db, retention_schema);
        execute(db, "INSERT INTO age_clock VALUES(1,0,'',0,0,0)");
        sample_age(db,retention_.clock());
        execute(db, "INSERT INTO lane VALUES('native',0,0,0,0,0,0);"
                    "INSERT INTO lane SELECT 'pico',coalesce(max(position),0),count(*),0,0,"
                    "coalesce(max(position),0),count(*) FROM publication;"
                    "INSERT INTO issued SELECT position,row_number() OVER (ORDER BY position) FROM publication"
                    " WHERE (SELECT migrated_head<>migrated_count FROM lane WHERE name='pico');");
        Statement history(db, "INSERT INTO timeline(lane,position,ordinal,committed) SELECT 'pico',position,"
                              "row_number() OVER (ORDER BY position),0 FROM publication ORDER BY position");
        history.done();
        execute(db, "INSERT INTO assigned SELECT assignment,pico FROM authority UNION SELECT assignment,pico FROM publication;"
                    "INSERT INTO disposition_guard SELECT pico,assignment,epoch,boot,sequence,kind"
                    " FROM publication WHERE kind NOT IN ('completion','gap');"
                    "INSERT INTO retry SELECT p.pico,p.assignment,p.epoch,p.boot,p.sequence,p.kind,p.payload,p.digest"
                    " FROM publication p JOIN authority a USING(pico,assignment,epoch,boot)"
                    " WHERE a.state='active' AND p.kind IN ('completion','gap');");
        Statement picos(db, "SELECT pico FROM authority");
        while (picos.row())
            trim_retry(db,picos.string(0));
        Statement rows(db, "SELECT position,pico,boot,assignment,epoch,occurrence,sequence,kind,payload,digest FROM publication"
                           " WHERE kind IN ('gap','completion') ORDER BY position");
        while (rows.row()) {
            const auto receipt = verified_receipt(rows.string(8),rows.string(7),rows.string(1),pi_,
                rows.string(3),rows.string(2),rows.number(4),rows.number(6),rows.string(5),rows.string(9));
            if (rows.string(7) == "completion") {
                bind_occurrence(db,rows.string(1),rows.string(2),rows.string(3),rows.number(4),
                                decimal(rows.string(5)),rows.number(6));
            } else {
                require(receipt && receipt->kind == Kind::Gap);
                freeze_gap(db,rows.integer(0),*receipt);
            }
        }
        verify(2);
    }
    {
        Statement owners(db,"SELECT pico FROM authority");
        unsigned tracked = 0;
        while (owners.row()) {
            const auto pico = owners.string(0);
            auto current = authority(db,pico);
            require(++tracked <= 8 && current.has_value());
            Statement assignment(db,"SELECT pico FROM assigned WHERE assignment=?");
            assignment.put(1,current->assignment);
            require(assignment.row() && assignment.string(0) == pico);
            if (current->state == "active")
                require(previously_accepted(db,pico,current->assignment,current->boot));
        }
        Statement detached_retry(db,"SELECT 1 FROM retry r LEFT JOIN authority a USING(pico) WHERE a.pico IS NULL"
            " OR a.state<>'active' OR r.assignment<>a.assignment OR r.epoch<>a.epoch OR r.boot<>a.boot OR"
            " (r.kind='gap' AND r.sequence<>a.gap) OR (r.kind='completion' AND r.sequence>a.completion) LIMIT 1");
        require(!detached_retry.row());
        Statement foreign(db,"PRAGMA foreign_key_check");
        require(!foreign.row());
        Statement lanes(db,"SELECT count(*),sum(ordinal-floor_ordinal) FROM lane");
        Statement events(db,"SELECT count(*) FROM timeline");
        require(lanes.row() && lanes.integer(0) == 2 && events.row() && lanes.integer(1) == events.integer(0));
        Statement gaps(db,"SELECT 1 FROM lane AS l WHERE"
            " (SELECT count(*) FROM timeline t WHERE t.lane=l.name)<>l.ordinal-l.floor_ordinal OR"
            " (l.floor=l.head)<>(l.floor_ordinal=l.ordinal) OR"
            " l.ordinal-l.migrated_count<>l.head-l.migrated_head OR"
            " EXISTS (SELECT 1 FROM timeline t WHERE t.lane=l.name AND"
            " (t.ordinal<=l.floor_ordinal OR t.ordinal>l.ordinal OR t.position<=l.floor OR t.position>l.head))");
        require(!gaps.row());
        Statement detached(db,"SELECT 1 FROM timeline t LEFT JOIN publication p ON t.position=p.position"
            " LEFT JOIN native_record n ON t.position=n.position WHERE"
            " (t.lane='native' AND n.position IS NULL) OR (t.lane='pico' AND p.position IS NULL) LIMIT 1");
        require(!detached.row());
        Statement missing(db,"SELECT 1 FROM publication p LEFT JOIN timeline t ON t.lane='pico' AND t.position=p.position"
            " LEFT JOIN gap_projection g ON g.position=p.position WHERE t.position IS NULL OR"
            " ((p.kind='gap')<>(g.position IS NOT NULL)) OR p.kind NOT IN"
            " ('boot','retired','boot_closed','epoch_closed','completion','completion_conflict','gap','gap_conflict','coverage_hold')"
            " UNION ALL SELECT 1 FROM native_record n LEFT JOIN timeline t ON t.lane='native' AND t.position=n.position"
            " WHERE t.position IS NULL LIMIT 1");
        require(!missing.row());
        Statement sparse(db,"SELECT 1 FROM lane WHERE name='pico' AND (SELECT count(*) FROM issued) <>"
            " CASE WHEN migrated_head=migrated_count THEN 0 ELSE migrated_count END");
        require(!sparse.row());
        Statement ranks(db,"SELECT 1 FROM (SELECT ordinal,position,row_number() OVER(ORDER BY position) AS expected FROM issued)"
                           " WHERE ordinal<>expected OR position>(SELECT migrated_head FROM lane WHERE name='pico') LIMIT 1");
        require(!ranks.row());
    }
    if (version == 1)
        tx.commit(retention_, Write::Migration);
    else
        tx.commit();
    if (mode == Open::Initialize) {
        const auto fd = open(directory.c_str(), O_RDONLY | O_NOFOLLOW | O_DIRECTORY | O_CLOEXEC);
        require(fd >= 0);
        const auto synced = fsync(fd);
        close(fd);
        require(synced == 0);
    }
}

namespace {
history::NativeBounds native_bounds(sqlite3* db) {
    Statement query(db,"SELECT head,floor,loss,uncertain FROM lane,native_session WHERE name='native'");
    require(query.row());
    return {static_cast<std::uint64_t>(query.integer(0)),static_cast<std::uint64_t>(query.integer(1)),
            query.number(2),query.integer(3) != 0};
}
} // namespace

history::NativeBounds Receipts::open_session(std::string_view process) {
    const std::lock_guard lock(mutex_);
    require(id(process) && checkpoint(true));
    auto* db = db_.get();
    Transaction tx(db);
    std::uint64_t loss = 0;
    bool uncertain = false;
    {
        Statement prior(db,"SELECT clean,loss,uncertain FROM native_session");
        if (prior.row()) {
            loss = prior.number(1);
            uncertain = prior.integer(2) || !prior.integer(0);
            if (!prior.integer(0) && loss < UINT64_MAX)
                ++loss;
        }
    }
    Statement start(db,"INSERT OR REPLACE INTO native_session VALUES(1,?,0,?,?)");
    start.put(1,process);
    start.put(2,loss);
    start.put_position(3,uncertain);
    start.done();
    const auto bounds = native_bounds(db);
    tx.commit();
    return bounds;
}

void Receipts::close_session(std::string_view process) {
    const std::lock_guard lock(mutex_);
    require(checkpoint(true));
    auto* db = db_.get();
    Transaction tx(db);
    Statement clean(db,"UPDATE native_session SET clean=1 WHERE process=? AND clean=0");
    clean.put(1,process);
    clean.done();
    require(sqlite3_changes(db) == 1);
    tx.commit(retention_, Write::CleanStop);
}

void Receipts::publish(std::string_view process, std::uint64_t previous,
                       std::span<const history::NativePublication> records, std::uint64_t loss, bool uncertain) {
    const std::lock_guard lock(mutex_);
    require(records.size() <= 2 && previous <= INT64_MAX-records.size() && checkpoint(records.empty()));
    require(records.empty() || ordinary_room());
    auto* db = db_.get();
    Transaction tx(db);
    sample_age(db,retention_.clock());
    auto sequence = previous;
    for (const auto& record : records) {
        require(!record.payload.empty() && record.payload.size() <= 16384);
        Statement write(db,"INSERT INTO native_record VALUES(?,?,?,?,?,?,?)");
        write.put_position(1,++sequence);
        write.put(2,process);
        write.put(3,record.generation);
        write.put_position(4,record.terminal);
        write.put_position(5,record.source);
        write.put_position(6,record.cleanup);
        write.put(7,record.payload);
        write.done();
        Statement timeline(db,"INSERT INTO timeline(lane,position,ordinal,committed) SELECT 'native',?,?,age FROM age_clock");
        timeline.put_position(1,sequence);
        timeline.put_position(2,sequence);
        timeline.done();
    }
    Statement advance(db,"UPDATE lane SET head=?,ordinal=? WHERE name='native' AND head=?");
    advance.put_position(1,sequence);
    advance.put_position(2,sequence);
    advance.put_position(3,previous);
    advance.done();
    require(sqlite3_changes(db) == 1);
    Statement coverage(db,"UPDATE native_session SET loss=?,uncertain=? WHERE process=? AND clean=0");
    coverage.put(1,loss);
    coverage.put_position(2,uncertain);
    coverage.put(3,process);
    coverage.done();
    require(sqlite3_changes(db) == 1);
    tx.commit(retention_, Write::Publication);
}

history::NativeReplay Receipts::replay(std::optional<std::uint64_t> after) {
    const std::lock_guard lock(mutex_);
    auto* db = db_.get();
    history::NativeReplay page{native_bounds(db),{}};
    if (after && *after >= page.window.floor && *after < page.window.head) {
        Statement rows(db,"SELECT position,payload FROM native_record WHERE position>? ORDER BY position LIMIT 32");
        rows.put_position(1,*after);
        while (rows.row()) {
            require(static_cast<std::uint64_t>(rows.integer(0)) == *after+page.records.size()+1);
            page.records.push_back(rows.string(1));
        }
        require(page.records.size() == std::min<std::uint64_t>(32,page.window.head-*after));
    }
    return page;
}

std::optional<history::NativePublication> Receipts::terminal_for(std::string_view process, std::uint64_t generation) {
    const std::lock_guard lock(mutex_);
    Statement row(db_.get(),"SELECT source,cleanup,payload FROM native_record WHERE process=?"
                            " AND generation=? AND terminal=1 ORDER BY position DESC LIMIT 1");
    row.put(1,process);
    row.put(2,generation);
    if (!row.row())
        return {};
    return history::NativePublication{generation,true,static_cast<int>(row.integer(0)),
                                     static_cast<int>(row.integer(1)),row.string(2)};
}

bool Receipts::checkpoint(bool reserved) {
    std::error_code error;
    const auto size = std::filesystem::file_size(path_ + "-wal", error);
    if (error == std::errc::no_such_file_or_directory || (!error && size < wal_threshold))
        return true;
    if (error)
        return false;
    if (retention_.observe_checkpoint)
        retention_.observe_checkpoint();
    const auto rc = sqlite3_wal_checkpoint_v2(db_.get(), nullptr, SQLITE_CHECKPOINT_TRUNCATE,nullptr,nullptr);
    if (retention_.observe_checkpoint)
        retention_.observe_checkpoint();
    return rc == SQLITE_OK || (reserved && rc == SQLITE_BUSY && size < 2*wal_threshold);
}

bool Receipts::ordinary_room() {
    if (!retention_.enabled)
        return true;
    const auto room = [&] {
        Statement usage(db_.get(),"SELECT page_count-freelist_count FROM pragma_page_count,pragma_freelist_count");
        require(usage.row());
        return usage.integer(0) < retention_.ordinary_pages;
    };
    return room() || (maintain_locked() && room());
}

bool Receipts::maintain() {
    const std::lock_guard lock(mutex_);
    try {
        return !held_ && maintain_locked();
    } catch (const StorageFault&) {
        return false;
    }
}

bool Receipts::maintain_locked() {
    if (!checkpoint())
        return false;
    auto* db = db_.get();
    Transaction tx(db);
    sample_age(db,retention_.clock());
    if (!retention_.enabled) {
        tx.commit();
        return true;
    }
    Statement allocation(db,"SELECT page_count-freelist_count FROM pragma_page_count,pragma_freelist_count");
    require(allocation.row());
    const bool pressure = allocation.integer(0) >= retention_.ordinary_pages;
    Statement prefix(db, "SELECT commit_order,lane,position,ordinal,committed,age,trusted FROM timeline,age_clock"
                         " ORDER BY commit_order LIMIT 32");
    struct Victim { std::int64_t order; std::string lane; std::int64_t position, ordinal; };
    std::vector<Victim> batch;
    while (prefix.row()) {
        if (!pressure && (!prefix.integer(6) || prefix.integer(4) > prefix.integer(5)-604800))
            break;
        batch.push_back({prefix.integer(0),prefix.string(1),prefix.integer(2),prefix.integer(3)});
    }
    const auto deadline = std::chrono::steady_clock::now()+std::chrono::milliseconds(5);
    for (const auto& row : batch) {
        Statement remove(db,row.lane == "native" ? "DELETE FROM native_record WHERE position=?"
                                                 : "DELETE FROM publication WHERE position=?");
        remove.put_position(1,row.position);
        remove.done();
        require(sqlite3_changes(db) == 1);
        Statement index(db,"DELETE FROM timeline WHERE commit_order=?");
        index.put_position(1,row.order);
        index.done();
        Statement floor(db,"UPDATE lane SET floor=?,floor_ordinal=? WHERE name=? AND floor_ordinal=?");
        floor.put_position(1,row.position);
        floor.put_position(2,row.ordinal);
        floor.put(3,row.lane);
        floor.put_position(4,row.ordinal-1);
        floor.done();
        require(sqlite3_changes(db) == 1);
        if (std::chrono::steady_clock::now() >= deadline)
            break;
    }
    tx.commit(retention_, Write::Expiry);
    return !pressure || !batch.empty();
}

std::optional<Candidate> Receipts::pending(std::string_view pico) {
    const std::lock_guard lock(mutex_);
    if (held_)
        return {};
    if (!checkpoint())
        return {};
    auto* db = db_.get();
    Transaction tx(db);
    const auto prior = authority(db, pico);
    if (!prior || prior->state != "pending")
        return {};
    execute(db, "UPDATE meta SET fence=1-fence");
    tx.commit();
    Route route{};
    for (unsigned i = 0; i < 4; ++i)
        route.ifindex = route.ifindex << 8 | prior->route[i];
    std::copy_n(prior->route.begin() + 4, 4, route.source.begin());
    std::copy_n(prior->route.begin() + 8, 4, route.destination.begin());
    route.destination_port = static_cast<std::uint16_t>(prior->route[12] << 8 | prior->route[13]);
    return Candidate{std::string(pico), pi_, prior->assignment, prior->operation, prior->epoch,
                     prior->key, route, prior->profile, prior->ssid};
}

bool Receipts::prepare(const Candidate& candidate) {
    const std::lock_guard lock(mutex_);
    if (held_ || candidate.pi != pi_ || !id(candidate.pico) || !id(candidate.assignment) ||
        !id(candidate.operation) || !candidate.epoch || !candidate.route.ifindex ||
        !candidate.route.destination_port ||
        std::all_of(candidate.key.begin(), candidate.key.end(), [](auto n) { return n == 0; }))
        return false;
    try {
        if (!checkpoint())
            return false;
        auto* db = db_.get();
        Transaction tx(db);
        sample_age(db,retention_.clock());
        const auto prior = authority(db, candidate.pico);
        if (prior && prior->state == "pending") {
            if (!matches(*prior, candidate))
                return false;
            execute(db, "UPDATE meta SET fence=1-fence");
            tx.commit();
            return true;
        }
        const bool rotation = prior && prior->state == "active";
        if (rotation) {
            if (candidate.assignment != prior->assignment || prior->epoch == UINT32_MAX ||
                candidate.epoch != prior->epoch + 1 || candidate.key == prior->key ||
                candidate.operation == prior->operation || count(db, candidate.pico, false) >= reserve_capacity)
                return false;
            disposition(db, candidate.pico, prior->assignment, prior->epoch, prior->boot, 0, "epoch_closed");
        } else {
            if (candidate.epoch != 1 || (prior && candidate.assignment == prior->assignment))
                return false;
            Statement capacity(db, "SELECT count(*) FROM authority WHERE pico<>?");
            capacity.put(1, candidate.pico);
            require(capacity.row());
            if (capacity.integer(0) >= 8)
                return false;
            Statement old(db, "SELECT 1 FROM assigned WHERE assignment=?");
            old.put(1, candidate.assignment);
            if (old.row())
                return false;
            Statement used(db,"SELECT count(*) FROM assigned WHERE pico=?");
            used.put(1,candidate.pico);
            require(used.row() && used.integer(0) < 256);
            Statement remember(db,"INSERT INTO assigned VALUES(?,?)");
            remember.put(1,candidate.assignment);
            remember.put(2,candidate.pico);
            remember.done();
        }
        Statement write(db, "INSERT INTO authority VALUES(?,?,?,?,?,?,?,?,'pending',?,?,?,?)"
                            " ON CONFLICT(pico) DO UPDATE SET assignment=excluded.assignment, "
                            "operation=excluded.operation,epoch=excluded.epoch,key=excluded.key,route=excluded.route,"
                            "profile=excluded.profile,ssid=excluded.ssid,state=excluded.state,generation=excluded.generation,boot=excluded.boot,"
                            "completion=excluded.completion,gap=excluded.gap");
        write.put(1, candidate.pico);
        write.put(2, candidate.assignment);
        write.put(3, candidate.operation);
        write.put(4, candidate.epoch);
        write.put(5, candidate.key);
        write.put(6, route_bytes(candidate.route));
        write.put(7, candidate.profile);
        write.put(8, candidate.ssid);
        write.put(9, rotation ? prior->generation : 0);
        write.put(10, rotation ? prior->boot : std::string{});
        write.put(11, std::uint64_t{0});
        write.put(12, std::uint64_t{0});
        write.done();
        trim_retry(db,candidate.pico);
        tx.commit();
        return true;
    } catch (const StorageFault&) {
        return false;
    }
}

bool Receipts::activate(const Candidate& candidate, std::string_view boot, std::uint64_t generation) {
    const std::lock_guard lock(mutex_);
    if (held_ || candidate.pi != pi_ || !id(boot) || !generation)
        return false;
    try {
        if (!checkpoint())
            return false;
        auto* db = db_.get();
        Transaction tx(db);
        sample_age(db,retention_.clock());
        const auto pending = authority(db, candidate.pico);
        if (!pending || !matches(*pending, candidate))
            return false;
        if (pending->state == "active") {
            if (pending->boot != boot || pending->generation != generation)
                return false;
            execute(db, "UPDATE meta SET fence=1-fence");
            tx.commit();
            return true;
        }
        if (pending->state != "pending" || generation < pending->generation ||
            (generation == pending->generation && boot != pending->boot) ||
            (generation > pending->generation && (boot == pending->boot ||
                 previously_accepted(db, candidate.pico, candidate.assignment, boot))) ||
            count(db, candidate.pico, false) >= reserve_capacity)
            return false;
        if (generation > pending->generation)
            disposition(db, candidate.pico, candidate.assignment, candidate.epoch, boot, generation, "boot");
        advance(db, candidate.pico, boot, generation, 0, 0);
        tx.commit();
        return true;
    } catch (const StorageFault&) {
        return false;
    }
}

std::optional<Receipts::Binding> Receipts::binding(std::string_view pico) {
    const std::lock_guard lock(mutex_);
    const auto current = authority(db_.get(), pico);
    if (!current)
        return {};
    return Binding{current->assignment, current->epoch};
}

bool Receipts::retire(std::string_view pico, std::string_view assignment, std::uint32_t epoch) {
    const std::lock_guard lock(mutex_);
    try {
        auto* db = db_.get();
        const auto prior = authority(db, pico);
        if (!prior || prior->assignment != assignment || prior->epoch != epoch)
            return false;
        const auto intent = pi_+"."+incarnation_+"."+std::string(pico)+"."+std::string(assignment)+"."+std::to_string(epoch);
        const auto marker = "retirement.pending."+intent;
        if (!retirement_intent_.empty() && retirement_intent_ != intent)
            return false;
        held_ = true;
        if (retirement_intent_.empty()) {
            const int fd = openat(directory_.fd,marker.c_str(),O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW|O_CLOEXEC,0600);
            require(fd >= 0);
            close(fd);
            retirement_intent_ = intent;
        }
        require(fsync(directory_.fd) == 0);
        require(checkpoint(true));
        Transaction tx(db);
        sample_age(db,retention_.clock());
        Statement update(db, "UPDATE authority SET state='retired',key=zeroblob(32) WHERE pico=?");
        update.put(1, pico);
        update.done();
        trim_retry(db,pico);
        if (prior->state != "retired" && count(db, pico, false) < reserve_capacity)
            disposition(db, pico, assignment, epoch, prior->boot, 0, "retired");
        execute(db, "UPDATE meta SET fence=1-fence");
        tx.commit(retention_,Write::Retirement);
        require((unlinkat(directory_.fd,marker.c_str(),0) == 0 || errno == ENOENT) && fsync(directory_.fd) == 0);
        retirement_intent_.clear();
        held_ = false;
        return true;
    } catch (const StorageFault&) {
        held_ = true;
        return false;
    }
}

std::optional<std::string> Receipts::receive(std::string_view bytes, const Route& route) {
    const auto r = decode(bytes);
    if (!r || r->kind == Kind::Ack || r->pi != pi_)
        return {};
    const std::lock_guard lock(mutex_);
    if (held_)
        return {};
    try {
        auto* db = db_.get();
        const auto source = authority(db, r->pico);
        if (!source || source->state != "active" || source->assignment != r->assignment ||
            source->epoch != r->epoch || source->route != route_bytes(route) ||
            r->generation < source->generation || !authenticate(*r, source->key))
            return {};
        const bool newer = r->generation > source->generation;
        if (newer ? r->boot == source->boot || previously_accepted(db, r->pico, r->assignment, r->boot)
                  : r->boot != source->boot)
            return {};
        const auto completion_high = newer ? 0 : source->completion;
        const auto gap_high = newer ? 0 : source->gap;
        const bool is_gap = r->kind == Kind::Gap;
        if (is_gap ? r->sequence < gap_high || (r->sequence > gap_high && r->sequence - gap_high != 1)
                   : completion_high >= 256 && r->sequence <= completion_high - 256)
            return {};
        if (!checkpoint(true))
            return {};
        const bool ordinary = ordinary_room() && checkpoint();
        Transaction tx(db);
        sample_age(db,retention_.clock());
        bool duplicate = false, conflict = false;
        {
            Statement existing(db, "SELECT digest,payload FROM retry WHERE pico=? AND assignment=?"
                                   " AND epoch=? AND boot=? AND sequence=? AND kind=?");
            existing.put(1, r->pico);
            existing.put(2, r->assignment);
            existing.put(3, r->epoch);
            existing.put(4, r->boot);
            existing.put(5, r->sequence);
            existing.put(6, name(r->kind));
            if (existing.row()) {
                duplicate = existing.string(0) == r->digest && existing.string(1) == bytes;
                conflict = !duplicate;
            }
        }
        if (!duplicate) {
            const auto guards = count(db,r->pico,false);
            // Once a terminal hold has been recorded, the last published
            // invalidations are the last provable coverage for this Pico.
            if (guards > reserve_capacity)
                return {};
            bool targeted = false;
            if (!is_gap) {
                const auto occurrence = decimal(r->completion.at("occurrence").get_ref<const std::string&>());
                const auto prior = preceding_run(db,r->pico,r->boot,occurrence);
                if (prior && occurrence <= prior->last) {
                    disposition(db,r->pico,prior->assignment,prior->epoch,r->boot,
                                prior->sequence + (occurrence-prior->first),"completion_conflict",r->digest);
                    targeted = true;
                }
            }
            if (conflict) {
                disposition(db,r->pico,r->assignment,r->epoch,r->boot,r->sequence,
                            is_gap ? "gap_conflict" : "completion_conflict",r->digest);
            }
            if (conflict || targeted) {
                // A single datagram may invalidate two distinct originals. Keep
                // three emergency slots for both targets and this terminal marker.
                if (count(db,r->pico,false) > reserve_capacity)
                    disposition(db,r->pico,r->assignment,r->epoch,r->boot,0,"coverage_hold");
                tx.commit();
                return {};
            }
        }
        if (duplicate) {
            execute(db, "UPDATE meta SET fence=1-fence");
            tx.commit(retention_, Write::AckFence);
            return acknowledgment(*r, source->key);
        }
        const auto reserved = count(db, r->pico, false);
        if ((!retention_.enabled && count(db, r->pico, true) >= receipt_capacity) || reserved >= reserve_capacity ||
            (newer && reserved + 2 > reserve_capacity))
            return {};
        if (!ordinary)
            return {};
        if (newer) {
            disposition(db, r->pico, r->assignment, r->epoch, source->boot, source->generation, "boot_closed");
            disposition(db, r->pico, r->assignment, r->epoch, r->boot, r->generation, "boot");
        }
        Statement capacity(db,"SELECT head FROM lane WHERE name='pico'");
        require(capacity.row() && capacity.integer(0) < INT64_MAX);
        Statement insert(db, is_gap ?
            "INSERT INTO publication(position,pico,assignment,epoch,boot,sequence,kind,occurrence,digest,payload)"
            " VALUES((SELECT head+1 FROM lane WHERE name='pico'),?,?,?,?,?,'gap',NULL,?,?)" :
            "INSERT INTO publication(position,pico,assignment,epoch,boot,sequence,kind,occurrence,digest,payload)"
            " VALUES((SELECT head+1 FROM lane WHERE name='pico'),?,?,?,?,?,'completion',?,?,?)");
        insert.put(1, r->pico);
        insert.put(2, r->assignment);
        insert.put(3, r->epoch);
        insert.put(4, r->boot);
        insert.put(5, r->sequence);
        if (!is_gap)
            insert.put(6, r->completion.at("occurrence").get_ref<const std::string&>());
        insert.put(is_gap ? 6 : 7, r->digest);
        insert.put(is_gap ? 7 : 8, bytes);
        insert.done();
        const auto position = sqlite3_last_insert_rowid(db);
        index_publication(db);
        if (is_gap)
            freeze_gap(db,position,*r);
        else
            bind_occurrence(db,r->pico,r->boot,r->assignment,r->epoch,
                            decimal(r->completion.at("occurrence").get_ref<const std::string&>()),r->sequence);
        Statement retry(db, "INSERT INTO retry SELECT pico,assignment,epoch,boot,sequence,kind,payload,digest"
                            " FROM publication WHERE position=?");
        retry.put_position(1,position);
        retry.done();
        advance(db, r->pico, r->boot, r->generation,
                is_gap ? completion_high : std::max(completion_high, r->sequence),
                is_gap ? r->sequence : gap_high);
        trim_retry(db,r->pico);
        tx.commit(retention_, Write::Publication);
        return acknowledgment(*r, source->key);
    } catch (const StorageFault&) {
        return {};
    }
}

std::string Receipts::observation(std::optional<std::string_view> position) {
    const std::lock_guard lock(mutex_);
    if (held_)
        return R"({"state":"unavailable"})";
    try {
        auto* db = db_.get();
        const auto cursor = [&](std::int64_t n) { return "01." + incarnation_ + "." + std::to_string(n); };
        Statement bounds(db, "SELECT head,ordinal,floor,floor_ordinal,migrated_head,migrated_count"
                             " FROM lane WHERE name='pico'");
        require(bounds.row());
        const auto head = bounds.integer(0), head_ordinal = bounds.integer(1);
        const auto floor = bounds.integer(2), floor_ordinal = bounds.integer(3);
        const auto migrated_head = bounds.integer(4), migrated_count = bounds.integer(5);
        Json result{{"pi",pi_},{"origin",cursor(floor)},{"head",cursor(head)},
                    {"floor_ordinal",std::to_string(floor_ordinal)},{"head_ordinal",std::to_string(head_ordinal)}};
        if (!position) {
            result.update(Json{{"state","available"},{"incarnation",incarnation_},{"coverage","unknown"}});
            return result.dump();
        }
        const auto refuse = [&](std::string_view reason) {
            result.update(Json{{"state","resync"},{"reason",reason},{"after",*position}});
            return result.dump();
        };
        const auto prefix = "01." + incarnation_ + ".";
        if (!position->starts_with(prefix))
            return refuse("stream_changed");
        const auto digits = position->substr(prefix.size());
        std::int64_t after = 0;
        const auto parsed = std::from_chars(digits.data(), digits.data() + digits.size(), after);
        if (parsed.ec != std::errc{} || parsed.ptr != digits.end() || after < 0 || std::to_string(after) != digits)
            return refuse("invalid_position");
        if (after > head)
            return refuse("position_future");
        std::int64_t after_ordinal = after;
        if (after > migrated_head) {
            after_ordinal = (after - migrated_head) + migrated_count;
        } else if (after && migrated_head != migrated_count) {
            Statement issued(db, "SELECT ordinal FROM issued WHERE position=?");
            issued.put_position(1, after);
            if (!issued.row())
                return refuse("invalid_position");
            after_ordinal = issued.integer(0);
        }
        result.update(Json{{"after",*position},{"after_ordinal",std::to_string(after_ordinal)}});
        if (after < floor) {
            result["state"] = "expired";
            return result.dump();
        }
        Statement rows(db, "SELECT position,pico,assignment,epoch,boot,sequence,kind,payload,digest,occurrence"
                           " FROM publication WHERE position>? ORDER BY position LIMIT 32");
        rows.put_position(1, after);
        auto records = Json::array();
        while (rows.row()) {
            after = rows.integer(0);
            const auto pico = rows.string(1), assignment = rows.string(2), boot = rows.string(4);
            const auto payload = rows.string(7), kind = rows.string(6);
            const auto source_sequence = rows.number(5);
            Json record{{"position",cursor(after)},{"pico",pico},{"pi",pi_},{"assignment",assignment},
                        {"boot",boot.empty() ? Json(nullptr) : Json(boot)},{"epoch",std::to_string(rows.number(3))},
                        {"sequence",std::to_string(source_sequence)},{"kind",kind}};
            if (kind == "completion" || kind == "gap") {
                const auto parsed_record = verified_receipt(payload,kind,pico,pi_,assignment,boot,rows.number(3),
                                                            source_sequence,rows.string(9),rows.string(8));
                if (!parsed_record) {
                    record["kind"] = "incomplete_frame";
                    record["coverage"] = "unknown";
                    records.push_back(std::move(record));
                    continue;
                }
                record["boot_generation"] = Json::parse(parsed_record->unsigned_bytes)[6];
                const auto& body = parsed_record->body;
                if (kind == "completion") {
                    record["completion"] = parsed_record->completion;
                } else {
                    Statement frozen(db, "SELECT missing FROM gap_projection WHERE position=?");
                    frozen.put_position(1,after);
                    require(frozen.row());
                    auto ranges = Json::parse(frozen.string(0),nullptr,false);
                    require(ranges.is_null() || (ranges.is_array() && ranges.size() <= 32));
                    record["gap"] = {{"reason",body[0]},{"missing_at_receipt",std::move(ranges)}};
                }
            } else {
                require((kind == "boot" || kind == "boot_closed" || kind == "epoch_closed" ||
                         kind == "retired" || kind == "coverage_hold" || kind == "completion_conflict" || kind == "gap_conflict") &&
                        payload.empty() && rows.string(9).empty());
                record["coverage"] = "unknown";
            }
            records.push_back(std::move(record));
        }
        const auto remaining = head_ordinal - after_ordinal;
        require(remaining >= 0 && records.size() == std::min<std::uint64_t>(32, remaining));
        result.update(Json{{"state","ready"},{"next",cursor(after)},
                           {"next_ordinal",std::to_string(after_ordinal + records.size())},
                           {"records",std::move(records)}});
        return result.dump();
    } catch (const StorageFault&) {
        return R"({"state":"unavailable"})";
    }
}

} // namespace wsprrypi::history_udp
