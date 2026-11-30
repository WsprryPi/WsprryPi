"""Compare the unmodified trial owner's evidence with the candidate migration and replay."""
import argparse
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile


def run(binary, operation, path, value=0, cursor=None, refuse=False):
    result = subprocess.run([binary, operation, path, str(value), *([cursor] if cursor else [])],
                            text=True,capture_output=True,timeout=90)
    if refuse:
        assert result.returncode == 2, result
        return
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def rows(binary, path, origin):
    output = []
    while True:
        part = run(binary,"read",path,0,origin)
        output.extend(part["records"])
        if part["next"] == part["head"]:
            return output
        origin = part["next"]


def check(old, new, root):
    # A saturated trial owner could retire a pending authority without writing a
    # disposition. A later pending authority overwrote the last copy of its ID.
    prior_states = []
    for lost in ("a","b"):
        directory = root / ("saturated-" + lost)
        directory.mkdir(mode=0o700)
        run(old,"trial-saturated",directory,lost)
        with sqlite3.connect(directory/"history-receipts.sqlite3") as trial:
            assert trial.execute("SELECT count(*) FROM publication WHERE kind NOT IN ('gap','completion')").fetchone() == (128,)
            state = list(trial.iterdump())
            assert not any(lost*32 in statement for statement in state if statement.startswith('INSERT INTO "authority"'))
            prior_states.append(state)
    assert prior_states[0] == prior_states[1]
    for label, count in (("empty",0),("sparse",1),("full",2048)):
        folder = root/label
        folder.mkdir(mode=0o700)
        original = run(old,"trial",folder,count)
        db = folder/"history-receipts.sqlite3"
        with sqlite3.connect(db) as con:
            if label == "sparse":
                con.execute("UPDATE publication SET position=3 WHERE position=2")
            authority = con.execute("SELECT * FROM authority ORDER BY pico").fetchall()
        before = rows(old,folder,original["origin"])
        if label == "full":
            assert len([r for r in before if r["kind"] == "completion"]) == 2048
            assert {r[8] for r in authority} == {"pending","active","retired"}
        if label == "sparse":
            corrupt = root/"corrupt"
            shutil.copytree(folder,corrupt)
            with sqlite3.connect(corrupt/db.name) as con:
                con.execute("UPDATE publication SET digest='' WHERE kind='completion'")
            run(new,"read",corrupt,refuse=True)
            with sqlite3.connect(corrupt/db.name) as con:
                assert con.execute("PRAGMA user_version").fetchone() == (1,)
                assert con.execute("SELECT count(*) FROM sqlite_schema WHERE name='lane'").fetchone() == (0,)
        if label == "sparse":
            for kind in ("migration","expiry","fence","clean","publication"):
                for after in (False,True):
                    case = root / f"{kind}-{after}"
                    shutil.copytree(folder, case)
                    if kind != "migration":
                        run(new,"read",case)
                    with sqlite3.connect(case/db.name) as connection:
                        fence, = connection.execute("SELECT fence FROM meta").fetchone()
                    crash = subprocess.run([new,f"cut-{kind}-" + ("after" if after else "before"),
                                            case,"691200"], capture_output=True,timeout=15)
                    assert crash.returncode == 73,(kind,crash)
                    with sqlite3.connect(case/db.name) as connection:
                        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
                        version, = connection.execute("PRAGMA user_version").fetchone()
                        if kind == "migration":
                            assert version == 1+after
                        elif kind == "expiry":
                            assert connection.execute("SELECT floor FROM lane WHERE name='pico'").fetchone() == (3*after,)
                            assert connection.execute("SELECT count(*) FROM publication").fetchone() == (0 if after else 2,)
                        elif kind == "fence":
                            assert connection.execute("SELECT fence FROM meta").fetchone() == (fence ^ after,)
                        elif kind == "clean":
                            assert connection.execute("SELECT clean FROM native_session").fetchone() == (after,)
                        else:
                            assert connection.execute("SELECT head FROM lane WHERE name='native'").fetchone() == (after,)
                            assert connection.execute("SELECT count(*) FROM native_record").fetchone() == (after,)
                    run(new,"read",case,691201)
                    if kind == "fence":
                        run(new,"retry",case,691201)
        migrated = run(new,"read",folder)
        assert migrated["incarnation"] == original["incarnation"]
        assert int(migrated["head_ordinal"]) == len(before)
        assert rows(new,folder,migrated["origin"]) == before
        with sqlite3.connect(db) as con:
            assert con.execute("SELECT * FROM authority ORDER BY pico").fetchall() == authority
            assert con.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        run(old,"read",folder,refuse=True)
        if label == "sparse":
            scope = migrated["head"].rsplit(".",1)[0]
            assert run(new,"read",folder,0,scope+".2")["reason"] == "invalid_position"
            assert run(new,"expire",folder,604799)["floor_ordinal"] == "0"
            floor = run(new,"expire",folder,604800)
            assert floor["origin"] == floor["head"] == scope+".3"
            assert floor["floor_ordinal"] == floor["head_ordinal"] == "2"
            expired = run(new,"read",folder,604801,scope+".1")
            assert expired["state"] == "expired" and expired["after_ordinal"] == "1"
            assert run(new,"read",folder,604801,scope+".2")["reason"] == "invalid_position"
            assert run(new,"retry",folder,691200)["head"] == floor["head"]
    print("Verified full, empty, sparse, corrupted, pending, and retired trial store cases.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("trial",type=Path)
    parser.add_argument("candidate",type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as root:
        check(args.trial.resolve(),args.candidate.resolve(),Path(root))
