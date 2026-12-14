"""Compare the unmodified trial owner's evidence with the candidate migration and replay."""
import argparse
import json
import os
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


def protected_footprint(old, new, root):
    # Measure the real table and index pages at all eight lifetime quotas. This
    # synthetic sizing database is separate from the admission/replay fixtures.
    folder = root/"footprint"
    folder.mkdir(mode=0o700)
    run(old,"trial",folder)
    run(new,"read",folder)
    def u64(value):
        return value.to_bytes(8,"big")
    with sqlite3.connect(folder/"history-receipts.sqlite3") as db:
        for peer in range(8):
            pico, boot = f"{peer:032x}", f"{peer+8:032x}"
            assignment = f"{peer*256:032x}"
            db.executemany("INSERT INTO assigned VALUES(?,?)",
                           ((f"{peer*256+i:032x}",pico) for i in range(256)))
            db.executemany("INSERT INTO retry VALUES(?,?,?,?,?,?,?,?)",
                           ((pico,assignment,u64(1),boot,u64(i+1),"completion" if i<256 else "gap",
                             "x"*480,"f"*64) for i in range(257)))
            db.executemany("INSERT INTO disposition_guard VALUES(?,?,?,?,?,?)",
                           ((pico,assignment,u64(1),boot,u64(i),"completion_conflict") for i in range(259)))
            db.executemany("INSERT INTO occurrence_run VALUES(?,?,?,?,?,?,?,?)",
                           ((pico,boot,u64(2*i+1),u64(2*i+1),assignment,u64(1),u64(i+1),u64(i+1))
                            for i in range(4096)))
        db.executemany("INSERT INTO issued VALUES(?,?)", ((i*2,i) for i in range(1,8*(2048+128)+1)))
        pages = dict(db.execute("SELECT name,sum(pgsize) FROM dbstat GROUP BY name"))
        groups = {
            "assigned": ["assigned","assignments_by_pico"],
            "retry": ["retry"],
            "dispositions": ["disposition_guard","guarded_assignment"],
            "occurrences": ["occurrence_run","admitted_sequences"],
            "sparse_prefix": ["issued","sqlite_autoindex_issued_1"],
        }
        measured = {label:sum(pages[name] for name in names) for label,names in groups.items()}
        assert sum(measured.values()) < 120*1024**2
        print("Protected table and index bytes at eight-Pico quotas:",json.dumps(measured,sort_keys=True))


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
    for lost in ("a","b"):
        run(new,"commission",root/("saturated-" + lost))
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
            for kind in ("migration","expiry","fence","clean","publication","retire"):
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
                        elif kind == "retire":
                            assert connection.execute("SELECT state FROM authority").fetchone() == ("retired" if after else "active",)
                            assert list(case.glob("retirement.pending.*"))
                        elif kind == "clean":
                            assert connection.execute("SELECT clean FROM native_session").fetchone() == (after,)
                        else:
                            assert connection.execute("SELECT head FROM lane WHERE name='native'").fetchone() == (after,)
                            assert connection.execute("SELECT count(*) FROM native_record").fetchone() == (after,)
                    run(new,"read",case,691201)
                    if kind == "retire":
                        assert run(new,"read",case) == {"state":"unavailable"}
                        run(new,"retire",case)
                        assert not list(case.glob("retirement.pending.*"))
                        assert subprocess.run([new,"probe-fence",case,"0"]).returncode == 3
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
        if label == "full":
            assert int(run(new,"production-next",folder)["head_ordinal"]) == len(before)+1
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
    for scenario in ("time","pinned"):
        directory = root/scenario
        directory.mkdir(mode=0o700)
        run(old,"trial",directory,1)
        run(new,"read",directory)
        db = directory/"history-receipts.sqlite3"
        if scenario == "pinned":
            with sqlite3.connect(db) as pin:
                pin.execute("BEGIN")
                initial = pin.execute("SELECT count(*) FROM publication").fetchone()
                run(new,"pressure",directory)
                assert pin.execute("SELECT count(*) FROM publication").fetchone() == initial
                peak=sum(f.stat().st_size for f in directory.iterdir())
                assert 8*1024**2 <= peak <= 268435456
            with sqlite3.connect(db) as checked:
                assert checked.execute("SELECT state,hex(key) FROM authority").fetchone() == ("retired","00"*32)
            print(f"Pinned WAL refused new intake, allowed exact fence and retirement; observed {peak} bytes.")
        else:
            start=1700000000
            for elapsed,boot,wall,trust,expected in (
                    (100,"fixture",start+100,"trusted",100),
                    (101,"fixture",start+900000,"trusted",100),
                    (102,"fixture",start+102,"trusted",100),
                    (103,"fixture",start+103,"trusted",100),
                    (104,"fixture",start+104,"trusted",101),
                    (0,"new",start+2000000,"unknown",101),
                    (500,"new",start+2000500,"unknown",101),
                    (501,"new",start+2000501,"trusted",101),
                    (502,"new",start+2000502,"trusted",102)):
                subprocess.run([new,"clock",directory,str(elapsed),boot,str(wall),trust],check=True,capture_output=True)
                with sqlite3.connect(db) as clock:
                    assert clock.execute("SELECT age FROM age_clock").fetchone() == (expected,)
                    assert clock.execute("SELECT floor FROM lane WHERE name='pico'").fetchone() == (0,)
    protected_footprint(old,new,root)
    print("Verified full, empty, sparse, corrupted, pending, and retired trial store cases.")


def full_filesystem(old,new,root):
    # Require a dedicated small tmpfs mount. Never fill a workstation volume.
    assert os.path.ismount(root) and root.is_dir()
    stats=os.statvfs(root)
    assert 0 < stats.f_blocks*stats.f_frsize <= 64*1024**2 and not any(root.iterdir())
    directory=root/"fixture"
    directory.mkdir(mode=0o700)
    run(old,"trial",directory,1)
    for phase in ("migration","fence"):
        pad=root/"fixture-filler"
        with pad.open("wb") as full:
            os.posix_fallocate(full.fileno(),0,os.statvfs(root).f_bavail*stats.f_frsize)
        if phase == "migration":
            run(new,"read",directory,refuse=True)
        else:
            trial=subprocess.run([new,"probe-fence",directory,"0"],capture_output=True)
            assert trial.returncode in (2,3),trial
        pad.unlink()
        if phase == "migration":
            with sqlite3.connect(directory/"history-receipts.sqlite3") as db:
                assert db.execute("PRAGMA user_version").fetchone() == (1,)
        window=run(new,"read",directory)
        assert window["head_ordinal"] == "2"
        run(new,"retry",directory)
    print("Full disposable filesystem refused migration and retry fence; prior evidence recovered unchanged.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("trial",type=Path)
    parser.add_argument("candidate",type=Path)
    parser.add_argument("--empty-tmpfs",type=Path)
    args = parser.parse_args()
    if args.empty_tmpfs:
        full_filesystem(args.trial.resolve(),args.candidate.resolve(),args.empty_tmpfs)
    with tempfile.TemporaryDirectory() as root:
        check(args.trial.resolve(),args.candidate.resolve(),Path(root))
