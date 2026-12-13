# SPDX-License-Identifier: MIT
"""Only inside the populated systemd guest. RP1 device observations are modeled."""
import json
import os
import subprocess
import sys
from contextlib import redirect_stdout
import time
from pathlib import Path

import populated as vm
from provider_handoff import Station, modeled_binding, owner, recovery

UNIT = 'wsprrypi-rp1-reconcile.service'
DAEMON = 'wsprrypi.service'
SENTINEL = 'unrelated-failure.service'
ROOT = vm.ROOT
BINDING = recovery.BINDING
SYSTEM = recovery.Linux
BOOT = Path('/proc/sys/kernel/random/boot_id')
CURSOR = Path('/run/qualification-cursor')


def guard():
    assert Path('/fixture/populated-test-only').is_file()
    assert Path('/proc/1/comm').read_text().strip() == 'systemd'
    assert 'systemd.unit=phase1-guest.target' in Path('/proc/cmdline').read_text()


def property_of(unit, key):
    return vm.output('systemctl', 'show', unit, '-p', key, '--value')


def failed():
    return {row.split()[0] for row in vm.output(
        'systemctl', '--failed', '--plain', '--no-legend', '--no-pager').splitlines()}


def begin():
    guard()
    vm.put(Path('/run/systemd/system')/SENTINEL,
           b'[Service]\nType=oneshot\nExecStart=/bin/false\n')
    vm.run('systemctl', 'daemon-reload')
    assert subprocess.run(['systemctl', 'start', SENTINEL]).returncode
    units = failed()
    assert SENTINEL in units and not units.intersection({DAEMON, UNIT})
    vm.run('journalctl', '--sync')
    cursor = vm.output('journalctl', '-b', '-n1', '--show-cursor', '--no-pager').split('-- cursor: ')[-1]
    assert cursor.startswith('s=')
    baseline = dict(cursor=cursor, boot=BOOT.read_text().strip(), failed=sorted(units),
                    failure=property_of(SENTINEL, 'ExecMainStartTimestampMonotonic'),
                    restarts=property_of(DAEMON, 'NRestarts'))
    CURSOR.write_text(json.dumps(baseline))
    print('TRACE BASELINE', baseline, flush=True)


def audit(*, quiet=False):
    baseline = json.loads(CURSOR.read_text())
    assert baseline['boot'] == BOOT.read_text().strip()
    assert property_of(SENTINEL, 'ExecMainStartTimestampMonotonic') == baseline['failure']
    assert sorted(failed()) == baseline['failed'], failed()
    assert property_of(DAEMON, 'NRestarts') == baseline['restarts']
    vm.run('journalctl', '--sync')
    argv = ['journalctl', '--no-pager', '--after-cursor', baseline['cursor'], '-o', 'json']
    for name in (DAEMON, UNIT, 'wsprrypi-maintenance.service', 'rp1-*.service'):
        argv.extend(['-u', name])
    rows = [json.loads(line) for line in vm.output(*argv).splitlines()]
    assert rows or quiet, 'No service journal evidence'
    if quiet:
        assert not any(row.get('JOB_TYPE') in ('start', 'restart', 'stop') for row in rows), rows
    for row in rows:
        message = row.get('MESSAGE', '')
        assert row.get('JOB_RESULT', 'done') == 'done', message
        assert row.get('UNIT_RESULT', 'success') == 'success', message
        assert not any(text in message for text in (
            'Failed with result', 'Main process exited', 'Failed to start',
            'RP1 startup recovery refused', 'RP1 provider unavailable')), message
    print('TRACE CHECKED', len(rows), 'records', flush=True)


def restart(*, refused=False, idle=True):
    guard()
    start_and_wait('restart', DAEMON, refused=refused)
    vm.verify_idle_backend(vm.OLD, hold=idle)
    vm.verify_services(vm.OLD, vm.apt.OLD_UNITS)


