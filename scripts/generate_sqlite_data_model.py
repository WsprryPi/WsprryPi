"""Refresh the engineering ER diagrams from the two embedded SQLite schemas."""

import argparse
from pathlib import Path
import re
import sqlite3
import sys


ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = ROOT / "docs/development/sqlite-data-model.md"


def state_schema():
    source = (ROOT / "src/application_storage/sqlite_state_store.cpp").read_text()
    # These string constants also define the closed schema accepted on open.
    definitions = re.findall(r'constexpr std::string_view \w+_schema\s*=\s*"([^"]+)";', source)
    if not definitions or len(definitions) != len(re.findall(r'\bCREATE\s+(?:TABLE|(?:UNIQUE\s+)?INDEX|VIEW|TRIGGER)\b', source, re.I)):
        raise ValueError("Review the state store schema declarations")
    identifiers = re.findall(r'exec\("(PRAGMA (?:user_version|application_id)=\d+)"\);', source)
    if len(identifiers) != 2:
        raise ValueError("Review the state store format identifiers")
    return ";\n".join(identifiers + definitions) + ";"


def history_schema():
    source = (ROOT / "src/history_udp/receipts.cpp").read_text()
    match = re.search(r'constexpr auto schema = R"SQL\((.*?)\)SQL";', source, re.S)
    if not match:
        raise ValueError("Review the History store schema declaration")
    current = re.search(r'constexpr auto retention_schema = R"SQL\((.*?)\)SQL";', source, re.S)
    if not current:
        raise ValueError("Review the History retention schema declaration")
    return match[1].strip() + "\n" + current[1].strip()


def diagram(schema, relationship):
    db = sqlite3.connect(":memory:")
    try:
        db.executescript(schema)
        tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT GLOB 'sqlite_*' ORDER BY name")
        lines = ["```mermaid", "erDiagram", "    " + relationship]
        for (table,) in tables:
            unique = set()
            for (index,) in db.execute('SELECT name FROM pragma_index_list(?) WHERE "unique" AND NOT partial', (table,)):
                columns = db.execute("SELECT name FROM pragma_index_info(?)", (index,)).fetchall()
                if len(columns) == 1:
                    unique.add(columns[0][0])
            lines.append(f"    {table} {{")
            for name, kind, pk in db.execute("SELECT name, type, pk FROM pragma_table_info(?) ORDER BY cid", (table,)):
                key = " PK" if pk else " UK" if name in unique else ""
                lines.append(f"        {kind} {name}{key}")
            lines.append("    }")
    finally:
        db.close()
    lines.extend(["```", "", "<details>", "<summary>SQLite definitions</summary>", "", "```sql",
                  schema, "```", "", "</details>"])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report stale diagrams without writing")
    args = parser.parse_args()
    original = DOCUMENT.read_text()
    updated = original
    for store, schema, relationship in (
        ("state.sqlite3", state_schema(), 'records ||--|| record_versions : "versioned by kind"'),
        ("history-receipts.sqlite3", history_schema(), ('authority ||..o{ publication : "shares Pico identity"\n'
         '    lane ||--o{ timeline : "orders committed publications"\n'
         '    lane ||..o{ issued : "maps sparse trial Pico cursors"\n'
         '    publication ||--o| gap_projection : "freezes missing sequences"\n'
         '    timeline ||..o| native_record : "indexes native positions"\n'
         '    timeline ||..o| publication : "indexes Pico positions"\n'
         '    age_clock ||..o{ timeline : "dates committed rows"\n'
         '    authority ||..o{ assigned : "remembers assignment IDs"\n'
         '    authority ||..o{ retry : "retains eligible exact retries"\n'
         '    authority ||..o{ occurrence_run : "binds boot occurrences"\n'
         '    authority ||..o{ disposition_guard : "preserves lifecycle and conflicts"')),
    ):
        start, end = f"<!-- BEGIN {store} -->", f"<!-- END {store} -->"
        if updated.count(start) != 1 or updated.count(end) != 1:
            raise ValueError(f"Expected one generated section for {store}")
        before, section = updated.split(start)
        _, after = section.split(end)
        updated = before + start + "\n\n" + diagram(schema, relationship) + "\n\n" + end + after
    if updated != original:
        if args.check:
            sys.exit("SQLite data model is stale. Run python3 scripts/generate_sqlite_data_model.py")
        DOCUMENT.write_text(updated)


if __name__ == "__main__":
    main()
