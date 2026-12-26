"""Manage WsprryPi's optional backend activation for a pinned Insights station artifact."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
import ipaddress

SERVICE = "wsprrypi.service"
PACKAGED = False  # Selected at build time, never from host file presence.
EXECUTABLE = "/usr/bin/wsprrypi" if PACKAGED else "/usr/local/bin/wsprrypi"
FRAGMENT = Path("/usr/lib/systemd/system" if PACKAGED else "/etc/systemd/system") / SERVICE
DROP = Path("/etc/systemd/system/wsprrypi.service.d/60-history-observation.conf")
STATE = Path("/etc/wsprry-history")
RECORD = STATE / "backend-activation.json"
CACHE = Path("/var/cache/wsprry-history")
FLAG = "--history-observation"
POLICY = Path(__file__).resolve().parents[1] / "config/history-station.json"


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def safe(path, directory=False):
    s = path.lstat()
    if s.st_uid or s.st_mode & 0o022 or not (stat.S_ISDIR if directory else stat.S_ISREG)(s.st_mode):
        raise ValueError(f"unsafe root-owned path {path}")


def write(path, data):
    if os.path.lexists(path):
        safe(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            os.chmod(temp, 0o644)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def arguments(command):
    if re.search(r"[\\$%\n\r\x00]", command):
        raise ValueError("review backend ExecStart expansion before enabling observation")
    argv = shlex.split(command)
    if not argv or argv[0] != EXECUTABLE or "-J" not in argv:
        raise ValueError("expected the installed transmitter backend command")
    if any(v.startswith(FLAG) and v != FLAG for v in argv) or argv.count(FLAG) > 1:
        raise ValueError("invalid observation argument in backend command")
    return argv


def select_command(base, paths, managed, enabling=True):
    command = base
    manual = False
    for path in sorted(set(paths), key=lambda p: p.name):
        # PID 1 can still list our removed drop-in if opt-out was interrupted
        # between unlink and daemon-reload. The next reload uses the disk state.
        if path == DROP and (managed or not os.path.lexists(path)):
            continue
        safe(path)
        section = ""
        for line in path.read_text().splitlines():
            line = line.strip()
            if line.startswith("["):
                section = line
            if section == "[Service]" and re.match(r"ExecStart\s*=", line):
                command = line.split("=", 1)[1].strip()
                manual = path.name >= DROP.name
    argv = arguments(command)
    if enabling and manual and FLAG not in argv:
        raise ValueError("administrator ExecStart conflicts with observation drop-in")
    return command, argv


def loaded_arguments():
    obj = json.loads(output("busctl", "--json=short", "call", "org.freedesktop.systemd1",
                            "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager", "LoadUnit",
                            "s", SERVICE))["data"][0]
    data = json.loads(output("busctl", "--json=short", "get-property", "org.freedesktop.systemd1", obj,
                             "org.freedesktop.systemd1.Service", "ExecStart"))["data"]
    if len(data) != 1 or not isinstance(data[0][1], list):
        raise ValueError("unexpected backend command")
    return data[0][1]


def loaded_observation():
    argv = loaded_arguments()
    return FLAG in argv if argv and argv[0] == EXECUTABLE else None


def check_active(argv, running):
    if loaded_arguments() != argv:
        raise ValueError("effective backend arguments differ from selected command")
    if running:
        pid = int(output("systemctl", "show", "--value", "-p", "MainPID", SERVICE))
        actual = Path(f"/proc/{pid}/cmdline").read_bytes().rstrip(b"\0").split(b"\0")
        if actual != list(map(os.fsencode, argv)):
            raise ValueError("running backend arguments differ from selected command")


def install_archive(choice, installed):
    policy = json.loads(POLICY.read_text())
    CACHE.mkdir(mode=0o755, exist_ok=True)
    safe(CACHE, directory=True)
    cached = CACHE / policy["filename"]
    source = Path(os.environ.get("HISTORY_STATION_ARTIFACT") or cached)
    with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as handle:
        stage = Path(handle.name)
        try:
            with os.fdopen(os.open(source, os.O_RDONLY | os.O_NONBLOCK), "rb") as inp:
                if not stat.S_ISREG(os.fstat(inp.fileno()).st_mode):
                    raise ValueError("expected a regular station artifact")
                shutil.copyfileobj(inp, handle)
            handle.flush()
            digest = hashlib.sha256(stage.read_bytes()).hexdigest()
            # An older cached installer remains usable for an explicit opt-out.
            if not os.environ.get("HISTORY_STATION_ARTIFACT") and installed and choice == "off" and digest == policy["previous_station"]["sha256"]:
                policy = policy["previous_station"]
            if digest != policy["sha256"]:
                raise ValueError("station artifact digest differs from the pinned candidate")
            if output(sys.executable, "-I", stage, "--version").split() != ["station", policy["version"], policy["insights_revision"]]:
                raise ValueError("incompatible station artifact")
            os.replace(stage, cached)
        finally:
            stage.unlink(missing_ok=True)
    options = [] if choice == "preserve" else ["--forwarding", choice]
    subprocess.run([sys.executable, "-I", cached, *options], check=True)


# setup-enable runs from the standalone installed helper, outside the source checkout.
OBSERVATION_SCHEMA_SHA256 = "12fa60ba38005754e075808448c0a019357f0e09d00959a2b01a33779b9063d8"


def check_station_contract():
    actual = output(str(STATION_PYTHON), "-I", "-c",
                    "from importlib.resources import files; import hashlib; "
                    "print(hashlib.sha256(files('wsprry_history').joinpath("
                    "'contract-1.schema.json').read_bytes()).hexdigest())")
    if actual != OBSERVATION_SCHEMA_SHA256:
        raise ValueError("drain the previous station queue and install the pinned station artifact before enabling forwarding")


def check_producer_support(executable):
    supported = {"VERSION_CODENAME=bookworm", "VERSION_CODENAME=trixie"}
    if output("dpkg", "--print-architecture") != "arm64" or supported.isdisjoint(Path("/etc/os-release").read_text().splitlines()):
        raise ValueError("station candidate requires arm64 Bookworm or Trixie")
    help_text = subprocess.run([executable, "--help"], capture_output=True, text=True, check=True)
    if not re.search(r"(?m)^\s*--history-observation\s", help_text.stdout + help_text.stderr):
        raise ValueError("installed backend lacks the required observation capability")


def check_packaged_observation(*, convert=False):
    """Refuse a foreign observation override before station control or replacement."""
    presence = package_presence()
    if presence == "unknown":
        raise ValueError("ambiguous Insights installation")
    override = Path("/etc/systemd/system") / SERVICE
    if os.path.lexists(override) and not (override.is_symlink() and os.readlink(override) == "/dev/null"):
        raise ValueError("administrator backend unit requires review")
    if os.path.lexists(DROP):
        if presence != "installed":
            raise ValueError("observation override without station receipt")
        safe(STATE, directory=True)
        safe(RECORD)
        safe(DROP.parent, directory=True)
        safe(DROP)
        record = json.loads(RECORD.read_text())
        if not isinstance(record, dict) or DROP.read_text() not in (record.get("drop"), record.get("prior_drop")):
            raise ValueError("unrecognized observation override")
        commands = re.findall(r"(?m)^ExecStart=(.+)$", DROP.read_text())
        if convert and len(commands) == 1 and commands[0].startswith("/usr/local/bin/wsprrypi "):
            if not record.get("drop"):
                raise ValueError("missing legacy observation owner")
            safe(FRAGMENT)
            base, = re.findall(r"(?m)^ExecStart=(.+)$", FRAGMENT.read_text())
            install("preserve", base, runtime=True)
            return
        if len(commands) != 1 or FLAG not in arguments(commands[0]):
            raise ValueError("unrecognized observation command")


def install(choice, base, *, runtime=False, check_only=False):
    if PACKAGED and not runtime:
        raise ValueError("Insights installation is independent of the station package")
    installed = os.path.lexists(STATE / "station-install.json")
    explicit = choice != "preserve"
    supplied = bool(os.environ.get("HISTORY_STATION_ARTIFACT"))
    if installed:
        safe(STATE, directory=True)
        safe(STATE / "station-install.json")
    # An ordinary WsprryPi upgrade need not reinstall an independent station package.
    requested = choice
    if not explicit:
        enabled = os.path.lexists(STATE / "forwarding.enabled")
        if enabled:
            safe(STATE / "forwarding.enabled")
        choice = "on" if enabled or (not installed and DROP.exists()) else "off"
    previous = {}
    if os.path.lexists(RECORD):
        safe(RECORD)
        previous = json.loads(RECORD.read_text())
    managed = previous.get("drop")
    if os.path.lexists(DROP):
        safe(DROP.parent, directory=True)
        safe(DROP)
        if managed and DROP.read_text() not in (managed, previous.get("prior_drop")):
            raise ValueError(f"administrator modified {DROP}")
    preserve_base = False
    fragment = FRAGMENT
    if os.path.lexists(fragment):
        safe(fragment)
        text = fragment.read_text()
        starts = re.findall(r"(?m)^ExecStart=(.+)$", text)
        if len(starts) != 1:
            raise ValueError("review the existing backend unit before changing forwarding")
        old = starts[0]
        old_args = arguments(old)
        template = None if runtime else (POLICY.parents[1] / "systemd/generic.service").read_text()
        rendered = "" if runtime else template.replace("%DAEMON_NAME%", "wsprrypi").replace("%SYSLOG_IDENTIFIER%", "wsprrypi").replace("%EXEC_START%", old)
        standard = re.sub(r"(?m)^# Created for WsprryPi version .*", "", rendered) == re.sub(
            r"(?m)^# Created for WsprryPi version .*", "", text)
        stock = [EXECUTABLE, "-J", "--state-directory", "/var/lib/wsprrypi/application-state"]
        preserve_base = not standard or old_args not in (stock, stock + ["--no-web"]) or (
            "--no-web" in old_args and "--no-web" not in arguments(base))
        if preserve_base or runtime:
            base = old
    paths = [Path(p) for p in output("systemctl", "show", "--value", "-p", "DropInPaths", SERVICE).split()]
    if DROP.exists():
        paths.append(DROP)
    command, argv = select_command(base, paths, managed, enabling=choice == "on")
    if choice == "on":
        check_producer_support(argv[0])
        if installed and (runtime or not supplied):
            check_station_contract()
    # An explicit opt-out stops forwarding even when an administrator retains the producer switch.
    desired = None
    if choice == "on" and FLAG not in argv:
        if DROP.exists() and not managed:
            raise ValueError(f"preserving administrator-owned {DROP}")
        desired = "[Service]\nExecStart=\nExecStart=" + command + " " + FLAG + "\n"
        argv.append(FLAG)
    if check_only:
        return
    if not runtime and (supplied or not installed):
        install_archive(requested, installed)
    elif not runtime and explicit:
        if not station_control_installed():
            # Phase 1 installations can still use the previously pinned offline installer.
            install_archive(requested, installed)
        else:
            station_command("enable" if choice == "on" else "disable")
    safe(STATE, directory=True)
    # Record ownership before replacement so retries can finish an interrupted first install.
    write(RECORD, json.dumps({"argv": argv, "drop": desired or managed, "prior_drop": managed}).encode())
    if desired:
        DROP.parent.mkdir(mode=0o755, exist_ok=True)
        safe(DROP.parent, directory=True)
        write(DROP, desired.encode())
    elif managed:
        DROP.unlink(missing_ok=True)
    write(RECORD, json.dumps({"argv": argv, "drop": desired, "preserve_base": preserve_base}).encode())


STATION_PYTHON = Path("/opt/wsprry-history/bin/python")
STATION_MODULE = "wsprry_history.station_control"
SETUP_LOCK = Path("/run/wsprrypi-history-install.lock")


def collector_address(address):
    if not isinstance(address, str) or len(address) > 320 or not re.fullmatch(r"https://[A-Za-z0-9.:\[\]/-]+", address):
        raise ValueError("invalid collector address")
    parts = urlsplit(address)
    if parts.path not in ("", "/", "/v1/batches") or not parts.hostname or parts.netloc.endswith(":") or "%" in address:
        raise ValueError("invalid collector address")
    host = parts.hostname
    if ":" in host:
        host = "[" + str(ipaddress.IPv6Address(host)) + "]"
    elif not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in host.split(".")):
        raise ValueError("invalid collector hostname")
    port = parts.port
    if port == 0:
        raise ValueError("invalid collector port")
    return "https://" + host + (f":{port}" if port not in (None,443) else "")


def station_control_installed():
    probe = subprocess.run([str(STATION_PYTHON), "-I", "-c",
                            "from importlib.util import find_spec; print(find_spec('wsprry_history.station_control') is not None)"],
                           check=True, capture_output=True, text=True, timeout=5)
    return probe.stdout.strip() == "True"


def station_document(action, *args, probe=False):
    proc = subprocess.run([str(STATION_PYTHON), "-I", "-m", STATION_MODULE, action, *args],
                          capture_output=True, timeout=20 if action in ("status","destination") else 60, check=False)
    if probe and proc.returncode == 2:  # Older argparse CLI has no destination subcommand.
        return None
    if proc.returncode or len(proc.stdout) > 4096:
        raise ValueError("station control unavailable")
    value = json.loads(proc.stdout)
    if not isinstance(value, dict) or type(value.get("version")) is not int or value["version"] != 1 or value.get("ok") is not True:
        raise ValueError("incompatible station control")
    return value


def station_command(action):
    value = station_document(action)
    expected = {"version", "ok", "forwarding", "enrollment", "missing", "invalid_input",
                "reader", "forwarder", "forwarder_boot", "producer", "last_acceptance_unix"}
    if set(value) != expected:
        raise ValueError("incompatible station control")
    if type(value["forwarding"]) is not bool or value["enrollment"] not in ("ready","pending","invalid") or value["producer"] != "unknown":
        raise ValueError("invalid station response")
    units = ("active","activating","inactive","deactivating","failed","reloading","maintenance","refreshing")
    inputs = ("reader.json","forwarder.json","credentials/token","collector-ca.pem","destination_credential")
    if (value["reader"] not in units or value["forwarder"] not in units or
            value["forwarder_boot"] not in ("enabled","disabled","masked","static","enabled-runtime") or
            type(value["missing"]) is not list or any(item not in inputs for item in value["missing"]) or
            value["invalid_input"] not in (None, *inputs) or (value["last_acceptance_unix"] is not None and
            (type(value["last_acceptance_unix"]) is not int or not 0 <= value["last_acceptance_unix"] <= 253402300799))):
        raise ValueError("invalid station response")
    return value


def route_status(value, device):
    keys = {"version", "ok", "pi", "active", "pending", "revision", "enrollment", "missing", "forwarding",
            "forwarder", "upload_permitted", "remote", "last_acceptance_unix", "last_acceptance_origin"}
    if set(value) != keys or value["pi"] not in (device, None):
        raise ValueError("unexpected station destination identity or fields")
    labels = ("reader.json", "forwarder.json", "credentials/token", "collector-ca.pem", "destination_credential")
    if (value["enrollment"] not in ("ready","pending","invalid") or not isinstance(value["missing"], list) or
            any(label not in labels for label in value["missing"]) or value["forwarder"] not in
            ("active","activating","inactive","deactivating","failed","reloading","maintenance","refreshing")):
        raise ValueError("invalid enrollment status")
    stamp = value["last_acceptance_unix"]
    if stamp is not None and (type(stamp) is not int or not 0 <= stamp <= 253402300799):
        raise ValueError("invalid acknowledgment")
    if not isinstance(value["revision"], str) or not re.fullmatch("[0-9a-f]{64}", value["revision"]):
        raise ValueError("invalid enrollment revision")
    if type(value["upload_permitted"]) is not bool or type(value["forwarding"]) is not bool:
        raise ValueError("invalid station preferences")
    if value["remote"] not in (None,"accepted","withheld") and not (
            isinstance(value["remote"], str) and re.fullmatch("[1-5][0-9]{2}",value["remote"])):
        raise ValueError("invalid remote result")
    for field in ("active", "pending", "last_acceptance_origin"):
        if value[field] is not None and collector_address(value[field]) != value[field]:
            raise ValueError("invalid station origin")
    if value["upload_permitted"] and (not value["forwarding"] or not value["active"] or
                                      value["pending"] or value["enrollment"] != "ready"):
        raise ValueError("inconsistent upload status")
    return dict(collector=value["active"], pending=value["pending"], revision=value["revision"],
                upload=value["upload_permitted"], remote=value["remote"], ack=stamp,
                ack_origin=value["last_acceptance_origin"], reassignment=value["pi"] == device)


def unavailable(kind):
    return dict(package=kind, enrollment=None, requested=None, workers=None, producer=None,
                startup=None, collector=None, pending=None, revision=None, upload=None, remote=None,
                ack=None, ack_origin=None, reassignment=False)


def station_snapshot(device, destination=None):
    if not os.path.lexists(STATE / "station-install.json"):
        return unavailable("missing")
    if destination is None:
        destination = station_document("destination", probe=True)
    if destination is None:
        # The previous station release cannot verify an origin or scope an acknowledgment.
        public = station_command("status")
        reader = public["reader"]
        route = dict(collector=None, pending=None, revision=None, upload=None, remote=None,
                     ack=public["last_acceptance_unix"], ack_origin=None, reassignment=False)
    else:
        public = destination
        route = route_status(public, device)
        reader = output("systemctl", "show", "--value", "-p", "ActiveState", "wsprry-history-reader.service")
    workers = (reader, public["forwarder"])
    active, startup = producer_state()
    return dict(package="installed", enrollment=public["enrollment"], requested=public["forwarding"],
                workers="running" if workers == ("active","active") else "stopped" if workers == ("inactive","inactive") else "partial",
                producer=active, startup=startup, **route)


def producer_state():
    pid = int(output("systemctl", "show", "--value", "-p", "MainPID", SERVICE))
    active = None
    if pid:
        args = Path(f"/proc/{pid}/cmdline").read_bytes().rstrip(b"\0").split(b"\0")
        if args and args[0] == os.fsencode(EXECUTABLE):
            active = os.fsencode(FLAG) in args
    return active, loaded_observation()


def package_presence(lock_path=Path("/run/wsprry-history-install.lock"), live=Path("/opt/wsprry-history"),
                     releases=Path("/opt/wsprry-history-releases")):
    """Inspect the installer's records without probing workers or enrollment."""
    def inspect():
        try:
            safe(STATE, directory=True)
        except FileNotFoundError:
            return "missing"
        for name in ("station-pending.json", "station-pending.hold"):
            try:
                (STATE / name).lstat()
                return "unknown"
            except FileNotFoundError:
                pass
        record = STATE / "station-install.json"
        try:
            safe(record)
        except FileNotFoundError:
            return "missing"
        if record.stat().st_size > 65536:
            return "unknown"
        meta = json.loads(record.read_bytes())
        if not isinstance(meta, dict) or meta.get("role") != "station" or not isinstance(meta.get("units"), dict):
            return "unknown"
        revision = meta.get("commit")
        if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision):
            return "unknown"
        expected = releases / ("station-" + revision)
        return "installed" if live.resolve(strict=True) == expected and (expected / ".complete").read_text() == revision else "unknown"

    try:
        # The installer holds this lock across publication and rollback.
        try:
            lock = lock_path.open("rb")
        except FileNotFoundError:
            result = inspect()
            return result if not lock_path.exists() else "unknown"
        with lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return inspect()
    except (OSError, ValueError, RuntimeError):
        return "unknown"