def start_and_wait(action, *units, refused=False):
    guard()
    assert action in ('start', 'restart') and DAEMON in units
    previous = vm.output('journalctl', '-b', '-n1', '--show-cursor', '--no-pager').split('-- cursor: ')[-1]
    assert previous.startswith('s=')
    vm.run('systemctl', action, *units)
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        events = vm.output('journalctl', '-u', UNIT, '--after-cursor', previous, '--no-pager', '-o', 'json')
        jobs = [row for row in map(json.loads, events.splitlines()) if row.get('JOB_TYPE') == 'start' and row.get('JOB_RESULT')]
        if jobs:
            assert len(jobs) == 1 and jobs[0]['JOB_RESULT'] == ('failed' if refused else 'done'), jobs
            stamp = jobs[0]['__MONOTONIC_TIMESTAMP']
            break
        time.sleep(.2)
    else:
        raise AssertionError('Missing automatic post-start reconciliation')
    result = property_of(UNIT, 'Result')
    print('POST-START', stamp, result, recovery.takeover_phase(), BINDING.exists(), flush=True)
    assert result == ('exit-code' if refused else 'success')
    if refused:
        assert 'RP1 startup recovery refused' in events and str(BINDING) in events, events
    elif recovery.takeover_phase() in ('package', 'selection'):
        assert ('RP1 takeover awaiting operator handback' in events or
                'RP1 reconciliation already in progress' in events), events


class GuestStation(Station):
    # Retain real service, checkpoint, boot, and lock operations in the guest.
    environment = SYSTEM.environment
    lock = SYSTEM.lock
    boot = SYSTEM.boot
    service = SYSTEM.service
    service_pid = SYSTEM.service_pid
    installation_editing_state = SYSTEM.installation_editing_state
    verify_takeover_installation = SYSTEM.verify_takeover_installation
    checkpoint = SYSTEM.checkpoint
    save = SYSTEM.save

    def activation_journal(self, name='activation.json'):
        # Model the provider start intent while the service drop-in is active.
        if name == 'application.json' and os.environ.get('WSPRRYPI_ROUTE_RESTORE_IDLE'):
            return dict(boot=self.boot(), phase='start-intent')
        return None

    def ownership(self):
        if not owner.DEFAULT_RECORD.exists():
            return None
        record = super().ownership()
        if json.loads(BINDING.read_bytes()) != modeled_binding(record['runtime']):
            raise ValueError('wrong fixture binding')
        return record

    def call(self, operation, arguments=()):
        result = super().call(operation, arguments)
        if operation == 'route-ensure':
            if result['response']['status'] == 'restored':
                scenario = Path('/fixture/ordinary')
                import schedule_guest
                if schedule_guest.active() or (scenario.exists() and scenario.read_text().strip() == 'combined-ack'):
                    from application_ack import restart_with_ack
                    pid = restart_with_ack(installed=True)
                    with (ROOT/'socket-ack').open('x') as proof:
                        proof.write(str(pid))
                else:
                    pid = self.service_pid()
                (ROOT/'ack-pid').write_text(str(pid))
            self.observe_route(self.state, self.active)
            if (result['response']['status'] == 'restored' and scenario.exists()
                    and scenario.read_text().strip().endswith('-ready-cut')):
                schedule_guest.interrupt_hook('ready')
        if operation == 'inspect':
            result['activation']['value']['activationJournal'] = None
            app = result['manager']['query']['state']['application']
            if app:
                # The migrated predecessor can have a selected device and
                # no current application acknowledgement. Never manufacture
                # readiness merely because the service is running.
                if (ROOT/'ack-pid').exists():
                    app['ready']['pid'] = int((ROOT/'ack-pid').read_text())
                    scenario = Path('/fixture/ordinary')
                    if (scenario.exists() and scenario.read_text().strip().endswith('-stale-ack')
                            and recovery.takeover_phase() == 'complete' and vm.apt.RESUME_RECORD.exists()):
                        app['ready']['pid'] += 1
                else:
                    result['manager']['query']['state']['application'] = None
        return result


