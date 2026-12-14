#!/usr/bin/env python3
"""Drive fourteen fixture days and reconcile independently cursor-paged native and signed Pico records."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from history_observation_socket_test import TestSocket, GROUP, READER, connection, exchange, request


def reader(endpoint, peers):
    cursors = {}
    counted = {"native": 0, "pico": 0}
    progress = {f"{i:032x}": 0 for i in range(1, peers+1)}
    first_pressure = {}
    retained_seconds = {}
    def read(op, **fields):
        with connection(endpoint) as peer:
            return exchange(peer, request(op, **fields))
    last_native = 0
    runs = {}
    for line in sys.stdin:
        slots = int(line)
        if not cursors:
            desc = read("describe")
            cursors.update(native=desc["window"]["oldest_start"], pico=desc["pico"]["origin"])
        for lane in cursors:
            while True:
                doc = read("read" if lane == "native" else "read_pico", position=cursors[lane])
                part = doc if lane == "native" else doc["pico"]
                assert doc["kind"] == ("page" if lane == "native" else "pico_page")
                floor = (doc["window"]["oldest_start"] if lane == "native" else part["origin"]).split(".")[-1]
                floor = int(floor, 16 if lane == "native" else 10)
                # Before the seventh day all ordinary slots must remain available.
                aged = max(0, slots-5040)
                expected_floor = (3*aged if lane == "native" else peers*(aged+1) if aged else 0)
                if lane == "native":
                    first_slot = floor//3 + 1
                else:
                    first_slot = max(1,(floor-peers)//peers + 1)
                retained_seconds[lane] = max(0, slots-first_slot)*120
                if floor > expected_floor:
                    first_pressure.setdefault(lane, slots)
                for row in part["records"]:
                    if lane == "native":
                        last_native += 1
                        assert int(row["seq"]) == last_native
                        phase = (last_native-1) % 3
                        if phase < 2:
                            assert row["kind"] == "context" and row["phase"] == ("admitted","started")[phase]
                        else:
                            terminal = row["terminal"]
                            assert terminal["outcome"] == "complete" and terminal["cleanup"] == "confirmed"
                            assert terminal["context"]["trust"] == "software_fixture"
                            boot = row["process_boot"]
                            runs[boot] = runs.get(boot, 0)+1
                            assert int(terminal["context"]["key"]["run"]) == runs[boot]
                            counted[lane] += 1
                    elif row["kind"] != "boot":
                        assert row["kind"] == "completion" and row["pico"] in progress
                        progress[row["pico"]] += 1
                        assert int(row["sequence"]) == int(row["completion"]["occurrence"]) == progress[row["pico"]]
                        counted[lane] += 1
                cursors[lane] = part["next"]
                head = doc["window"]["head"] if lane == "native" else part["head"]
                if cursors[lane] == head:
                    break
        assert counted == {"native":slots,"pico":slots*peers}
        print(json.dumps({"frames":counted,"native_boots":len(runs),"first_pressure_slot":first_pressure,"oldest_retained_age_s":retained_seconds}), flush=True)


def restart_check(binary):
    fixture = TestSocket()
    fixture.setUp()
    try:
        with tempfile.TemporaryDirectory() as db, subprocess.Popen(
            [sys.executable, __file__, "--reader", str(fixture.endpoint), "2"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, user=READER, group=READER,
            extra_groups=(GROUP,),
        ) as helper:
            args = [binary, db, fixture.run_dir, fixture.etc, "2", "30720"]
            def advance(process, value):
                process.stdin.write(f"{value}\n")
                process.stdin.flush()
                return process.stdout.readline().strip()
            for offset in (0, 32):
                with subprocess.Popen(args + (["--resume", str(offset)] if offset else []),
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, umask=0o077) as host:
                    assert fixture.await_line(host) == "ready"
                    assert int(advance(host,32)) == offset+32
                    if not offset:
                        # The reader will drain through 32 before the owner exits.
                        evidence = json.loads(advance(helper,32))
                        assert evidence["native_boots"] == 1
                    else:
                        evidence = json.loads(advance(helper,64))
                        assert evidence["native_boots"] == 2 and evidence["frames"] == {"native":64,"pico":128}
                    host.stdin.close()
                    assert json.loads(host.stdout.readline())["slots"] == offset+32
                    assert host.wait(timeout=8) == 0
            helper.stdin.close()
            assert helper.wait(timeout=8) == 0
            print("Separate reader resumed both checkpoints across a producer process restart.", flush=True)
    finally:
        fixture.doCleanups()


def workload(binary, n, slots, pages):
    fixture = TestSocket()
    fixture.setUp()
    try:
        with tempfile.TemporaryDirectory() as db, subprocess.Popen(
            [binary, db, fixture.run_dir, fixture.etc, str(n), str(pages)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, umask=0o077
        ) as host:
            assert fixture.await_line(host) == "ready"
            with subprocess.Popen([sys.executable, __file__, "--reader", str(fixture.endpoint), str(n)],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, user=READER, group=READER,
                    extra_groups=(GROUP,)) as helper:
                burst = 1 if pages < 30720 else 32
                for start in range(0, slots, burst):
                    chunk = min(burst,slots-start)
                    host.stdin.write(f"{chunk}\n")
                    host.stdin.flush()
                    assert int(host.stdout.readline()) == start+chunk
                    helper.stdin.write(f"{start+chunk}\n")
                    helper.stdin.flush()
                    evidence = json.loads(helper.stdout.readline())
                helper.stdin.close()
                assert helper.wait(timeout=8) == 0
            host.stdin.close()
            summary = json.loads(host.stdout.readline())
            assert host.wait(timeout=8) == 0
            assert summary["callbacks"]["thread_cpu"]["p99_ns"] <= 50000
            assert summary["callbacks"]["thread_cpu"]["max_ns"] <= 250000
            if pages == 30720 and slots >= 10080:
                assert not evidence["first_pressure_slot"]
                assert all(604560 <= span < 604800 for span in evidence["oldest_retained_age_s"].values())
            elif pages < 30720:
                assert set(evidence["first_pressure_slot"]) == {"native","pico"}
            print(json.dumps(dict(summary, **evidence)), flush=True)
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--reader":
        reader(sys.argv[2],int(sys.argv[3]))
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("binary",type=Path)
        parser.add_argument("--restart", action="store_true")
        parser.add_argument("--stall", action="store_true")
        parser.add_argument("--slots",default=10080,type=int)
        parser.add_argument("--picos",default=2,type=int)
        parser.add_argument("--pages",default=30720,type=int)
        args = parser.parse_args()
        if args.restart:
            restart_check(args.binary.resolve())
        elif args.stall:
            with tempfile.TemporaryDirectory() as db:
                subprocess.run([args.binary.resolve(), db, "-", "-", "1", "30720", "--stall"], check=True, timeout=20)
        else:
            workload(args.binary.resolve(),args.picos,args.slots,args.pages)
