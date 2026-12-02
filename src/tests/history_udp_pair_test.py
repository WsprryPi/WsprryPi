#!/usr/bin/env python3
"""Two isolated Linux hosts. Exercise the real UDP worker, receipt owner, and framed reader."""
import argparse
import contextlib
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import time

from history_observation_socket_test import TestSocket, request


# The fixture clock starts at 2025-01-01 00:00:00 UTC. Its first admitted slot
# is 00:04:01. Use that input as the oracle even if every reported slot shifts.
FIRST_SLOT_NS = 1_735_689_841_000_000_000
PERIOD_NS = 120_000_000_000


def wait_for(probe, timeout=55):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = probe()
        if result:
            return result
        time.sleep(0.1)
    raise TimeoutError(probe)


def pico(args):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        udp.bind((args.source, 0))
        udp.connect((args.dest, 15514))
        udp.settimeout(1.2)

        def exchange(packet):
            udp.send(packet)
            try:
                return udp.recv(481)
            except TimeoutError:
                return None

        for scenario in ("--history-pair", "--history-overflow"):
            overflow = scenario == "--history-overflow"
            if overflow:
                wait_for(lambda: (args.sync / "start-overflow").exists())
            dropped_completion = None
            first_gap = None
            gap_attempts = 0
            with subprocess.Popen([args.binary, scenario, args.pi], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True) as sender:
                for index, line in enumerate(sender.stdout):
                    packet = line.strip().encode()
                    assert 0 < len(packet) <= 480
                    wire = json.loads(packet)
                    ack = wait_for(lambda: exchange(packet))
                    reply = json.loads(ack)
                    unsigned = json.dumps(wire[:-1], separators=(",", ":")).encode()
                    assert reply[:-1] == [
                        "wsprry-history-udp/1", "ack", *wire[2:9],
                        [wire[1], hashlib.sha256(unsigned).hexdigest()]]
                    if not overflow and index == 0:
                        (args.sync / "first-ack").touch()
                        wait_for(lambda: (args.sync / "reopened").exists())
                        dropped_completion = packet, ack
                        ack = b"drop"
                    elif dropped_completion and wire[5] == "a"*32 and wire[8] == "1":
                        assert (packet, ack) == dropped_completion
                        dropped_completion = None
                    if overflow and wire[1] == "gap":
                        assert wire[8:10] == ["1", ["overflow", "1", "2"]]
                        gap_attempts += 1
                        if gap_attempts == 1:
                            first_gap = (packet, ack)
                            (args.sync / "gap-ack").touch()
                            wait_for(lambda: (args.sync / "gap-reopened").exists())
                            ack = b"drop"
                        else:
                            assert (packet, ack) == first_gap
                    sender.stdin.write(ack.decode() + '\n')
                    sender.stdin.flush()
                    if overflow:
                        time.sleep(0.51)  # Stay within the worker's two-packets/s peer budget.
                assert sender.wait(timeout=5) == 0
            if overflow:
                assert gap_attempts == 2
                (args.sync / "overflow-acknowledged").touch()
            else:
                assert dropped_completion is None
                (args.sync / "acknowledged").touch()


