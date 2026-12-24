#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Stage only explicitly selected package payloads in the build root."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path("scripts").resolve()))
import rp1_qualification
import pico_usb_deploy
import recovery_runtime_install
from copy_ui import load_manifest_module

CORE = Path("debian/wsprrypi-core")
WEB = Path("debian/wsprrypi-web")
LIB = CORE / "usr/lib/wsprrypi"
UNITS = Path("usr/lib/systemd/system")
BIN = Path("src/build/bin")


# Keep the original Host for the station's same-origin checks. Do not change
# forwarding behavior for other sites sharing this Apache installation.
APACHE_CONFIG = """<LocationMatch "^/wsprrypi/(?:config(?:/|$)|version$|api(?:/|$)|socket(?:/|$))">
    ProxyPreserveHost On
    ProxyAddHeaders Off
</LocationMatch>
Include /etc/wsprrypi/apache-proxy.conf
"""


def put(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())
    path.chmod(mode)


def rendered(source, changes):
    text = Path(source).read_text()
    for before, after in changes.items():
        if before not in text:
            raise ValueError(f"missing template input {before} in {source}")
        text = text.replace(before, after)
    return text


def unit(root, template, name, args, version):
    text = rendered("systemd/" + template + ".service", {
        "%SEMANTIC_VERSION%": version, "%SYSLOG_IDENTIFIER%": name,
        "%EXEC_START%": "/usr/bin/wsprrypi " + args}).replace("%DAEMON_NAME%", name)
    if re.search(r"%[A-Z_]+%", text):
        raise ValueError("unresolved unit template")
    put(root / UNITS / (name + ".service"), text)


def stage_ui(commit, version):
    module = load_manifest_module(Path.cwd())
    source = Path("WsprryPi-UI/data")
    target = WEB / "usr/share/wsprrypi/web"
    for item in module.collect_file_records(source):
        path = item["path"]
        data = (source / path).read_bytes()
        if path == "ui_version.php":
            data = rendered(source / path, {"/usr/local/bin/wsprrypi": "/usr/bin/wsprrypi"})
        put(target / path, data)
    manifest = module.build_manifest(target, commit, version)
    put(target / module.MANIFEST_FILENAME, module.serialize_manifest(manifest))


def stage_helpers():
    private = {"/usr/local/lib/wsprrypi": "/usr/lib/wsprrypi"}
    for name in ("rp1_gpclk_dkms_install.py", "application_state_install.py", "precompiled_binary.py",
                 "picotool_install.py", "route_application.py", "rp1_qualification.py",
                 "runtime_reconcile.py", "collect-support-bundle.sh", "support_upload.py", "history_install.py",
                 "udp_log_control.py"):
        changes = {}
        if name in ("rp1_qualification.py", "runtime_reconcile.py", "collect-support-bundle.sh",
                    "udp_log_control.py"):
            changes.update(private)
        if name in ("collect-support-bundle.sh", "udp_log_control.py"):
            changes["/usr/local/bin/wsprrypi"] = "/usr/bin/wsprrypi"
        if name == "collect-support-bundle.sh":
            changes["/etc/systemd/system/wsprrypi.service"] = "/usr/lib/systemd/system/wsprrypi.service"
        if name == "history_install.py":
            changes["PACKAGED = False"] = "PACKAGED = True"
        mode = 0o644 if name == "support_upload.py" else 0o755
        put(LIB / name, rendered("scripts/" + name, changes), mode)
    lock = rp1_qualification.lock_path().read_bytes()
    evidence = rp1_qualification.evidence_assets(rp1_qualification.bundle_path(), rp1_qualification.strict_json(lock))
    put(LIB / "rp1-qualification-lock.json", lock)
    for name, data in evidence.items():
        put(LIB / "rp1-qualification" / name, data)
    for name in ("history-station.json", "rp1-provider-requirements.json"):
        put(LIB / name, Path("config", name).read_bytes())
    for name, dest in (("92-rp1-reconcile.conf", "wsprrypi.service.d/92-rp1-reconcile.conf"),
                       ("wsprrypi-rp1-reconcile.service", "wsprrypi-rp1-reconcile.service")):
        put(CORE / UNITS / dest, rendered("systemd/" + name, private))
    usb = LIB / "pico-usb"
    usb_paths = {**private, "PICOTOOL = None": "PICOTOOL = '/usr/bin/picotool'"}
    files = {"entry.py": rendered("scripts/pico_usb_entry.py", usb_paths).encode(),
             "bundle.py": Path("scripts/pico_usb_bundle.py").read_bytes(),
             "policy.json": Path("config/pico-usb-installer.json").read_bytes()}
    for name, data in files.items():
        put(usb / name, data)
    put(usb / "deployment.json", json.dumps({"schema": "wsprrypi-pico-usb-deployment/2",
        "adapter_files": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}, sort_keys=True))
    for name in ("udev/rules.d/70-wsprrypico-usb.rules", "tmpfiles.d/wsprrypico-usb.conf"):
        put(CORE / "usr/lib" / name, pico_usb_deploy.owned_text(name))


