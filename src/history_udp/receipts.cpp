// SPDX-License-Identifier: MIT
#include "history_udp/receipts.hpp"

#include <algorithm>
#include <cerrno>
#include <charconv>
#include <filesystem>
#include <stdexcept>
#include <fcntl.h>
#include <sys/stat.h>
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

constexpr std::int64_t receipt_capacity = 2048, reserve_capacity = 128;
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
        : "SELECT count(*) FROM publication WHERE pico=? AND kind NOT IN ('completion','gap')";
    Statement statement(db, select);
    statement.put(1, pico);
    require(statement.row());
    return statement.integer(0);
}

void disposition(sqlite3* db, std::string_view pico, std::string_view assignment,
                 std::uint32_t epoch, std::string_view boot, std::uint64_t sequence,
                 std::string_view kind, std::string_view digest = "") {
    Statement stmt(db, "INSERT INTO publication(pico,assignment,epoch,boot,sequence,kind,digest,payload)"
                        "VALUES(?,?,?,?,?,?,?,'') ON CONFLICT DO NOTHING");
    stmt.put(1, pico);
    stmt.put(2, assignment);
    stmt.put(3, epoch);
    stmt.put(4, boot);
    stmt.put(5, sequence);
    stmt.put(6, kind);
    stmt.put(7, digest);
    stmt.done();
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
    Statement stmt(db, "SELECT 1 FROM publication WHERE pico=? AND assignment=? AND boot=? AND kind='boot'");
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

Receipts::~Receipts() = default;

void Receipts::Close::operator()(sqlite3* db) const { sqlite3_close(db); }

Receipts::Receipts(const std::string& directory, std::string pi, std::string incarnation, Open mode)
    : pi_(std::move(pi)), incarnation_(incarnation), path_(directory + "/history-receipts.sqlite3") {
    require(id(pi_) && id(incarnation));
    struct stat entry{};
    require(!lstat(directory.c_str(), &entry) && S_ISDIR(entry.st_mode) &&
            (entry.st_mode & 07777) == 0700 && entry.st_uid == geteuid());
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
    require(sqlite3_busy_timeout(db, 400) == SQLITE_OK &&
            sqlite3_db_config(db, SQLITE_DBCONFIG_DEFENSIVE, 1, nullptr) == SQLITE_OK);
    execute(db, "PRAGMA trusted_schema=OFF; PRAGMA foreign_keys=ON; PRAGMA wal_autocheckpoint=0;");
    if (mode == Open::Initialize)
        execute(db, "PRAGMA page_size=4096; PRAGMA journal_mode=WAL");
    execute(db, "PRAGMA synchronous=FULL; PRAGMA max_page_count=32768");
    {
        Statement page(db, "PRAGMA page_size"), mode_check(db, "PRAGMA journal_mode"),
                  sync(db, "PRAGMA synchronous"), capacity(db, "PRAGMA max_page_count");
        require(page.row() && page.integer(0) == 4096 && mode_check.row() && mode_check.string(0) == "wal" &&
                sync.row() && sync.integer(0) == 2 && capacity.row() && capacity.integer(0) == 32768);
    }
    if (mode == Open::Initialize) {
        Transaction tx(db);
        execute(db, schema);
        Statement meta(db, "INSERT INTO meta VALUES(?,?,0)");
        meta.put(1, pi_);
        meta.put(2, incarnation);
        meta.done();
        tx.commit();
        const auto fd = open(directory.c_str(), O_RDONLY | O_NOFOLLOW | O_DIRECTORY | O_CLOEXEC);
        require(fd >= 0);
        const auto synced = fsync(fd);
        close(fd);
        require(synced == 0);
    }
    {
        sqlite3* memory = nullptr;
        const auto opened = sqlite3_open(":memory:", &memory);
        const std::unique_ptr<sqlite3, Close> reference(memory);
        require(opened == SQLITE_OK);
        execute(reference.get(), schema);
        constexpr auto listing = "SELECT type,name,tbl_name,coalesce(sql,'') FROM sqlite_schema ORDER BY name";
        Statement expected(reference.get(), listing), saved(db, listing);
        while (expected.row()) {
            require(saved.row());
            for (int column = 0; column < 4; ++column)
                require(expected.string(column) == saved.string(column));
        }
        require(!saved.row());
    }
    {
        Statement schemaId(db, "PRAGMA application_id"), version(db, "PRAGMA user_version"),
                  integrity(db, "PRAGMA quick_check"), meta(db, "SELECT pi,incarnation,fence FROM meta");
        require(schemaId.row() && schemaId.integer(0) == 1464354896 && version.row() && version.integer(0) == 1 &&
                integrity.row() && integrity.string(0) == "ok" && !integrity.row());
        require(meta.row() && meta.string(0) == pi_ && meta.string(1) == incarnation &&
                (meta.integer(2) == 0 || meta.integer(2) == 1) && !meta.row());
    }
}

bool Receipts::checkpoint() {
    std::error_code error;
    const auto size = std::filesystem::file_size(path_ + "-wal", error);
    if (error == std::errc::no_such_file_or_directory || (!error && size < wal_threshold))
        return true;
    return !error && sqlite3_wal_checkpoint_v2(db_.get(), nullptr, SQLITE_CHECKPOINT_TRUNCATE,
                                               nullptr, nullptr) == SQLITE_OK;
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
            Statement old(db, "SELECT 1 FROM publication WHERE assignment=?");
            old.put(1, candidate.assignment);
            if (old.row())
                return false;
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
        require(checkpoint());
        auto* db = db_.get();
        Transaction tx(db);
        const auto prior = authority(db, pico);
        if (!prior || prior->assignment != assignment || prior->epoch != epoch)
            return false;
        if (prior->state == "retired") {
            execute(db, "UPDATE meta SET fence=1-fence");
            tx.commit();
            return true;
        }
        Statement update(db, "UPDATE authority SET state='retired',key=zeroblob(32) WHERE pico=?");
        update.put(1, pico);
        update.done();
        if (count(db, pico, false) < reserve_capacity)
            disposition(db, pico, assignment, epoch, prior->boot, 0, "retired");
        tx.commit();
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
        if (!checkpoint())
            return {};
        Transaction tx(db);
        bool duplicate = false, conflict = false;
        {
            Statement existing(db, "SELECT digest,payload FROM publication WHERE pico=? AND assignment=?"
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
        if (!is_gap && !duplicate) {
            Statement occurrences(db, "SELECT assignment,epoch,sequence FROM publication"
                                      " WHERE pico=? AND boot=? AND occurrence=? AND kind='completion'");
            occurrences.put(1, r->pico);
            occurrences.put(2, r->boot);
            occurrences.put(3, r->completion.at("occurrence").get_ref<const std::string&>());
            if (occurrences.row()) {
                // Invalidate the binding a reader could already have counted, including across rotation.
                if (count(db, r->pico, false) < reserve_capacity)
                    disposition(db, r->pico, occurrences.string(0), occurrences.number(1), r->boot,
                                occurrences.number(2), "completion_conflict", r->digest);
                if (!conflict) {
                    tx.commit();
                    return {};
                }
            }
        }
        if (conflict) {
            if (count(db, r->pico, false) < reserve_capacity)
                disposition(db, r->pico, r->assignment, r->epoch, r->boot, r->sequence,
                            is_gap ? "gap_conflict" : "completion_conflict", r->digest);
            tx.commit();
            return {};
        }
        if (duplicate) {
            execute(db, "UPDATE meta SET fence=1-fence");
            tx.commit();
            return acknowledgment(*r, source->key);
        }
        const auto reserved = count(db, r->pico, false);
        if (count(db, r->pico, true) >= receipt_capacity || reserved >= reserve_capacity ||
            (newer && reserved + 2 > reserve_capacity))
            return {};
        if (newer) {
            disposition(db, r->pico, r->assignment, r->epoch, source->boot, source->generation, "boot_closed");
            disposition(db, r->pico, r->assignment, r->epoch, r->boot, r->generation, "boot");
        }
        Statement insert(db, is_gap ?
            "INSERT INTO publication(pico,assignment,epoch,boot,sequence,kind,occurrence,digest,payload)"
            " VALUES(?,?,?,?,?,'gap',NULL,?,?)" :
            "INSERT INTO publication(pico,assignment,epoch,boot,sequence,kind,occurrence,digest,payload)"
            " VALUES(?,?,?,?,?,'completion',?,?,?)");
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
        advance(db, r->pico, r->boot, r->generation,
                is_gap ? completion_high : std::max(completion_high, r->sequence),
                is_gap ? r->sequence : gap_high);
        tx.commit();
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
        std::int64_t head;
        {
            Statement latest(db, "SELECT coalesce(max(position),0) FROM publication");
            require(latest.row());
            head = latest.integer(0);
        }
        if (!position)
            return Json{{"state","available"},{"incarnation",incarnation_},{"origin",cursor(0)},
                        {"head",cursor(head)},{"coverage","unknown"}}.dump();
        const auto prefix = "01." + incarnation_ + ".";
        Json reset{{"state","resync"},{"origin",cursor(0)},{"head",cursor(head)}};
        if (!position->starts_with(prefix))
            return reset.dump();
        const auto digits = position->substr(prefix.size());
        std::int64_t after = 0;
        const auto parsed = std::from_chars(digits.data(), digits.data() + digits.size(), after);
        if (parsed.ec != std::errc{} || parsed.ptr != digits.end() || after < 0 || after > head ||
            std::to_string(after) != digits)
            return reset.dump();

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
                const auto parsed_record = decode_stored(payload);
                if (!parsed_record && kind == "completion") {
                    // A retained timing-only WSPR receipt predates frame capture. Preserve
                    // its identity and cursor without granting it live wire admission.
                    auto saved = Json::parse(payload, nullptr, false);
                    require(saved.is_array() && saved.size() == 11 && saved.dump() == payload &&
                            saved[0] == version && saved[1] == kind && saved[2] == pico &&
                            saved[3] == pi_ && saved[4] == assignment && saved[5] == boot &&
                            saved[7] == record["epoch"] && saved[8] == record["sequence"] &&
                            saved[9].is_array() && saved[9].size() == 8 && saved[9][2] == "wspr" &&
                            saved[9][1] == rows.string(9));
                    saved.erase(10);
                    require(digest(saved.dump()) == rows.string(8));
                    record["kind"] = "incomplete_frame";
                    record["coverage"] = "unknown";
                    records.push_back(std::move(record));
                    continue;
                }
                require(parsed_record && kind == name(parsed_record->kind) &&
                        parsed_record->pi == pi_ && parsed_record->pico == pico &&
                        parsed_record->assignment == assignment && parsed_record->boot == boot &&
                        parsed_record->epoch == rows.number(3) && parsed_record->sequence == source_sequence &&
                        parsed_record->digest == rows.string(8));
                if (kind == "completion")
                    require(parsed_record->completion.at("occurrence") == rows.string(9));
                else
                    require(rows.string(9).empty());
                record["boot_generation"] = Json::parse(parsed_record->unsigned_bytes)[6];
                const auto& body = parsed_record->body;
                if (kind == "completion") {
                    record["completion"] = parsed_record->completion;
                } else {
                    Json ranges = nullptr;
                    if (!body[1].is_null()) {
                        const auto first = body[1].get<std::string>(), last = body[2].get<std::string>();
                        std::uint64_t start{}, end{};
                        (void)std::from_chars(first.data(), first.data() + first.size(), start);
                        (void)std::from_chars(last.data(), last.data() + last.size(), end);
                        Statement accepted(db, "SELECT sequence FROM publication WHERE pico=? AND assignment=?"
                            " AND epoch=? AND boot=? AND kind='completion' AND sequence BETWEEN ? AND ?"
                            " AND position<? ORDER BY sequence");
                        accepted.put(1, pico);
                        accepted.put(2, assignment);
                        accepted.put(3, rows.number(3));
                        accepted.put(4, boot);
                        accepted.put(5, start);
                        accepted.put(6, end);
                        accepted.put_position(7, after);
                        ranges = Json::array();
                        bool exhausted = false;
                        while (accepted.row() && ranges.size() <= 32) {
                            const auto sequence = accepted.number(0);
                            if (sequence > start)
                                ranges.push_back(Json::array({std::to_string(start), std::to_string(sequence - 1)}));
                            if (sequence == UINT64_MAX) {
                                exhausted = true;
                                break;
                            }
                            start = sequence + 1;
                        }
                        if (!exhausted && start <= end)
                            ranges.push_back(Json::array({std::to_string(start), std::to_string(end)}));
                        if (ranges.size() > 32)
                            ranges = nullptr;
                    }
                    record["gap"] = {{"reason",body[0]},{"missing_at_receipt",std::move(ranges)}};
                }
            } else {
                require((kind == "boot" || kind == "boot_closed" || kind == "epoch_closed" ||
                         kind == "retired" || kind == "completion_conflict" || kind == "gap_conflict") &&
                        payload.empty() && rows.string(9).empty());
                record["coverage"] = "unknown";
            }
            records.push_back(std::move(record));
        }
        return Json{{"state","ready"},{"head",cursor(head)},{"next",cursor(after)},
                    {"records",std::move(records)}}.dump();
    } catch (const StorageFault&) {
        return R"({"state":"unavailable"})";
    }
}

} // namespace wsprrypi::history_udp
