#!/usr/bin/env python3
"""Installed Linux regression. Run as root on a systemd host with a populated local journal."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import subprocess
import tempfile
import time


def apply_policy(directory, revision, enabled):
    machine = Path("/etc/machine-id").read_text().strip().encode()
    policy = {
        "schema": "host-udp-logging/1",
        "collector_id": hashlib.sha256(b"wsprrypi-wtp-device-v1:" + machine).hexdigest()[:32],
        "revision": revision,
        "sender": {"enabled": enabled, "destination_ipv4": "192.0.2.2",
                   "destination_port": 5514, "interface": "eth0", "maximum_severity": 6,
                   "event_codes": [], "rate": 16, "burst": 32, "native_enabled": False,
                   "usb_sources": []},
        "collector": {"enabled": False, "bind_ipv4": None, "port": 5514,
                      "interface": None, "peers": []},
    }
    pending = directory / "next.json"
    pending.write_text(json.dumps(policy))
    pending.chmod(0o644)
    pending.replace(directory / "policy.json")


def verify_revision(directory, pid, revision, enabled):
    deadline = time.monotonic() + 60
    path = directory / "status/status.json"
    while time.monotonic() < deadline:
        if path.exists():
            status = json.loads(path.read_text())["active"]
            if status["applied_revision"] == revision:
                break
        time.sleep(0.1)
    else:
        raise AssertionError(f"worker failed to apply {revision}")
    handles = []
    for fd in Path(f"/proc/{pid}/fd").iterdir():
        try:
            handles.append(os.readlink(fd))
        except FileNotFoundError:
            continue  # A transient policy or status file closed during inspection.
    mappings = Path(f"/proc/{pid}/maps").read_text()
    journal_files = any("/log/journal/" in handle for handle in handles)
    assert (journal_files or "/log/journal/" in mappings) == enabled, revision
    assert (status["sender"]["state"] == "disabled") == (not enabled), status


def main(worker):
    nobody = pwd.getpwnam("nobody")
    with tempfile.TemporaryDirectory(prefix="udp-journal-test-", dir="/run") as tmp:
        directory = Path(tmp)
        directory.chmod(0o755)
        status = directory / "status"
        status.mkdir()
        os.chown(status, nobody.pw_uid, nobody.pw_gid)
        unit = directory.name + ".service"
        apply_policy(directory, "initially-disabled", False)
        # The worker sees no host network and writes status only inside the fixture.
        subprocess.run(["systemd-run", "--quiet", "--collect", "--service-type=exec", "--unit", unit,
                        "-p", "User=nobody", "-p", "SupplementaryGroups=systemd-journal",
                        "-p", "PrivateNetwork=yes", "-p", "MemoryMax=32M", "-p", "TasksMax=2",
                        "-p", f"BindPaths={status}:/run/wsprrypi-log",
                        str(worker.resolve()), "--policy", str(directory / "policy.json")], check=True)
        try:
            pid = int(subprocess.check_output(["systemctl", "show", unit, "-p", "MainPID", "--value"]))
            assert pid > 1
            verify_revision(directory, pid, "initially-disabled", False)
            for revision, enabled in [("enable", True), ("disable", False), ("re-enable", True)]:
                apply_policy(directory, revision, enabled)
                verify_revision(directory, pid, revision, enabled)
        finally:
            subprocess.run(["systemctl", "stop", unit], check=True)
    print("PASS: the worker opens the forwarding journal on enable, closes it on disable, and reopens it on re-enable.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worker", type=Path)
    main(parser.parse_args().worker)
