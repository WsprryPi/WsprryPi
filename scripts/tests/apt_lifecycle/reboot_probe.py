"""Phase 1 QEMU guest probe. Real Pi reconciler, synthetic provider and service."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0, "/src/scripts/tests")
from runtime_reconcile_test import System, digest, recovery

DISK = Path("/dev/fixture-record")
BOOT = Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def read_record():
    with DISK.open("rb") as stream:
        data = stream.read(65536).split(b"\0", 1)[0]
    return json.loads(data) if data else {}


def write_record(record):
    data = json.dumps(record).encode()
    assert len(data) < 65536
    with DISK.open("r+b", buffering=0) as stream:
        stream.write(data.ljust(65536, b"\0"))
        os.fsync(stream.fileno())


def model(route, previous_boot, history):
    recovery.HOLD = Path('/var/lib/dpkg') / ('hold-' + route)
    recovery.HANDED_BACK = Path('/var/lib/dpkg') / ('done-' + route)
    system = System(route, history=history)
    system.verify_takeover_installation = lambda: None  # guest has no installed station unit
    system.current_boot = BOOT
    system.plan["bootId"] = BOOT
    system.plan_hash = digest(system.plan)
    system.journal["plan"]["bootId"] = previous_boot
    return system


def observation(label, system):
    calls = [name for name, _ in system.calls]
    print(label, system.config["route"], "active=", system.active,
          "transmit=", system.config["transmit"], "calls=", calls, flush=True)
    assert not system.config["transmit"]
    return calls


def switch_authority():
    argv = sys.argv
    try:
        sys.argv = [argv[0], "switch-authority"]
        with contextlib.redirect_stdout(io.StringIO()) as output:
            recovery.main()
        return json.loads(output.getvalue())
    finally:
        sys.argv = argv


def check_package_hold(before_reboot):
    directory = Path('/var/lib/dpkg/station-package-probe')
    directory.mkdir(mode=0o700, exist_ok=True)
    system = model('gpio4', BOOT, True)
    system.state = 'neutral_ready'
    with patch.multiple(recovery, HOLD=directory/'hold', HANDED_BACK=directory/'handback',
                        PACKAGE_INTENT=directory/'intent'):
        if before_reboot:
            recovery.installer.atomic_json(directory/'client.json', {'skip': False, 'planSha256': 'a'*64})
            def interrupt(verb, state, digest):
                if verb == 'apt-check':
                    return {'planSha256': digest, 'handoffContract': 'rp1-native-apt-v1'}
                assert verb == 'apt-release' and recovery.takeover_phase() == 'package'
                raise InterruptedError('before native package transition')
            try:
                recovery.takeover_package(system, directory, interrupt, None)
            except InterruptedError:
                pass
            else:
                raise AssertionError('expected package interruption')
        assert recovery.takeover_phase() == 'package'
        recovery.package_idle(system, 'a'*64)
        recovery.prepare(system)
        recovery.reconcile(system)
        recovery.restore_installation(system)
        assert system.env and system.active is None
        assert 'route-ensure' not in observation('NATIVE_PACKAGE_HOLD', system)


def maintenance_gate(expected):
    sys.path[:0] = ['/src/scripts','/src/src']
    import apt_enrollment as enrollment
    from application_recovery.jobs import RecoveryBusy, RecoveryJobs
    root = Path('/var/lib/dpkg/maintenance')
    root.mkdir(mode=0o700, exist_ok=True)
    config = dict(root=str(root), application_root='/fixture', backend_command=['/bin/false'],
                  backend_runtime='/run/fixture', age='/bin/false', identity='a'*32, role='pi',
                  lifecycle={'kind':'systemd'}, backend_owner=None)
    assert enrollment.PENDING.exists() == expected
    try:
        jobs = RecoveryJobs(config)
    except RecoveryBusy:
        assert expected
    else:
        assert not expected and jobs.command({'action':'list.summary'})['active'] is None


def admit_guest_archive():
    sys.path.insert(0,'/src/scripts')
    import apt_enrollment as enrollment
    # Signed archive admission and systemd have their own native APT fixture.
    # This boot fixture exercises the real marker, worker, and dpkg hooks.
    enrollment.write(enrollment.CONFIG, enrollment.json_bytes({'machine':'1'*32, 'files':{}}))
    with patch.object(enrollment,'authenticate'), patch.object(enrollment,'unit_state',return_value=False):
        enrollment.before(['/fixture/probe.deb'])
    maintenance_gate(True)


def main():
    assert os.getpid() != 1 and Path("/fixture-guest").exists()
    record = read_record()
    print("GUEST_BOOT", BOOT, flush=True)
    if not record:
        pending = {}
        for route in ("gpio4", "gpio20"):
            system = model(route, BOOT, True)
            system.state, system.active = "exact_ready", route
            system.config["transmit"] = True
            def quiesce():
                assert recovery.takeover_phase() == "maintenance"
                system.config["transmit"] = False
            system.quiesce_for_takeover = quiesce
            def interrupted_release(selected):
                assert recovery.takeover_phase() == "maintenance" and selected == system.active
                system.state, system.active = "neutral_ready", None
                raise KeyboardInterrupt()
            system.release_route = interrupted_release
            try:
                recovery.takeover(system, "takeover-begin")
            except KeyboardInterrupt:
                pass
            else:
                raise AssertionError("expected interruption during release")
            recovery.takeover(system, "takeover-begin")
            if route == "gpio20":
                recovery.takeover(system, "takeover-ready")
            recovery.restore_installation(system)
            assert system.active is None and "route-ensure" not in observation("INTERRUPTED_RELEASE", system)
            pending[route] = recovery.takeover_phase()
        check_package_hold(True)
        admit_guest_archive()
        Path("/interrupt").touch()
        result = subprocess.run(["dpkg", "-i", "/fixture/probe.deb"])
        assert result.returncode != 0
        assert "Status: install ok half-configured" in Path("/var/lib/dpkg/status").read_text()
        print("DPKG half-configured before reboot", flush=True)
        write_record({"boot": BOOT, "pending": pending})
        return "REBOOT"

    assert record["boot"] != BOOT
    maintenance_gate(True)
    check_package_hold(False)
    for route, phase in record["pending"].items():
        system = model(route, record["boot"], True)
        assert recovery.takeover_phase() == phase
        try:
            switch_authority()
        except recovery.installer.ContractError:
            pass
        else:
            raise AssertionError("switch authorized during interrupted package maintenance")
        recovery.prepare(system)
        assert system.env is True
        recovery.reconcile(system)
        assert system.active is None and "route-ensure" not in observation("REBOOT_INHIBITED", system)
    assert "Status: install ok half-configured" in Path("/var/lib/dpkg/status").read_text()
    subprocess.run(["dpkg", "--configure", "-a"], check=True)
    assert "Status: install ok installed" in Path("/var/lib/dpkg/status").read_text()
    maintenance_gate(False)
    verify_operator_handback(record)
    print("MAINTENANCE_RETRY_VERIFIED", flush=True)
    return "TAKEOVER_VERIFIED"


def verify_operator_handback(record):
    for route in record["pending"]:
        system = model(route, record["boot"], False)
        system.state = "neutral_ready"
        assert switch_authority() == "operator-handback"
        # Exercise the same worker launched by a confirmed switch. Model the
        # provider's independent persistence of the selected route.
        chosen = "gpio20" if route == "gpio4" else route
        original = system.call
        reject = True
        def operator_call(operation, arguments=()):
            if operation == "route-ensure":
                system.calls.append((operation, tuple(arguments)))
                assert arguments == ["--route", chosen, "--plan-sha256", "c"*64]
                if reject:
                    raise recovery.installer.ContractError("simulated provider refusal")
                system.config["route"] = system.active = chosen
                system.state = "exact_ready"
                return {"operation": operation, "planSha256": arguments[-1], "response": {"status": "restored"}}
            return original(operation, arguments)
        system.call = operator_call
        try:
            recovery.operator_switch(system, chosen, "c"*64, "f"*64, True)
        except recovery.installer.ContractError:
            pass
        else:
            raise AssertionError("stale binding admitted")
        assert system.active is None and recovery.takeover_phase() == "selection"
        try:
            recovery.operator_switch(system, chosen, "c"*64, "a"*64, True)
        except recovery.installer.ContractError:
            pass
        else:
            raise AssertionError("provider refusal accepted")
        assert recovery.takeover_phase() == "selection" and system.active is None
        reject = False
        system.interrupt = "complete"
        try:
            recovery.operator_switch(system, chosen, "c"*64, "a"*64, True)
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError("expected interruption before handback commit")
        assert recovery.takeover_phase() == "selection" and system.active == chosen
        system.interrupt = None
        mutations = system.calls.count(("route-ensure", ("--route", chosen, "--plan-sha256", "c"*64)))
        recovery.operator_switch(system, chosen, "c"*64, "a"*64, True)
        assert system.calls.count(("route-ensure", ("--route", chosen, "--plan-sha256", "c"*64))) == mutations
        assert recovery.takeover_phase() == "complete" and system.active == chosen
        recovery.takeover(system, "takeover-begin")
        assert recovery.takeover_phase() == "complete" and system.active == chosen
        assert switch_authority() == "operator-switch"
        observation("OPERATOR_HANDBACK", system)


if __name__ == "__main__":
    if sys.argv[1:] == ["configure"]:
        maintenance_gate(True)
        record = read_record()
        assert record["boot"] != BOOT
        check_package_hold(False)
        for route in record["pending"]:
            system = model(route, record["boot"], False)
            if recovery.takeover_phase() == "selection":
                system.state = "neutral_ready"
            recovery.restore_installation(system)
            assert "route-ensure" not in observation("DPKG_CONFIGURE_RETRY", system) and system.active is None
            recovery.takeover(system, "takeover-ready")
            recovery.takeover(system, "takeover-ready")
            recovery.restore_installation(system)
            recovery.reconcile(system)
            assert system.active is None and "route-ensure" not in observation("AWAITING_SELECTION", system)
            try:
                switch_authority()
            except recovery.installer.ContractError:
                pass
            else:
                raise AssertionError("configure script exposed operator selection")
    else:
        print(main(), flush=True)