def installer_step(step):
    guard()
    # Run the installer's shell sequencing. Only provider device effects and
    # the progress renderer are replaced. systemctl and install run normally.
    vm.run('bash', '-c', r"""
source /src/scripts/install.sh || exit 1
ACTION=install
DRY_RUN=false
INSTALL_RP1_GPCLK_DKMS=true
RP1_GPCLK_DKMS_REPOSITORY=WsprryPi/RP1-GPIO-CLK-DKMS
RP1_GPCLK_DKMS_STATE_DIR=/fixture/populated
RP1_GPCLK_DKMS_HELPER=/fixture/populated/model-provider
exec_command() {
    shift
    if [[ -z "${!#}" ]]; then set -- "${@:1:$#-1}"; fi
    if [[ $1 == python3 && $2 == "$RP1_GPCLK_DKMS_HELPER" ]]; then
        [[ $5 == activate-runtime || $5 == prepare-runtime-update ]] || exit 2
        python3 -B /src/docs/development/apt-phase-1-fixture/reconciliation_trace.py "$5"
    else
        "$@"
    fi
}
"$1"
""", 'fixture', step)


def install_units():
    guard()
    units = vm.apt.OLD_UNITS
    (units/'wsprrypi.service.d/92-rp1-qualification.conf').unlink()
    for name in (UNIT, '92-rp1-reconcile.conf'):
        target = units/UNIT if name == UNIT else units/'wsprrypi.service.d'/name
        vm.put(target, (Path('/src/systemd')/name).read_bytes())
    vm.run('systemctl', 'daemon-reload')
    assert UNIT in property_of(DAEMON, 'ExecStartPost')
    assert 'runtime_reconcile.py reconcile' in property_of(UNIT, 'ExecStart')


def bind():
    BINDING.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    owner.atomic_json_new(BINDING, modeled_binding(Station().ownership()['runtime']))


def control():
    install_units()
    bind()
    begin()
    installer_step('remove_legacy_services')
    installer_step('prepare_rp1_gpclk_runtime_update')
    assert not BINDING.exists() and owner.DEFAULT_RECORD.exists()
    for _ in range(2):
        installer_step('activate_rp1_gpclk_runtime_administration')
        assert GuestStation().active == 'gpio4'
        restart(idle=False)
    audit()
    # A complete checkpoint cannot excuse a missing binding outside the hold.
    checkpoint = recovery.CHECKPOINT.read_bytes()
    BINDING.unlink()
    restart(refused=True)
    assert recovery.CHECKPOINT.read_bytes() == checkpoint
    owner.atomic_json_new(BINDING, modeled_binding(Station().ownership()['runtime']))
    restart(idle=False)
    begin()


def verify_gap():
    assert recovery.takeover_phase() == 'package'
    assert owner.DEFAULT_RECORD.exists() and not BINDING.exists()
    assert Station().active is None and not Station().configuration()['transmit']
    restart()
    audit()


def transition():
    guard()
    marker = ROOT/'gap-observed'
    if not marker.exists():
        BINDING.unlink()
        with redirect_stdout(sys.stderr):
            verify_gap()
        marker.touch()
        raise owner.ContractError('fixture interrupted after runtime teardown')
    assert not BINDING.exists()


if __name__ == '__main__':
    guard()
    if sys.argv[1:] == ['prepare-runtime-update']:
        assert Station().active == 'gpio4'
        Station().observe_route('neutral_ready', None)
        BINDING.unlink()
    elif sys.argv[1:] == ['activate-runtime']:
        if not BINDING.exists():
            assert Station().active is None
            owner.atomic_json_new(BINDING, modeled_binding(Station().ownership()['runtime']))
            policy = Path('/run/systemd/system/wsprrypi.service.d/fixture-upgrade.conf')
            vm.put(policy, b'[Service]\nEnvironment=WSPRRYPI_UPGRADE_IDLE=1\n')
            vm.run('systemctl', 'daemon-reload')
            restart(idle=False)
            pid = property_of(DAEMON, 'MainPID')
            assert b'WSPRRYPI_UPGRADE_IDLE=1' in Path('/proc', pid, 'environ').read_bytes().split(b'\0')
            assert Station().active is None
            policy.unlink()
            vm.run('systemctl', 'daemon-reload')
    else:
        raise ValueError(sys.argv)
