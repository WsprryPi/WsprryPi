#!/usr/bin/env python3
"""Production main/loop recovery with explicit simulation and private fixtures."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import configparser
import copy
import errno
import hashlib
import json
import os
import socket
import sqlite3
from pathlib import Path
import subprocess
import tempfile
import time
from controller_only_test import request as raw_request
from software_backend_admission import backend_admission
from software_web_service import read_with_persistent_http_client, start_software_web_service, stop_software_web_service, wait_for_pairing_transport

_last_request = {}


def request(port, method, path, body=None, headers=None, with_revision=False, with_headers=False,
            *, wait_for_target_snapshot=False):
    # The production service deliberately refuses admission rather than waiting
    # for its gates. Exercise the requested operation once a gate is available,
    # keeping every byte, identity, revision, and operation ID unchanged. This
    # fixture never retries a lost response. Local snapshot probes that require
    # success also wait for a rate slot or a current authority observation.
    captured_headers = dict(headers) if headers is not None else None
    temporary = {409: "capacity"}
    if wait_for_target_snapshot:
        assert method == "GET", (method, path)
        temporary.update({429: "rate_limited", 503: "authority_pending"})
    deadline = time.monotonic() + 5
    while True:
        # Setup and negative probes share the production ten-request/second
        # budget. Pacing must not depend on the runner's execution speed.
        delay = .12 - (time.monotonic() - _last_request.get(port, 0))
        if delay > 0:
            time.sleep(delay)
        _last_request[port] = time.monotonic()
        result = raw_request(port, method, path, body, captured_headers,
                             with_revision=with_revision, with_headers=with_headers)
        status, response = result[:2]
        code = temporary.get(status)
        if code is None:
            return result
        refusal = {"contract": "Wsprry-Control/1", "schema": "target-error",
                   "error": {"code": code, "retryable": False}}
        try:
            document = json.loads(response)
            if document != refusal or document["error"]["retryable"] is not False:
                return result
        except (json.JSONDecodeError, UnicodeError):
            return result
        assert time.monotonic() < deadline, (method, path, status, response[:1024])
        time.sleep(.025)


def check_driver_display(port, expected):
    # Local presentation metadata must leave readiness unchanged in both
    # initial Setup and normal operation. Simulation cannot confirm hardware.
    for check in (False, True):
        status, reply, headers = request(port, "GET", "/api/control/v1/host/readiness",
            headers={"X-WsprryPi-Check-RP1": "1"} if check else {}, with_headers=True)
        assert status == 200 and json.loads(reply) == json.loads(expected), (status, reply)
        assert headers.get("X-WsprryPi-RP1-Driver") == ("unknown" if check else None), headers


def read_target_snapshot(port, device_id, resource):
    path = f"/api/control/v1/targets/{device_id}/{resource}"
    status, body = request(port, "GET", path, wait_for_target_snapshot=True)
    assert status == 200, (path, status, body[:1024])
    try:
        document = json.loads(body)
    except (json.JSONDecodeError, UnicodeError) as error:
        raise AssertionError((path, status, body[:1024])) from error
    assert (isinstance(document, dict) and document.get("contract") == "Wsprry-Control/1"
            and document.get("schema") == f"target-{resource}"
            and isinstance(document.get("binding"), dict)
            and document["binding"].get("device_id") == device_id), (path, status, body[:1024])
    return document


def scheduling_intent(executable, ledger):
    return json.loads(subprocess.check_output(
        [executable, str(ledger), "--route-observation", "--scheduling-intent"], timeout=5, stderr=subprocess.PIPE))


def check_interactive_enable(executable, ledger, port, record, context):
    route = "/api/control/v1/host/local-output/enable"
    status, body, before = request(port, "GET", "/api/control/v1/host/config", with_revision=True)
    assert status == 200 and before and json.loads(body)["config"]["Operation"]["Transmit"] is False
    status, body = request(port, "POST", route, "{}", {**context, "If-Match": '"stale"'})
    assert status == 412, (status, body)
    assert record("configuration")["configuration"]["Operation"]["Transmit"] is False

    status, body, committed = request(port, "POST", route, "{}", {**context, "If-Match": before},
                                      with_revision=True)
    assert status == 200 and committed and committed != before, (status, body, committed)
    output = json.loads(body)
    assert output["local_requested"] and output["local_effective"] and output["remote_admission_closed"], output
    status, body, current = request(port, "GET", "/api/control/v1/host/config", with_revision=True)
    assert status == 200 and current == committed and json.loads(body)["config"]["Operation"]["Transmit"] is True
    assert record("configuration")["configuration"]["Operation"]["Transmit"] is True
    assert scheduling_intent(executable, ledger)["effective"] is True
    status, body = request(port, "GET", "/version")
    assert status == 200 and json.loads(body)["wspr_version_raw"], (status, body)
    export = subprocess.run([executable, str(ledger), "--diagnostic-export"],
                            timeout=10, capture_output=True, text=True, check=True)
    document = json.loads(export.stdout)
    assert document["status"] == "available" and document["saved_settings"]["configuration"]["Operation"]["Transmit"] is True
    print("PASS: managed interactive enable commits its revision and the running daemon serves version and diagnostic reads")


def check_firmware_resume(executable, ledger, pid, enabled, idle, records, trace, barrier):
    # Only use fresh, disposable mounts in the isolated Linux software fixture.
    # Never create, replace, or remove an installed station's handback or hold.
    package = Path("/var/lib/wsprrypi-apt")
    installer = Path("/var/lib/wsprrypi")
    mounts = {line.split()[1]: line.split()[2] for line in Path("/proc/self/mounts").read_text().splitlines()}
    if (not __debug__ or not Path("/.dockerenv").exists() or os.geteuid() != 0 or
            any(mounts.get(str(root)) != "tmpfs" or any(root.iterdir()) for root in (package, installer))):
        raise RuntimeError("Resume test requires empty dedicated Docker tmpfs mounts for both private state roots")
    grant = {key: idle[key] for key in ("process", "configuration", "settings", "recurrence")}
    grant["pid"] = pid
    transaction = {"packageSchedule": True, "phase": "held", "restoring": True,
                   "targets": {"wsprrypi-core": "test"}, "configured": ["wsprrypi-core"],
                   "unpacked": ["wsprrypi-core"], "suspended": idle, "resumeSchedule": grant,
                   "station": {"schedule": enabled, "transmit": True, "route": enabled["route"]}}
    path = package / "handback" / "transaction.json"
    path.parent.mkdir(mode=0o700)
    data = json.dumps(transaction).encode()
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as output:
        output.write(data)
    command = [executable, str(ledger), "--resume-scheduling", hashlib.sha256(data).hexdigest()]
    pending = installer / "pico-usb-control" / "pending.json"
    pending.parent.mkdir(mode=0o700)
    pending.touch(mode=0o600, exist_ok=False)
    before = records()
    def events():
        return json.loads(trace.read_bytes())["events"] if trace.exists() else []
    offset = len(events())
    def check_busy(refused):
        assert refused.returncode == 2 and json.loads(refused.stderr)["error"] == "busy", refused
        assert scheduling_intent(executable, ledger) == idle and records() == before
        assert not any(e["kind"] == "execution_start" or e.get("rf_on") for e in events()[offset:])
        assert path.read_bytes() == data and pending.exists()
        pending.unlink()

    check_busy(subprocess.run(command, capture_output=True, text=True, timeout=10))

    def resume_after_validation(start_hold):
        assert not pending.exists()
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(subprocess.run, command, capture_output=True, text=True, timeout=10)
            # The owner holds both locks here. Do not issue another control request.
            assert barrier.recv(1) == b"R", "Resume did not reach the final grant check"
            assert records() == before and not result.done()
            if start_hold:
                pending.touch(mode=0o600, exist_ok=False)
            barrier.sendall(b"C")
            return result.result()

    check_busy(resume_after_validation(True))
    print("PASS: firmware maintenance after admission refused resume at the final grant check without publication or execution")
    resumed = resume_after_validation(False)
    assert resumed.returncode == 0 and json.loads(resumed.stdout) == {"scheduled": True}, resumed
    after = scheduling_intent(executable, ledger)
    assert after["effective"] and after["transmit"] and after["process"] == idle["process"], after
    assert int(after["generation"]) == int(idle["generation"]) + 1
    assert json.loads(records()["managed-settings"])["configuration"]["Operation"]["Transmit"] is True
    replay = subprocess.run(command, capture_output=True, text=True, timeout=10)
    assert replay.returncode == 2 and json.loads(replay.stderr)["error"] == "revision_conflict", replay
    assert scheduling_intent(executable, ledger) == after
    print("PASS: Linux firmware hold refused resume without publication or execution, then admitted the identical grant exactly once")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", required=True)
    parser.add_argument("--network-safety-off", action="store_true")
    parser.add_argument("--initialization", action="store_true")
    parser.add_argument("--policy-upgrade", action="store_true")
    parser.add_argument("--unsupported-backend", action="store_true")
    parser.add_argument("--firmware-resume", action="store_true",
                        help="Packaged Linux simulated fixture in a disposable container with private tmpfs mounts")
    args = parser.parse_args()
    if args.firmware_resume and (args.initialization or args.network_safety_off or args.policy_upgrade or args.unsupported_backend):
        parser.error("--firmware-resume requires the normal managed startup scenario")
    executable = str(Path(args.fixture).resolve())
    with backend_admission(executable), tempfile.TemporaryDirectory(prefix="pi-managed-main-") as temporary, ExitStack() as sockets:
        child_socket = None
        if args.firmware_resume:
            barrier, child_socket = socket.socketpair()
            sockets.enter_context(barrier)
            sockets.enter_context(child_socket)
            barrier.settimeout(5)
        root = Path(temporary)
        ini = root / "native.ini"
        ledger = root / "revocation-v1"
        trace = Path(str(ledger) + ".simulated-trace.json")
        for backend in ("gpio", "si5351"):
            rejected = subprocess.run([executable, str(ledger), "--backend", "simulated", "--backend", backend],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            assert rejected.returncode == 2, "The fixture must reject every physical override before main"
        assert not trace.exists() and not ledger.exists()
        source = configparser.ConfigParser(interpolation=None)
        source.optionxform = str
        source.read(Path(__file__).resolve().parents[2] / "config/wsprrypi.ini")
        source["Security"]["Privileged Network Safety"] = "insecure-disabled" if args.network_safety_off else "enforced"
        # Keep a native physical selection in the saved document; the fixture
        # selects simulation explicitly on its CLI without persisting it.
        source["Operation"]["Transmit Backend"] = "gpio"
        source["Operation"]["Enable on Boot"] = "Never"
        source["WSPR"].update({"Call Sign": "AA0NT", "Grid Square": "EM18", "TX Power": "20"})
        source["CW"]["Fade Shape"] = "raised_cosine"
        if not args.initialization and not args.policy_upgrade and not args.unsupported_backend:
            source["CW"]["Fade In Ms"] = "-1"
        if args.policy_upgrade:
            start = time.localtime(time.time() + 3)
            source["Operation"].update({"Transmit": "true", "Enable on Boot": "Always", "Mode": "QRSS"})
            source["CW"].update({"Message": "E", "Dot Seconds": "0.02", "Start Minute": str(start.tm_min),
                                  "Start Second": str(start.tm_sec), "Repeat Minutes": "1"})
        # Keep both listeners outside Linux's ephemeral client range. A
        # startup readiness probe can otherwise connect to its own socket.
        for port in range(24000, 25000, 2):
            with socket.socket() as http, socket.socket() as websocket:
                try:
                    http.bind(("127.0.0.1", port))
                    websocket.bind(("127.0.0.1", port + 1))
                    break
                except OSError as error:
                    if error.errno != errno.EADDRINUSE:
                        raise
        else:
            raise AssertionError("No free managed listener pair")
        source["Operation"]["Web Port"] = str(port)
        source["Operation"]["Socket Port"] = str(port + 1)
        with ini.open("w") as output:
            source.write(output)
        ini.chmod(0o600)
        state = root / "state"
        if args.initialization:
            ini.unlink()
            prepare = [executable, str(ledger), "--initialize-state", "--state-directory", str(state)]
        else:
            prepare = [executable, str(ledger), "--migrate-state", "--state-directory", str(state), "--ini-source", str(ini)]
        prepared = subprocess.run(prepare, capture_output=True, text=True, timeout=15)
        assert prepared.returncode == 0, prepared.stderr
        assert not ini.exists()
        def records():
            with sqlite3.connect((state / "generation-1/state.sqlite3").resolve().as_uri()+"?mode=ro", uri=True) as connection:
                return dict(connection.execute("SELECT kind,payload FROM records"))
        def record(kind):
            return json.loads(records()[kind])
        command = [executable, str(ledger), "--backend", "simulated", "--state-directory", str(state),
                   "--web-port", str(port), "--socket-port", str(port + 1),
                   "--socket-loopback-only", "--socket-loopback-family", "ipv4"]
        if args.unsupported_backend:
            # The migration command already rejects unsupported backends. Seed
            # the stored document directly to exercise ordinary process startup.
            unsupported_backend = "unsupported-backend"
            payload = record("configuration")
            payload["configuration"]["Operation"]["Transmit Backend"] = unsupported_backend
            configuration_before_startup = json.dumps(payload).encode()
            with sqlite3.connect(state / "generation-1/state.sqlite3") as connection:
                connection.execute("UPDATE records SET payload=? WHERE kind='configuration'",
                                   (configuration_before_startup,))
            refused = subprocess.run(command, capture_output=True, text=True, timeout=10)
            assert refused.returncode != 0 and "state_invalid_input" in refused.stdout + refused.stderr, refused
            assert not trace.exists() and not ledger.exists(), "Refused configuration initialized the transmitter owner"
            assert records()["configuration"] == configuration_before_startup
            assert not Path(str(ini) + ".sqlite-migrated").exists()
            print("PASS: obsolete INI sections and unsupported saved backend refused before transmitter selection or configuration rewrite")
            return
        with (root / "service.log").open("w") as log:
            env = os.environ.copy()
            if args.policy_upgrade:
                unit = configparser.ConfigParser(interpolation=None)
                unit.read(Path(__file__).resolve().parents[2] / "systemd/upgrade-idle.conf")
                flags = dict(entry.split("=", 1) for entry in unit["Service"]["Environment"].split())
                assert flags == {"WSPRRYPI_UPGRADE_IDLE": "1"}, flags
                env.update(flags)
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env)
            web = start_software_web_service([executable,str(ledger)],ledger,log)
            try:
                if args.policy_upgrade:
                    deadline = time.monotonic() + 10
                    while True:
                        assert process.poll() is None, (root / "service.log").read_text()
                        try:
                            status, reply = request(port, "GET", "/api/control/v1/host/readiness")
                            ready = json.loads(reply)
                            if status == 200 and ready["state"] == "ready":
                                break
                        except OSError:
                            pass
                        assert time.monotonic() < deadline, "Mandatory migration startup deadline"
                        time.sleep(.03)
                    base = "/api/control/v1/targets/" + ready["device_id"] + "/"
                    status, reply = request(port, "GET", base + "settings")
                    saved = json.loads(reply)
                    assert status == 200 and set(saved["saved"]["scheduling"]) == {"solar"}, reply
                    assert saved["saved"]["configuration"]["Operation"]["Transmit"] is False
                    assert saved["saved"]["configuration"]["Operation"]["Enable on Boot"] == "Always"
                    assert record("recurrence-authority")["state"] == "native"
                    probe = [executable, str(ledger), "--route-observation", "--scheduling-intent"]
                    intent = json.loads(subprocess.check_output(probe, timeout=5))
                    assert intent["station"] == ready["device_id"] and intent["schema"] == "scheduling-intent/1", intent
                    assert intent["effective"] is False and intent["transmit"] is False, intent
                    assert all(int(intent[key]) > 0 for key in ("configuration", "settings", "recurrence")), intent
                    assert json.loads(subprocess.check_output(probe, timeout=5)) == intent
                    time.sleep(3.5)
                    assert process.poll() is None, (root / "service.log").read_text()
                    events = json.loads(trace.read_text())["events"] if trace.exists() else []
                    assert not any(event["kind"] == "execution_start" or event.get("rf_on") for event in events), events
                    print("PASS: upgrade startup keeps the local schedule, preserves Always boot preference, and persists Transmit off without output")
                    return
                deadline = time.monotonic() + 10
                while True:
                    assert process.poll() is None, (root / "service.log").read_text()
                    try:
                        status, body = request(port, "GET", "/api/control/v1/host/readiness")
                        if status == 200 and json.loads(body)["state"] == "configuration_recovery":
                            break
                    except OSError:
                        pass
                    assert web.poll() is None and time.monotonic() < deadline, (root / "service.log").read_text()
                    time.sleep(0.03)
                if args.initialization:
                    check_driver_display(port, body)
                if not (args.initialization or args.network_safety_off):
                    # Leave a full rate window for eight first-attempt reads. The
                    # ordinary request helper retries capacity and would mask it.
                    expected_readiness = json.loads(body)
                    time.sleep(1.1)
                    with ThreadPoolExecutor(max_workers=8) as clients:
                        reads = [clients.submit(raw_request, port, "GET", "/api/control/v1/host/readiness")
                                 for _ in range(8)]
                        for read in reads:
                            status, reply = read.result(timeout=5)
                            assert status == 200 and json.loads(reply) == expected_readiness, (status, reply)
                    time.sleep(1.1)
                assert not ini.exists() and not ledger.exists()
                if not args.initialization:
                    assert not Path(str(ini)+".sqlite-migrated").exists()
                assert not trace.exists(), "Invalid startup must never construct or clean a backend"
                status, body = request(port, "GET", "/config")
                assert status == 409 and json.loads(body)["error"]["code"] == "recovery_required" and "draft" not in json.loads(body)
                for path in ("/config", "/api/control/v1/host/configuration-recovery"):
                    for denied in ({"Origin": "http://outside.invalid"}, {"X-WsprryPi-Client-Address": "203.0.113.42"}):
                        assert raw_request(port, "GET", path, headers=denied)[0] == 403
                status, body = raw_request(port, "GET", "/config", body="unexpected")
                assert status == 400 and json.loads(body)["error"]["code"] == "invalid_shape"
                status, body, headers = request(port, "GET", "/api/control/v1/host/configuration-recovery", with_headers=True)
                assert status == 200
                assert headers.get("X-WsprryPi-Onboard-Output") and headers.get("X-WsprryPi-Si5351-Build") in ("yes", "no")
                doc = json.loads(body)
                assert (doc["validation"] == "initialization") == args.initialization
                candidate = copy.deepcopy(doc["draft"])
                candidate["CW"]["Fade Shape"] = "raised_cosine"
                candidate["CW"]["Fade In Ms"] = 20
                candidate["Operation"].update({"Web Port": port, "Socket Port": port + 1})
                if args.initialization:
                    candidate["WSPR"].update({"Call Sign": "AA0NT", "Grid Square": "EM18", "TX Power": 20})
                assert "Unknown Section" not in candidate and "Unknown Server" not in candidate
                # Every other field must be an actual typed saved value;
                # the test may not silently insert defaults for omissions.
                assert not doc["defaulted_fields"], doc["defaulted_fields"]
                unavailable = [(section, key) for section, group in candidate.items()
                    for key, value in group.items() if isinstance(value, dict) and value.get("state") == "unavailable"]
                assert not unavailable, unavailable
                context = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json",
                           "X-WsprryPico-Request": "1"}
                status, _, session = request(port, "POST", "/api/control/v1/host/management-session",
                    json.dumps({"contract": "Wsprry-Control/1", "schema": "controller-browser-session"}), context, with_headers=True)
                assert status == 200
                context.update({"Cookie": session["Set-Cookie"].split(";")[0],
                    "X-WsprryPi-CSRF": session["X-WsprryPi-CSRF"], "If-Match": headers["ETag"]})
                mutation = json.dumps({"contract": "Wsprry-Control/1", "schema": "configuration-recovery-save",
                    "binding": doc["binding"], "capability_revision": doc["capability_revision"],
                    "expected_revision": doc["revision"], "operation_id": "e" * 32, "configuration": candidate})
                status, reply = request(port, "PUT", "/api/control/v1/host/configuration-recovery", mutation, context)
                assert status == 200, reply
                deadline = time.monotonic() + 10
                while True:
                    assert process.poll() is None, (root / "service.log").read_text()
                    status, body = request(port, "GET", "/config")
                    if status == 200:
                        break
                    assert status in (409, 503), body
                    assert time.monotonic() < deadline, (root / "service.log").read_text()
                    time.sleep(0.03)
                assert json.loads(body)["Operation"]["Transmit"] is False
                status, body = read_with_persistent_http_client(port, "/config")
                assert status == 200 and json.loads(body)["Operation"]["Transmit"] is False
                installed = record("recurrence-authority")
                assert installed["state"] == "native", installed
                assert record("managed-settings")["configuration"]["Operation"]["Transmit"] is False
                if not args.initialization:
                    assert len(installed["retirements"]) == 1, installed
                if trace.exists():
                    assert not any(event["kind"] == "execution_start" for event in json.loads(trace.read_text())["events"])
                if args.network_safety_off:
                    # Off remains the ordinary policy. Only exact native-host
                    # recovery/session observations have independent protection.
                    assert record("configuration")["private"]["network_safety"] == "insecure-disabled"
                    policy_deadline = time.monotonic() + 5
                    while request(port, "GET", "/api/control/v1/targets")[0] != 403:
                        assert time.monotonic() < policy_deadline, "Saved network safety Off did not resume after native readiness"
                        time.sleep(0.03)
                    status, readiness = request(port, "GET", "/api/control/v1/host/readiness")
                    assert status == 200 and json.loads(readiness)["state"] == "ready"
                    before = records()
                    for path in ("/api/control/v1/host/readiness", "/api/control/v1/host/configuration-recovery"):
                        assert request(port, "GET", path, headers={"Origin": "http://outside.invalid"})[0] == 403
                        assert request(port, "GET", path, headers={"X-WsprryPi-Client-Address": "203.0.113.42"})[0] == 403
                    session_body = json.dumps({"contract": "Wsprry-Control/1", "schema": "controller-browser-session"})
                    for rejected in ({"Origin": "http://outside.invalid"}, {"X-WsprryPi-Client-Address": "203.0.113.42"}):
                        assert request(port, "POST", "/api/control/v1/host/management-session", session_body,
                            {**context, **rejected})[0] == 403
                    unprotected = {key: value for key, value in context.items() if key not in ("Cookie", "X-WsprryPi-CSRF")}
                    assert request(port, "PUT", "/api/control/v1/host/configuration-recovery", mutation, unprotected)[0] == 403
                    # A fresh browser can establish a session under Off, then
                    # reconcile the exact accepted request without another save.
                    status, _, new_session = request(port, "POST", "/api/control/v1/host/management-session",
                        session_body, unprotected, with_headers=True)
                    assert status == 200
                    renewed = {**unprotected, "Cookie": new_session["Set-Cookie"].split(";")[0],
                        "X-WsprryPi-CSRF": new_session["X-WsprryPi-CSRF"]}
                    status, replay = request(port, "PUT", "/api/control/v1/host/configuration-recovery", mutation, renewed)
                    assert status == 200 and replay == reply, (status, replay, reply)
                    new_operation = json.loads(mutation);new_operation["operation_id"] = "f" * 32
                    assert request(port, "PUT", "/api/control/v1/host/configuration-recovery", json.dumps(new_operation), renewed)[0] == 503
                    assert request(port, "GET", "/api/control/v1/targets/" + doc["binding"]["device_id"] + "/settings")[0] == 403
                    assert records() == before, "Off-mode refusal/replay must not write saved history"
                else:
                    status, replay = request(port, "PUT", "/api/control/v1/host/configuration-recovery", mutation, context)
                    assert status == 200 and replay == reply, (status, replay, reply)
                    status, body = request(port, "GET", "/api/control/v1/targets")
                    assert status == 200
                    targets = json.loads(body)["targets"]
                    assert len(targets) == 1 and targets[0]["product"] == "WsprryPi"
                    self_id = targets[0]["device_id"]
                    wait_for_pairing_transport(request, port, self_id, context)
                    stop_context = read_target_snapshot(port, self_id, "context")
                    stop_settings = read_target_snapshot(port, self_id, "settings")
                    read_target_snapshot(port, self_id, "status")
                    assert any(cap["resource"] == "stop" and cap["write"] for cap in stop_context["capabilities"])
                    # Deferred cross-target Pi management must not route to
                    # this host, even with a valid local browser session and
                    # an otherwise complete candidate/revision.
                    remote_id = "a" * 32 if self_id != "a" * 32 else "b" * 32
                    def protected_files():
                        result={"record/"+kind:value for kind,value in records().items()}
                        result.update({"file/"+str(path.relative_to(root)):path.read_bytes()
                            for path in root.rglob("*") if path.is_file() and
                            (path.relative_to(root).parts[0].startswith("native.ini") or
                             (path.is_relative_to(state) and not path.name.startswith("state.sqlite3")))})
                        return result
                    before_remote = protected_files()
                    remote_base = f"/api/control/v1/targets/{remote_id}/"
                    remote_binding = {**stop_settings["binding"], "device_id": remote_id}
                    remote_save = json.dumps({"contract": "Wsprry-Control/1", "schema": "target-save",
                        "binding": remote_binding, "capability_revision": stop_settings["capability_revision"],
                        "operation_id": "7" * 32, "expected_revision": stop_settings["revision"],
                        "candidate": stop_settings["saved"]})
                    remote_headers = {**context, "If-Match": '"' + stop_settings["revision"] + '"'}
                    for resource in ("context", "settings", "status", "operations/" + "7" * 32):
                        status, body = request(port, "GET", remote_base + resource)
                        assert status in (404, 409) and json.loads(body)["schema"] == "target-error", body
                    status, body = request(port, "PUT", remote_base + "settings", remote_save, remote_headers)
                    assert status == 404 and json.loads(body)["schema"] == "target-error", body
                    remote_stop = json.dumps({"contract": "Wsprry-Control/1", "schema": "target-stop",
                        "binding": remote_binding, "capability_revision": stop_settings["capability_revision"],
                        "operation_id": "8" * 32, "expected_revision": stop_settings["revision"],
                        "observed_output": stop_settings["observed_output"]})
                    status, body = request(port, "POST", remote_base + "stop", remote_stop, remote_headers)
                    assert status == 404 and json.loads(body)["schema"] == "target-error", body
                    for action in ("offer", "pair", "replace", "remove", "rotate/prepare"):
                        assert request(port, "POST", "/api/pair/v1/" + action, "{}", remote_headers)[0] == 404
                    assert protected_files() == before_remote, "Deferred remote Pi requests must not mutate host configuration/history"
                    stop_command = json.dumps({"contract": "Wsprry-Control/1", "schema": "target-stop",
                        "binding": stop_settings["binding"], "capability_revision": stop_settings["capability_revision"],
                        "operation_id": "9" * 32, "expected_revision": stop_settings["revision"],
                        "observed_output": stop_settings["observed_output"]})
                    stop_headers = {**context, "If-Match": '"' + stop_settings["revision"] + '"'}
                    stop_path = f"/api/control/v1/targets/{self_id}/stop"
                    status, stop_receipt = request(port, "POST", stop_path, stop_command, stop_headers)
                    assert status == 200 and json.loads(stop_receipt)["state"] == "committed", stop_receipt
                    stop_bytes = records()
                    status, retry_stop = request(port, "POST", stop_path, stop_command, stop_headers)
                    assert status == 200, (status, retry_stop)
                    assert retry_stop == stop_receipt and records() == stop_bytes, (status, retry_stop, stop_receipt, records() == stop_bytes)
                before_intent = scheduling_intent(executable, ledger)
                before_stop = record("managed-settings")
                status, stopped = request(port, "POST", "/control/stop", json.dumps({"command": "stop"}), context)
                assert status == 200 and json.loads(stopped)["persisted"] is True, stopped
                after_stop = record("managed-settings")
                after_intent = scheduling_intent(executable, ledger)
                assert after_intent["generation"] != before_intent["generation"]
                assert after_intent["effective"] is False
                assert after_stop["configuration_generation"] != before_stop["configuration_generation"]
                assert after_stop["configuration"]["Operation"]["Transmit"] is False
                assert after_stop["scheduling"] == before_stop["scheduling"]
                status, readiness = request(port, "GET", "/api/control/v1/host/readiness")
                assert status == 200 and json.loads(readiness)["state"] == "ready", readiness
                status, replay = request(port, "PUT", "/api/control/v1/host/configuration-recovery", mutation, context)
                assert status == 200 and replay == reply, ("Existing Stop must preserve the accepted recovery receipt", status, replay, reply)
                trace_document = json.loads(trace.read_bytes())
                assert all(not event["rf_on"] for event in trace_document["events"])
                if args.initialization:
                    check_driver_display(port, readiness)
                if not (args.initialization or args.network_safety_off):
                    check_interactive_enable(executable, ledger, port, record, context)
                    enabled = scheduling_intent(executable, ledger)
                    saved = record("managed-settings")
                    for attempt in range(2):
                        process.terminate()
                        assert process.wait(timeout=10) == 0
                        process = subprocess.Popen(command, stdin=child_socket, stdout=log, stderr=subprocess.STDOUT,
                                                   env=dict(env, WSPRRYPI_UPGRADE_IDLE="1"))
                        deadline = time.monotonic() + 15
                        while True:
                            assert process.poll() is None, (root / "service.log").read_text()
                            try:
                                idle = scheduling_intent(executable, ledger)
                                break
                            except subprocess.CalledProcessError:
                                assert time.monotonic() < deadline, (root / "service.log").read_text()
                                time.sleep(.1)
                        assert idle["effective"] is False and idle["transmit"] is False, idle
                        assert idle["station"] == enabled["station"] and idle["process"] != enabled["process"]
                        assert record("managed-settings")["scheduling"] == saved["scheduling"]
                        assert record("managed-settings")["configuration"]["Operation"]["Enable on Boot"] == saved["configuration"]["Operation"]["Enable on Boot"]
                        refused = subprocess.run([executable, str(ledger), "--resume-scheduling", "0"*64],
                                                 capture_output=True, timeout=5)
                        assert refused.returncode != 0 and scheduling_intent(executable, ledger) == idle
                        assert idle["suppressedFrom"] == (None if attempt else enabled["generation"]), (enabled, idle)
                        assert int(idle["generation"]) == int(enabled["generation"]) + 1, (enabled, idle)
                        if not attempt:
                            if args.firmware_resume:
                                check_firmware_resume(executable, ledger, process.pid, enabled, idle, records, trace, barrier)
                                break
                            witness = idle
                        else:
                            assert all(idle[key] == witness[key] for key in ("configuration", "settings", "recurrence")), (witness, idle)
                process.terminate()
                assert process.wait(timeout=10) == 0, (root / "service.log").read_text()
            finally:
                stop_software_web_service(web)
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
    print("PASS: saved network-safety Off preserved; independently protected recovery/readiness/fresh session/exact replay; foreign Origin/proxy and missing CSRF refused; new recovery writes and other management blocked" if args.network_safety_off else
        "PASS: production main, pre-parse owner, saved recovery ports, no backend from defaults, protected save/replay, automatic native readiness, no RF, and clean process shutdown")


if __name__ == "__main__":
    main()