def receiver(args):
    policy = {
        "schema": "host-udp-logging/1", "collector_id": args.pi, "revision": "fixture",
        "sender": {"enabled": False, "destination_ipv4": None, "destination_port": 5514,
                   "maximum_severity": 6, "event_codes": [], "rate": 16, "burst": 32,
                   "interface": None, "native_enabled": False, "usb_sources": []},
        "collector": {"enabled": True, "bind_ipv4": args.dest, "interface": "eth0",
                      "port": 15514, "peers": [{"slot": "pico", "ipv4": args.source}]},
    }
    Path("/var/lib/wsprrypi-logging/policy.json").write_text(json.dumps(policy))
    fixture = TestSocket()
    fixture.setUp()
    fixture.make_directory()
    try:
        @contextlib.contextmanager
        def serve(action):
            with subprocess.Popen([args.binary, action, args.pi, args.source, args.dest,
                                   fixture.run_dir, fixture.etc], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, umask=0o077) as process:
                try:
                    assert fixture.await_line(process) == "ready"
                    yield
                finally:
                    process.stdin.close()
                    assert process.wait(timeout=8) == 0

        def page(position):
            result = fixture.exchange(request("read_pico", position=position))
            assert result["major"] == 1 and result["kind"] == "pico_page"
            assert result["pico"]["state"] == "ready"
            return result["pico"]

        def expire(cursor, expected_head, days):
            (args.sync / "retention-clock").write_text(str(days*86400))
            def sample():
                reply = fixture.exchange(request("read_pico", position=cursor))["pico"]
                return reply if reply["state"] == "expired" else None
            result = wait_for(sample)
            assert result["after"] == cursor and result["origin"] == result["head"] == expected_head
            assert result["floor_ordinal"] == result["head_ordinal"]
            assert page(expected_head)["records"] == []

        with serve("initialize"):
            origin = fixture.exchange(request("describe"))["pico"]["origin"]
            (args.sync / "ready").touch()
            wait_for(lambda: (args.sync / "first-ack").exists())
            beginning = page(origin)
            first, = (r for r in beginning["records"] if r["kind"] == "completion")
            expire(origin, beginning["next"], 8)
        with serve("reopen"):
            assert page(beginning["next"])["records"] == []
            (args.sync / "reopened").touch()
            wait_for(lambda: (args.sync / "acknowledged").exists())
            replay = page(beginning["next"])
        with serve("reopen"):
            assert page(beginning["next"]) == replay
            assert fixture.exchange(request("read_pico", position=replay["next"]))["pico"]["records"] == []
        ledger = beginning["records"] + replay["records"]
        records = [r for r in ledger if r["kind"] == "completion"]
        assert records.count(first) == 1
        # Expected on-air identities for five accepted encoder frames across four boots.
        cases = [
            ("a", 1, 1, 2, 2, "PJ4/AA0NT", "EM18IG", "115d9ff043a67", None),
            ("a", 1, 2, 2, 3, "PJ4/AA0NT", "EM18IG", "2540b8d13a19a", None),
            ("b", 2, 1, 1, 1, "AA0NT", "EM18IG", "115d9ff30c465", None),
            ("c", 3, 1, 1, 2, "AA0NT/Q", "EM18", "115d9ff353d67", "AA0NT/00"),
            ("d", 4, 1, 1, 3, "<AA0NT>", "EM18IG", "2540b8d25709a", None),
        ]
        assert len(records) == len(cases) and first == records[0]
        for record, case in zip(records, cases):
            boot, generation, index, count, kind, call, grid, payload, alternate = case
            assert record["pi"] == args.pi and record["pico"] == "1"*32
            assert record["assignment"] == "3"*32 and record["boot"] == boot*32
            assert record["epoch"] == "1" and record["sequence"] == str(index)
            assert record["boot_generation"] == f"{generation:016x}"
            completed = record["completion"]
            slot = int(completed["planned_start_utc_ns"])
            assert completed["job"] == "e"*16 + f"{slot:016x}"
            assert completed["occurrence"] == str(index) and completed["cleanup"] == "device_confirmed_inactive"
            assert int(completed["start_monotonic_ns"]) < int(completed["end_monotonic_ns"])
            assert completed["mode"] == "wspr" and completed["duration_ns"] == "110592000000"
            assert slot == FIRST_SLOT_NS + (index - 1) * PERIOD_NS
            selector = {"state": "none" if kind == 1 else "unknown"}
            if count == 2:
                selector = {"state": "selected", "filter_id": 5 if index == 2 else 2}
            elif call in ("AA0NT/Q", "<AA0NT>"):
                selector = {"state": "selected", "i2c_pattern": 0 if call == "AA0NT/Q" else 255}
            assert completed["frame"] == {
                "rf_correction": dict(zip(("backend", "source", "effective_ppb", "manual_ppb"), {
                    "a": ("direct", "pps", 21000, 1000),
                    "b": ("direct", "manual", 1000, 1000),
                    "c": ("si5351", "manual", -500, -500),
                    "d": ("si5351", "pps", -20500, -500),
                }[boot])),
                "selector": selector,
                "index": index, "count": count, "type": kind, "first_planned_utc_ns": str(FIRST_SLOT_NS),
                "period_ns": "120000000000", "station_call": call, "station_grid": grid,
                "advertised_dbm": 37, "dial_hz": 3568600, "nominal_center_nhz": "3570100000000000",
                "placement_nhz": None, "payload50": payload, "alternate_call": alternate,
                "encoded_call": None if kind == 3 else call,
                "encoded_grid": {1: grid[:4], 2: None, 3: grid}[kind],
                "call_hash": (int(payload,16) >> 7) & 32767 if kind == 3 else None,
                "hash_input": call.strip("<>") if kind == 3 else None,
            }
        (args.sync / "replay.json").write_text(json.dumps(replay, indent=2) + '\n')

        def read_all(position):
            pages = []
            positions = {position}
            while True:
                part = page(position)
                pages.append(part)
                if not part["records"]:
                    assert position == part["next"] == part["head"]
                    return pages
                assert part["next"] == part["records"][-1]["position"]
                assert len(part["records"]) <= 32
                for record in part["records"]:
                    assert record["position"] not in positions
                    positions.add(record["position"])
                assert part["head"] == pages[0]["head"]
                position = part["next"]

        with serve("reopen"):
            (args.sync / "start-overflow").touch()
            wait_for(lambda: (args.sync / "gap-ack").exists())
            before_retry = page(replay["next"])
            gap, = (r for r in before_retry["records"] if r["kind"] == "gap")
            assert gap["boot"] == "e"*32 and gap["boot_generation"] == "0000000000000005"
            assert gap["sequence"] == "1" and gap["gap"] == {
                "reason": "overflow", "missing_at_receipt": [["1", "2"]]}
            expire(replay["next"], before_retry["next"], 16)
        with serve("reopen"):
            assert page(before_retry["next"])["records"] == []
            (args.sync / "gap-reopened").touch()
            wait_for(lambda: (args.sync / "overflow-acknowledged").exists(), timeout=180)
            pages = read_all(before_retry["next"])
        with serve("reopen"):
            assert read_all(before_retry["next"]) == pages
        new_records = before_retry["records"] + [r for part in pages for r in part["records"]]
        all_records = ledger + new_records
        assert len({r["position"] for r in all_records}) == len(all_records)
        assert int(pages[-1]["head_ordinal"]) == len(all_records)
        assert [r["kind"] for r in new_records] == ["boot_closed", "boot", "gap"] + ["completion"] * 128
        assert new_records[2] == gap
        boundaries = [(r["kind"], r["boot"], r["sequence"], r["coverage"])
                      for r in all_records if r["kind"] in ("boot", "boot_closed")]
        expected_boundaries = []
        for generation, boot in enumerate("abcde", start=1):
            expected_boundaries.append(("boot", boot*32, str(generation), "unknown"))
            if boot != "e":
                expected_boundaries.append(("boot_closed", boot*32, str(generation), "unknown"))
        assert boundaries == expected_boundaries
        assert len(all_records) == len(boundaries) + 1 + 5 + 128
        for record in all_records:
            assert (record["pi"], record["pico"], record["assignment"], record["epoch"]) == (
                args.pi, "1"*32, "3"*32, "1")
        single_frame = dict(records[2]["completion"]["frame"], rf_correction={
            "backend": None, "source": None, "effective_ppb": None, "manual_ppb": None,
        })
        for sequence, record in enumerate(new_records[3:], start=3):
            assert record["boot"] == gap["boot"] and record["boot_generation"] == gap["boot_generation"]
            assert record["sequence"] == record["completion"]["occurrence"] == str(sequence)
            slot = FIRST_SLOT_NS + (sequence - 1) * PERIOD_NS
            assert record["completion"]["planned_start_utc_ns"] == str(slot)
            assert record["completion"]["job"] == "e"*16 + f"{slot:016x}"
            assert record["completion"]["frame"] == dict(single_frame, first_planned_utc_ns=str(slot))
        (args.sync / "overflow-pages.json").write_text(json.dumps(pages, indent=2) + '\n')
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("receiver", "pico"))
    parser.add_argument("binary")
    parser.add_argument("source")
    parser.add_argument("dest")
    parser.add_argument("sync", type=Path)
    args = parser.parse_args()
    args.pi = hashlib.sha256(b"wsprrypi-wtp-device-v1:" + b"2"*32).hexdigest()[:32]
    (receiver if args.role == "receiver" else pico)(args)