def setup(action, device, collector=None, revision=None, ticket=None):
    if not re.fullmatch("[0-9a-f]{32}", device):
        raise ValueError("invalid station identity")
    if action == "presence":
        return {"device_id": device, "package": package_presence()}
    if action == "status":
        try:
            return station_snapshot(device)
        except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError):
            return unavailable("unavailable")
    with SETUP_LOCK.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if action == "restart":
                return {"restart": "deferred"}
            raise
        if action == "restart":
            if collector not in ("on", "off"):
                raise ValueError("missing reviewed startup choice")
            try:
                active, startup = producer_state()
            except (ValueError, OSError, subprocess.SubprocessError):
                return {"restart": "deferred"}
            if active is None or startup is None:
                return {"restart": "deferred"}
            if startup != (collector == "on") or active == startup:
                return {"restart": "current"}
            subprocess.run(["/usr/bin/systemctl", "--no-block", "restart", SERVICE], check=True, timeout=3)
            return {"restart": "queued"}
        if not os.path.lexists(STATE / "station-install.json"):
            raise ValueError("station control unavailable")
        if action in ("enable", "reassign"):
            if (not isinstance(revision,str) or not re.fullmatch("[0-9a-f]{64}",revision) or
                    not isinstance(ticket,str) or not re.fullmatch("[0-9a-f]{32}",ticket) or collector_address(collector) != collector):
                raise ValueError("station destination preview changed")
            if action == "reassign":
                result = station_document("request-destination", device, revision, collector, ticket)
                return station_snapshot(device, result)
        elif action != "disable":
            raise ValueError("unsupported action")
        result = None
        if action == "disable":
            # An administrator-owned producer option cannot prevent the station from stopping delivery.
            if PACKAGED and package_presence() != "installed":
                raise ValueError("unable to verify Insights station")
            station_command("disable")
        if PACKAGED:
            check_packaged_observation()
        safe(FRAGMENT)
        command, = re.findall(r"(?m)^ExecStart=(.+)$", FRAGMENT.read_text())
        if action == "enable":
            # Validate the startup change before asking Insights to activate the reviewed destination.
            install("on", command, runtime=True, check_only=True)
            result = station_document("enable-destination", device, revision, collector)
            route_status(result, device)
        install("on" if action == "enable" else "off", command, runtime=True)
        subprocess.run(["/usr/bin/systemctl", "daemon-reload"], check=True, timeout=5)
        return station_snapshot(device, result)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=("on", "off", "preserve", "loaded", "running", "base-policy", "setup-presence", "setup-status", "setup-enable", "setup-disable", "setup-reassign", "setup-restart"))
    cli.add_argument("command", nargs="?")
    cli.add_argument("collector", nargs="?")
    cli.add_argument("revision", nargs="?")
    cli.add_argument("ticket", nargs="?")
    args = cli.parse_args()
    try:
        if args.operation.startswith("setup-"):
            print(json.dumps(setup(args.operation[6:], args.command, args.collector, args.revision, args.ticket)))
        elif args.operation == "base-policy":
            print("preserve" if json.loads(RECORD.read_text())["preserve_base"] else "render")
        elif args.operation in ("loaded", "running"):
            check_active(json.loads(RECORD.read_text())["argv"], args.operation == "running")
        else:
            install(args.operation, args.command)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"Forward station history: {exc}")
