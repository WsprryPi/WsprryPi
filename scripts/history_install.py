"""Manage WsprryPi's optional backend activation for a pinned Insights station artifact."""

import argparse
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

SERVICE = "wsprrypi.service"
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
    if not argv or argv[0] != "/usr/local/bin/wsprrypi" or "-J" not in argv:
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


def check_active(argv, running):
    obj = json.loads(output("busctl", "--json=short", "call", "org.freedesktop.systemd1",
                            "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager", "LoadUnit",
                            "s", SERVICE))["data"][0]
    data = json.loads(output("busctl", "--json=short", "get-property", "org.freedesktop.systemd1", obj,
                             "org.freedesktop.systemd1.Service", "ExecStart"))["data"]
    if len(data) != 1 or data[0][1] != argv:
        raise ValueError("effective backend arguments differ from selected command")
    if running:
        pid = int(output("systemctl", "show", "--value", "-p", "MainPID", SERVICE))
        actual = Path(f"/proc/{pid}/cmdline").read_bytes().rstrip(b"\0").split(b"\0")
        if actual != list(map(os.fsencode, argv)):
            raise ValueError("running backend arguments differ from selected command")


def install(choice, base):
    policy = json.loads(POLICY.read_text())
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
    fragment = Path("/etc/systemd/system") / SERVICE
    if os.path.lexists(fragment):
        safe(fragment)
        text = fragment.read_text()
        starts = re.findall(r"(?m)^ExecStart=(.+)$", text)
        if len(starts) != 1:
            raise ValueError("review the existing backend unit before changing forwarding")
        old = starts[0]
        old_args = arguments(old)
        template = (POLICY.parents[1] / "systemd/generic.service").read_text()
        rendered = template.replace("%DAEMON_NAME%", "wsprrypi").replace("%SYSLOG_IDENTIFIER%", "wsprrypi").replace("%EXEC_START%", old)
        standard = re.sub(r"(?m)^# Created for WsprryPi version .*", "", rendered) == re.sub(
            r"(?m)^# Created for WsprryPi version .*", "", text)
        stock = ["/usr/local/bin/wsprrypi", "-J", "--state-directory", "/var/lib/wsprrypi/application-state"]
        preserve_base = not standard or old_args not in (stock, stock + ["--no-web"]) or (
            "--no-web" in old_args and "--no-web" not in arguments(base))
        if preserve_base:
            base = old
    paths = [Path(p) for p in output("systemctl", "show", "--value", "-p", "DropInPaths", SERVICE).split()]
    if DROP.exists():
        paths.append(DROP)
    command, argv = select_command(base, paths, managed, enabling=choice == "on")
    if choice == "on":
        if output("dpkg", "--print-architecture") != "arm64" or 'VERSION_CODENAME=bookworm' not in Path("/etc/os-release").read_text().splitlines():
            raise ValueError("station candidate requires 64-bit Bookworm")
        help_text = subprocess.run([argv[0], "--help"], capture_output=True, text=True, check=True)
        if not re.search(r"(?m)^\s*--history-observation\s", help_text.stdout + help_text.stderr):
            raise ValueError("installed backend lacks the required observation capability")
    # An explicit opt-out stops forwarding even when an administrator retains the producer switch.
    desired = None
    if choice == "on" and FLAG not in argv:
        if DROP.exists() and not managed:
            raise ValueError(f"preserving administrator-owned {DROP}")
        desired = "[Service]\nExecStart=\nExecStart=" + command + " " + FLAG + "\n"
        argv.append(FLAG)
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
            if hashlib.sha256(stage.read_bytes()).hexdigest() != policy["sha256"]:
                raise ValueError("station artifact digest differs from the pinned candidate")
            if output(sys.executable, "-I", stage, "--version").split() != ["station", policy["version"], policy["insights_revision"]]:
                raise ValueError("incompatible station artifact")
            os.replace(stage, cached)
        finally:
            stage.unlink(missing_ok=True)
    subprocess.run([sys.executable, "-I", cached, "--forwarding", choice], check=True)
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


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("operation", choices=("on", "off", "loaded", "running", "base-policy"))
    cli.add_argument("command", nargs="?")
    args = cli.parse_args()
    try:
        if args.operation == "base-policy":
            print("preserve" if json.loads(RECORD.read_text())["preserve_base"] else "render")
        elif args.operation in ("loaded", "running"):
            check_active(json.loads(RECORD.read_text())["argv"], args.operation == "running")
        else:
            install(args.operation, args.command)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"Forward station history: {exc}")
