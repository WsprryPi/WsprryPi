# SQLite data model

WsprryPi keeps application state and native/Pico History in separate SQLite files. Each diagram shows the application tables in one file. Edges show relationships maintained by the backend. The History schema also enforces foreign keys for timeline lane membership and stored Gap projections. Expand the SQL below each diagram for the exact constraints and indexes.

## Application state · `state.sqlite3`

`metadata` stores three values shared by the whole database: the installation identity, role, and current revision. Each `records` row holds one serialized payload keyed by its kind, such as configuration or catalog. The store writes its matching `record_versions` row in the same transaction and verifies that the record revision is positive and at most the database revision. [Storage contract](sqlite-storage-contract.md#sqlite-primitive-contract) · [State store implementation](../../src/application_storage/sqlite_state_store.cpp)

The Pi configuration payload can include private `cw_profiles` data. `Last` identifies the modulation represented by the ordinary `CW` section, including while WSPR is selected. The two other modulation names each hold an independent CW settings object. Older payloads without the private object use their existing CW settings to initialize the profiles on the first switch. Profiles share the configuration row and revision.

<!-- BEGIN state.sqlite3 -->

```mermaid
erDiagram
    records ||--|| record_versions : "versioned by kind"
    metadata {
        TEXT key PK
        TEXT value
    }
    record_versions {
        TEXT kind PK
        TEXT revision
    }
    records {
        TEXT kind PK
        BLOB payload
    }
```

<details>
<summary>SQLite definitions</summary>

```sql
PRAGMA application_id=1465077842;
PRAGMA user_version=1;
CREATE TABLE metadata (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE records (kind TEXT PRIMARY KEY NOT NULL, payload BLOB NOT NULL CHECK(length(payload)<=1048576)) WITHOUT ROWID;
CREATE TABLE record_versions (kind TEXT PRIMARY KEY NOT NULL, revision TEXT NOT NULL) WITHOUT ROWID;
```

</details>

<!-- END state.sqlite3 -->

## Pico History receipts · `history-receipts.sqlite3`

`meta` holds one row for the Pi identity, store incarnation, and transaction fence bit. Each `authority` row describes the current enrollment for one Pico. The backend checks that authority when accepting a receipt. Each `publication` row preserves the Pico, assignment, epoch, and boot that applied when it was written. A Pico can accumulate many publications across key rotations and re-enrollments, so its current assignment and epoch can differ from those on an older row. [Enrollment and receipt contract](history-observation/pico-udp/enrollment-and-receipt.md#pi-ingress-and-durable-receipts) · [Receipt store implementation](../../src/history_udp/receipts.cpp)

The History writer owns both publication lanes and their independent heads, floors, and ordinal counts. Each retained position has one timeline entry and one lane-specific record. Native session state tracks the current process and the possibility of an uncommitted tail. Retained native evidence keeps the process that produced it across session changes. The age clock advances only over trusted elapsed intervals. The sparse issued-position map survives public expiry. Retry, assignment, occurrence, and disposition evidence support admission after the corresponding public rows expire. A Gap projection is attached to its public receipt and expires with it.

<!-- BEGIN history-receipts.sqlite3 -->

```mermaid
erDiagram
    authority ||..o{ publication : "shares Pico identity"
    lane ||--o{ timeline : "orders committed publications"
    lane ||..o{ issued : "maps sparse trial Pico cursors"
    publication ||--o| gap_projection : "freezes missing sequences"
    timeline ||..o| native_record : "indexes native positions"
    timeline ||..o| publication : "indexes Pico positions"
    age_clock ||..o{ timeline : "dates committed rows"
    authority ||..o{ assigned : "remembers assignment IDs"
    authority ||..o{ retry : "retains eligible exact retries"
    authority ||..o{ occurrence_run : "binds boot occurrences"
    authority ||..o{ disposition_guard : "preserves lifecycle and conflicts"
    age_clock {
        INTEGER singleton PK
        INTEGER age
        TEXT boot
        INTEGER wall
        INTEGER elapsed
        INTEGER trusted
    }
    assigned {
        TEXT assignment PK
        TEXT pico
    }
    authority {
        TEXT pico PK
        TEXT assignment UK
        TEXT operation
        BLOB epoch
        BLOB key
        BLOB route
        TEXT profile
        TEXT ssid
        TEXT state
        BLOB generation
        TEXT boot
        BLOB completion
        BLOB gap
    }
    disposition_guard {
        TEXT pico PK
        TEXT assignment PK
        BLOB epoch PK
        TEXT boot PK
        BLOB sequence PK
        TEXT kind PK
    }
    gap_projection {
        INTEGER position PK
        TEXT missing
    }
    issued {
        INTEGER position PK
        INTEGER ordinal UK
    }
    lane {
        TEXT name PK
        INTEGER head
        INTEGER ordinal
        INTEGER floor
        INTEGER floor_ordinal
        INTEGER migrated_head
        INTEGER migrated_count
    }
    meta {
        TEXT pi
        TEXT incarnation
        INTEGER fence
    }
    native_record {
        INTEGER position PK
        TEXT process
        BLOB generation
        INTEGER terminal
        INTEGER source
        INTEGER cleanup
        TEXT payload
    }
    native_session {
        INTEGER singleton PK
        TEXT process
        INTEGER clean
        BLOB loss
        INTEGER uncertain
    }
    occurrence_run {
        TEXT pico PK
        TEXT boot PK
        BLOB first PK
        BLOB last
        TEXT assignment
        BLOB epoch
        BLOB first_sequence
        BLOB last_sequence
    }
    publication {
        INTEGER position PK
        TEXT pico
        TEXT assignment
        BLOB epoch
        TEXT boot
        BLOB sequence
        TEXT kind
        TEXT occurrence
        TEXT digest
        TEXT payload
    }
    retry {
        TEXT pico PK
        TEXT assignment PK
        BLOB epoch PK
        TEXT boot PK
        BLOB sequence PK
        TEXT kind PK
        TEXT payload
        TEXT digest
    }
    timeline {
        INTEGER commit_order PK
        TEXT lane
        INTEGER position
        INTEGER ordinal
        INTEGER committed
    }
```

<details>
<summary>SQLite definitions</summary>

```sql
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
```

</details>

<!-- END history-receipts.sqlite3 -->

`position` orders publications within a store incarnation. The composite unique key identifies a publication by Pico, assignment, epoch, boot, sequence, and kind. The partial unique index also prevents a Pico from publishing the same occurrence twice during a boot. Rows with a null occurrence are exempt from that index.

## Updating the diagrams

After changing either schema, run `python3 scripts/generate_sqlite_data_model.py` from the repository root. Review the relationship lines and accompanying prose whenever a storage owner changes how rows relate. Run `python3 scripts/generate_sqlite_data_model.py --check` to verify the generated sections against the source definitions.
