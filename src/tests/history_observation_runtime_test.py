#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read-only package checks and optional actual-main simulated Linux validation."""
import argparse
import configparser
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
OPTION = "--history-observation"
RUNTIME = Path("/run/wsprrypi-observation/producer.sock")
SIMULATED = ["--backend", "simulated", "--no-web", "--qrss-message", "E",
             "--qrss-frequency", "14097100", "--qrss-dot-seconds", "0.02"]

def packaging():
    unit = (ROOT / "systemd/generic.service").read_text()
    server = configparser.ConfigParser(interpolation=None, strict=False)
    server.read_string(unit)
    service = server["Service"]
    assert (service["User"], service["Group"], service["UMask"]) == ("root", "www-data", "0077")
    assert service["ExecStart"] == "%EXEC_START%"
    assert OPTION not in unit
    assert "wsprry-history-observe" not in unit
    guide = (ROOT / "docs/development/history-observation/README.md").read_text()
    assert "/etc/systemd/system/wsprrypi.service.d/60-history-observation.conf" in guide
    assert ("\n[Service]\nExecStart=\n"
            "ExecStart=/usr/local/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state "
            + OPTION + "\n") in guide
    print("History observation service template and opt-in override fixture passed")

def cli(binary):
    for arguments in ([OPTION + "=true"], [OPTION + "="], [OPTION, OPTION], ["--history-observatio"]):
        failed = subprocess.run([binary, *SIMULATED, *arguments], capture_output=True, text=True, timeout=5)
        assert failed.returncode != 0 and "takes no value" in failed.stdout + failed.stderr, failed
    help_text = subprocess.run([binary, "--help"], capture_output=True, text=True, timeout=5)
    assert help_text.returncode == 0 and OPTION in help_text.stdout + help_text.stderr, help_text
    print("History observation actual-main flag and duplicate/value refusal passed")

def native_run(binary, work, *options):
    return subprocess.run([binary, *SIMULATED, *options], cwd=work, umask=0o077,
                          env={**os.environ, "WSPRRYPI_DISABLE_HARDWARE_ACCESS": "1"},
                          capture_output=True, text=True, timeout=15)

def completed(result):
    log = result.stdout + result.stderr
    assert result.returncode == 0 and "Completed transmission" in log, log
    return log

def linux_unprovisioned(binary, work):
    assert not RUNTIME.parent.exists(), "Requires a clean disposable /run"
    log = completed(native_run(binary, work))
    assert "History observation" not in log and not RUNTIME.parent.exists()
    for message in (OPTION, OPTION + "=true"):
        # Leading dashes can be part of a valid keyed message. Verify that
        # option-shaped values do not reach the runtime switch parser.
        arguments = SIMULATED.copy()
        arguments[arguments.index("--qrss-message") + 1] = message
        result = subprocess.run([binary, *arguments], cwd=work, umask=0o077,
                                env={**os.environ, "WSPRRYPI_DISABLE_HARDWARE_ACCESS": "1"},
                                capture_output=True, text=True, timeout=20)
        log = completed(result)
        assert "History observation" not in log and not RUNTIME.parent.exists()
    log = completed(native_run(binary, work, OPTION))
    assert "History observation awaiting store initialization." in log and not RUNTIME.parent.exists()
    print("Actual Linux main completed simulated execution with observation disabled and before store initialization")

def linux_provisioned(binary, work):
    # The caller supplies disposable fixture accounts. Connecting uses the
    # same separate-UID verification code as the standalone socket checks.
    assert not RUNTIME.parent.exists(), "Requires a clean disposable /run"
    from history_observation_socket_test import request, READER, GROUP
    helper = Path(__file__).with_name("history_observation_socket_test.py")
    log_path = work / "backend.log"
    wspr = ["--backend", "simulated", "--no-web", "--terminate", "100", "--no-offset",
            "AA0NT", "EM18", "20", "20m"]
    with log_path.open("w") as log, subprocess.Popen(
            [binary, *wspr, OPTION], cwd=work, umask=0o077,
            env={**os.environ, "WSPRRYPI_DISABLE_HARDWARE_ACCESS": "1"},
            stdout=log, stderr=subprocess.STDOUT) as process:
        try:
            # The production root-only initialization command also serves a native-only Pi.
            admin = Path("/run/wsprrypi-history-ingress")
            deadline = time.monotonic()+8
            while not (admin/"enrollment.sock").exists():
                assert process.poll() is None and time.monotonic() < deadline, log_path.read_text()
                time.sleep(0.02)
            subprocess.run([binary,"history-enrollment","initialize"],check=True,timeout=8)
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                assert process.poll() is None, log_path.read_text()
                if RUNTIME.exists() and "Completed transmission" in log_path.read_text():
                    break
                time.sleep(0.02)
            else:
                raise AssertionError(log_path.read_text())
            describe = subprocess.check_output(
                [sys.executable, str(helper), "--client", str(RUNTIME), "exchange", request("describe").hex()],
                user=READER, group=READER, extra_groups=(GROUP,), timeout=8)
            descriptor = json.loads(describe)
            cursor = descriptor["window"]["oldest_start"]
            terminal = None
            while terminal is None and time.monotonic() < deadline:
                page = subprocess.check_output(
                    [sys.executable, str(helper), "--client", str(RUNTIME), "exchange", request("read", position=cursor).hex()],
                    user=READER, group=READER, extra_groups=(GROUP,), timeout=8)
                terminal = next((row["terminal"] for row in json.loads(page)["records"]
                                 if row["kind"] == "terminal"), None)
            assert terminal is not None, log_path.read_text()
            assert terminal["outcome"] == "complete" and terminal["context"]["trust"] == "software_fixture"
            with subprocess.Popen(
                    [sys.executable, str(helper), "--client", str(RUNTIME), "stall", request("describe").hex()],
                    user=READER, group=READER, extra_groups=(GROUP,),
                    stdout=subprocess.PIPE, text=True) as reader:
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(reader.stdout, selectors.EVENT_READ)
                        assert selector.select(2) and reader.stdout.readline().strip() == "stalling"
                    completed_before = log_path.read_text().count("Completed transmission")
                    progress_deadline = time.monotonic() + 2
                    while log_path.read_text().count("Completed transmission") == completed_before:
                        assert time.monotonic() < progress_deadline and reader.poll() is None, log_path.read_text()
                        time.sleep(0.02)
                finally:
                    if reader.poll() is None:
                        reader.terminate()
                    reader.wait(2)
        finally:
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
            try:
                process.wait(6)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise
    assert process.returncode == 0 and not RUNTIME.exists(), log_path.read_text()
    print("Actual Linux main exported confirmed simulated completion, progressed with a stalled reader, and removed its socket")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, nargs="?")
    parser.add_argument("--linux-fixture", choices=("unprovisioned", "provisioned"))
    options = parser.parse_args()
    packaging()
    if options.binary:
        binary = options.binary.resolve()
        cli(binary)
        if options.linux_fixture:
            assert sys.platform.startswith("linux") and os.geteuid() == 0 and Path("/.dockerenv").exists()
            with tempfile.TemporaryDirectory(prefix="pi-history-main-") as work:
                test = linux_unprovisioned if options.linux_fixture == "unprovisioned" else linux_provisioned
                test(binary, Path(work))

if __name__ == "__main__":
    main()