def hardware_unit(arch):
    # The armhf package also runs on single-core ARMv6 with SD-backed swap.
    budget = "TimeoutStartSec=300\n" if arch == "armhf" else ""
    return ("[Service]\n" + budget +
            "ExecStartPre=/usr/bin/python3 -EsB /usr/lib/wsprrypi/provision.py boot\n")


def stage(profile):
    version = subprocess.check_output(["dpkg-parsechangelog", "-SVersion"], text=True).strip()
    metadata = Path("src/build/generated/build_metadata.hpp").read_text()
    commit, = re.findall(r'^#define MAKE_COMMIT "([a-f0-9]{40})"$', metadata, re.M)
    binary = (BIN / ("wsprrypi_debug" if profile == "debug" else "wsprrypi")).absolute()
    for root in (CORE, WEB, Path("debian/wsprrypi")):
        put(root / "usr/share/doc" / root.name / "LICENSE.md", Path("LICENSE.md").read_bytes())
    for name in ("BOTAN-LICENSE.txt", "PAIRING-PROVIDER.json"):
        put(CORE / "usr/share/doc/wsprrypi-core" / name, (BIN / name).read_bytes())
    executable = CORE / "usr/bin/wsprrypi"
    if profile == "debug":
        # Keep full debugging information without exceeding the companion's
        # bounded read of the installed executable.
        symbols = CORE / "usr/lib/debug/usr/bin/wsprrypi.debug"
        symbols.parent.mkdir(parents=True, exist_ok=True)
        executable.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["objcopy", "--only-keep-debug", binary, symbols], check=True)
        symbols.chmod(0o644)
        subprocess.run(["objcopy", "--strip-unneeded", "--add-gnu-debuglink=" + str(symbols),
                        binary, executable], check=True)
        executable.chmod(0o755)
    else:
        put(executable, binary.read_bytes(), 0o755)
    if executable.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("application exceeds the companion verification limit")
    put(CORE / "usr/bin/wsprrypi-log", subprocess.check_output(
        [binary, "--export-udp-logging-worker"], timeout=30), 0o755)
    recovery_runtime_install.install(binary, Path("src/application_recovery").absolute(), LIB.absolute())
    stage_helpers()
    unit(CORE, "generic", "wsprrypi", "-J --state-directory /var/lib/wsprrypi/application-state --no-web", version)
    unit(CORE, "maintenance", "wsprrypi-maintenance", "--maintenance-worker --role pi", version)
    unit(WEB, "browser", "wsprrypi-web", "--web-service", version)
    put(WEB / UNITS / "wsprrypi.service.d/50-web.conf",
        "[Service]\nExecStart=\nExecStart=/usr/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state\n")
    import runpy
    policy = runpy.run_path("scripts/render-apache-privileged-network-policy.py")
    put(WEB / "etc/wsprrypi/apache-network-policy.conf", policy["render"]("enforced"))
    put(WEB / "etc/apache2/conf-available/wsprrypi.conf", APACHE_CONFIG)
    stage_ui(commit, version)
    put(CORE / UNITS / "wsprrypi.service.d/40-hardware.conf",
        hardware_unit(subprocess.check_output(["dpkg-architecture", "-qDEB_HOST_ARCH"], text=True).strip()))
    put(LIB / "provision.py", Path("debian/provision.py").read_bytes(), 0o755)
    put(CORE / UNITS / "wsprrypi-log.service", Path("debian/log.service").read_bytes())


if __name__ == "__main__":
    stage(sys.argv[1])
