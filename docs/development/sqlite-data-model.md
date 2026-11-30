# SQLite data model

WsprryPi keeps application state and Pico History receipts in separate SQLite files. Each diagram shows the application tables in one file. Edges show relationships maintained by the backend. Neither schema declares SQL foreign keys. Expand the SQL below each diagram for the exact constraints and indexes.

## Application state · `state.sqlite3`

`metadata` stores three values shared by the whole database: the installation identity, role, and current revision. Each `records` row holds one serialized payload keyed by its kind, such as configuration or catalog. The store writes its matching `record_versions` row in the same transaction and verifies that the record revision is positive and at most the database revision. [Storage contract](sqlite-storage-contract.md#sqlite-primitive-contract) · [State store implementation](../../src/application_storage/sqlite_state_store.cpp)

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

<!-- BEGIN history-receipts.sqlite3 -->

```mermaid
erDiagram
    authority ||..o{ publication : "shares Pico identity"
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
    meta {
        TEXT pi
        TEXT incarnation
        INTEGER fence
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
```

</details>

<!-- END history-receipts.sqlite3 -->

`position` orders publications within a store incarnation. The composite unique key identifies a publication by Pico, assignment, epoch, boot, sequence, and kind. The partial unique index also prevents a Pico from publishing the same occurrence twice during a boot. Rows with a null occurrence are exempt from that index.

## Updating the diagrams

After changing either schema, run `python3 scripts/generate_sqlite_data_model.py` from the repository root. Review the relationship lines and accompanying prose whenever a storage owner changes how rows relate. Run `python3 scripts/generate_sqlite_data_model.py --check` to verify the generated sections against the source definitions.
