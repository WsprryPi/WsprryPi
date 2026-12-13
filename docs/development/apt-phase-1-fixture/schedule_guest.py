# SPDX-License-Identifier: MIT
"""Scheduling assertions for disposable populated ARM64 systemd guests only."""
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import time

import populated as vm
import reconciliation_trace as trace

FIXTURE = Path('/fixture')
SCENARIO = FIXTURE/'ordinary'
GRANT = vm.ROOT/'grant-digest'


def matches(name):
    if name.endswith(('-gap-reboot', '-release-cuts')) and not name.startswith('provider-on-'):
        return False
    if name.endswith('-grant-cut') and '-off-' in name:
        return False
    return bool(re.fullmatch(r'(provider|combined)-(on|off)-(Always|Never)(-(busy(-same|-replace|-clear|-external)?|retry|edit|stop|interrupt|dpkg|retry-edit|retry-stop|boot|boot-edit|boot-stop|boot-dpkg|stale-ack|config-fail|unpack-fail|release-cuts|gap-reboot|accept-cut|ready-cut|grant-cut))?', name))


def active():
    return SCENARIO.exists() and matches(SCENARIO.read_text().strip())


def settings():
    db = next(vm.STATE.glob('generation-*/state.sqlite3'))
    with sqlite3.connect(f'file:{db}?mode=ro', uri=True) as conn:
        return json.loads(conn.execute("select payload from records where kind='managed-settings'").fetchone()[0])


def executable():
    return vm.NEW if vm.NEW.exists() else vm.OLD


def intent():
    return vm.provider.recovery.checked_schedule(json.loads(vm.output(executable(), '--route-observation', '--scheduling-intent')))


def patch(value):
    trace.guard()
    marker = FIXTURE/'seeded'
    marker.unlink(missing_ok=True)
    draft = FIXTURE/'draft'
    draft.write_text(json.dumps(value))
    draft.replace(FIXTURE/'seed')
    limit = time.monotonic() + 30
    while not marker.exists():
        assert time.monotonic() < limit, 'managed update timed out'
        time.sleep(.1)
    current = intent()
    print('MANAGED UPDATE', current, flush=True)
    return current


def seed(name):
    trace.guard()
    _, state, policy, *fault = name.split('-')
    enabled = state == 'on'
    second = (int(time.time()) + 40) % 60
    before = patch({'Operation': {'Mode': 'QRSS', 'Transmit': enabled, 'Enable on Boot': policy},
                    'CW': {'Message': 'E', 'Base Frequency': 14097000, 'Dot Seconds': 20 if fault == ['interrupt'] else .02,
                           'Start Minute': 0, 'Start Second': second, 'Repeat Minutes': 1,
                           'Fade Shape': 'none', 'Fade In Ms': 0, 'Fade Out Ms': 0, 'Fade Slice Ms': 5}})
    assert before['effective'] is before['transmit'] is enabled and before['route'] == 'gpio4', before
    saved = settings()
    assert saved['configuration']['Operation']['Enable on Boot'] == policy
    assert saved['configuration']['CW']['Start Second'] == second
    facts = vm.provider.facts
    facts.write_text(json.dumps(dict(json.loads(facts.read_text()), transmit=enabled)))
    saved['seeded_ns'] = time.time_ns()
    saved['files'] = vm.snapshot()['files']
    (vm.ROOT/'seed.json').write_text(json.dumps(saved))
    return before


def interrupt_hook(point, action='finish'):
    # Stop only the disposable APT hook, after the durable effect under test.
    import os
    import sys
    trace.guard()
    assert Path(sys.argv[0]) == vm.apt.TOOL and sys.argv[1:] == [action]
    (vm.ROOT/('cut-' + point)).touch(exist_ok=False)
    os._exit(73)


def refuse_invalid_application_grants(record, raw, tx, value):
    # Exercise the installed private validator with a correct digest for each
    # rejected transaction, immediately before the real single submission.
    trace.guard()
    assert not tx.get('driver') and intent() == value
    grant = dict(pid=int(trace.property_of(trace.DAEMON, 'MainPID')),
                 **{k:value[k] for k in ('process', 'configuration', 'settings', 'recurrence')})
    valid = dict(tx, resumeSchedule=grant)
    invalid = [dict(valid, applicationMigration=False), dict(valid, driver=True),
               dict(valid, predecessor=None), dict(valid, targets={'other':{}}),
               dict(valid, installer_provider=dict(tx['installer_provider'], route='gpio20')),
               dict(valid, resumeSchedule=dict(grant, settings='0'))]
    try:
        for candidate in invalid:
            data = vm.apt.json_bytes(candidate)
            vm.apt.write(record, data)
            result = subprocess.run([executable(), '--resume-scheduling', hashlib.sha256(data).hexdigest()],
                                    capture_output=True, timeout=15)
            assert result.returncode > 0 and intent() == value
    finally:
        vm.apt.write(record, raw)
    print('REJECTED APPLICATION GRANTS', len(invalid), flush=True)


def observe(value):
    trace.guard()
    print('SCHEDULE OBSERVED', value, flush=True)
    if SCENARIO.read_text().strip().endswith('-interrupt') and not (vm.ROOT/'interrupted-pid').exists():
        pid = trace.property_of(trace.DAEMON, 'MainPID')
        slot = launch(pid)
        assert progress()['in_flight'] and value['effective']
        (vm.ROOT/'interrupted-pid').write_text(pid)
        print('INTERRUPTING SLOT', slot, pid, flush=True)
    record = vm.apt.RESUME_RECORD
    if record.exists():
        raw = record.read_bytes()
        tx = json.loads(raw)
        if tx.get('suspended') and 'resumeSchedule' not in tx:
            if tx.get('applicationMigration'):
                refuse_invalid_application_grants(record, raw, tx, value)
            (vm.ROOT/'before-grant').write_text(str(time.time_ns()))
        if 'resumeSchedule' in tx:
            (vm.ROOT/'after-grant').write_text(str(time.time_ns()))
            with GRANT.open('x') as witness:
                witness.write(hashlib.sha256(raw).hexdigest())
            if SCENARIO.read_text().strip().endswith('-grant-cut'):
                interrupt_hook('grant')


def intervene(name):
    if matches(name) and name.endswith(('-stop', '-edit')):
        old = intent()
        new = patch({'CW': {'Message': 'T'}} if name.endswith('-edit') else {'Operation': {'Transmit': False}})
        assert int(new['generation']) > int(old['generation']) and not new['transmit']


def events(pid):
    path = FIXTURE/f'trace-{pid}.json'
    return json.loads(path.read_bytes())['events'] if path.exists() else []


def progress():
    return json.loads(next(vm.STATE.glob('generation-*/configuration.recurrence-progress.json')).read_bytes())['record']


def reservations(pid):
    return sorted((FIXTURE/f'{pid}.simulated-launch').glob('*.waiting'))


def launch(pid):
    deadline = time.monotonic() + 75
    while not reservations(pid):
        assert time.monotonic() < deadline, (pid, progress(), events(pid)[:4])
        time.sleep(.1)
    waiting, = reservations(pid)
    slot = int(waiting.stem)
    record = progress()
    assert int(record['in_flight']['last_start_ns']) == slot == int(record['consumed_through_utc_ns'])
    assert not any(e['kind'] == 'execution_start' for e in events(pid))
    draft = waiting.with_suffix('.tmp')
    draft.write_text(str(slot))
    draft.replace(waiting.with_suffix('.release'))
    while waiting.with_suffix('.release').exists():
        assert time.monotonic() < deadline
        time.sleep(.1)
    return slot


def finish(name, before, output, *, migration=None):
    import direct_driver as driver
    trace.guard()
    app_only = migration == 'app'
    if app_only:
        assert not (vm.ROOT/'retired-once').exists() and vm.provider.owner.apt_ticket() is None
    else:
        assert (vm.ROOT/'retired-once').read_text() == ('1.1.2-1' if migration else '1.1.4-1')
    assert json.loads(vm.provider.owner.DEFAULT_RECORD.read_bytes())['manifest']['debianVersion'] == (
        '1.1.2-1' if app_only else '1.1.5-1')
    busy = '-busy' in name
    resumed = before['effective'] and not busy and not name.endswith(('-edit', '-stop', '-stale-ack', '-ready-cut'))
    if name.endswith('-stale-ack'):
        assert 'Scheduling could not be confirmed' in output
    if busy:
        assert 'Automatic route restoration could not be verified' in output
        assert vm.provider.recovery.ROUTE_NOTICE.read_bytes() == b'route-review\n'
    if name.endswith('-grant-cut'):
        assert 'Scheduling handback already attempted' in output
    else:
        assert ('Scheduling resumed for the next eligible slot.' in output) == resumed
    if name.endswith('-ready-cut'):
        assert vm.provider.recovery.ROUTE_NOTICE.exists()
    if app_only:
        assert vm.provider.recovery.takeover_phase() is None
    else:
        assert vm.provider.recovery.takeover_phase() == ('selection' if busy or name.endswith('-ready-cut') else 'complete')
    assert vm.provider.Station().active == (None if busy else 'gpio4')
    pid = trace.property_of(trace.DAEMON, 'MainPID')
    if not busy and not app_only:
        assert (vm.ROOT/'socket-ack').read_text() == pid
    after = intent()
    print('HAND BACK', after, time.time(), flush=True)
    assert after['station'] == before['station'] and after['process'] != before['process']
    assert after['effective'] is after['transmit'] is resumed
    saved = json.loads((vm.ROOT/'seed.json').read_text())
    assert vm.snapshot()['files'] == saved['files']
    expected = saved['configuration']
    expected['Operation']['Transmit'] = resumed
    if name.endswith('-edit'):
        expected['CW']['Message'] = 'T'
    current = settings()
    assert current['configuration'] == expected and current['scheduling'] == saved['scheduling'], current
    assert GRANT.exists() == resumed
    if resumed:
        assert int(after['generation']) == int(before['generation']) + 2
        replay = subprocess.run([executable(), '--resume-scheduling', GRANT.read_text()], capture_output=True)
        assert replay.returncode and intent() == after
        slot = launch(pid)
        print('FIRST SLOT', slot, flush=True)
        lower = int((vm.ROOT/'before-grant').read_text())
        upper = int((vm.ROOT/'after-grant').read_text())
        period = 60 * 10**9
        assert lower - saved['seeded_ns'] > period, 'no missed occurrence'
        assert slot % period == expected['CW']['Start Second'] * 10**9
        assert lower < slot <= upper + period, (lower, slot, upper)
        assert len((FIXTURE/f'configured-{pid}').read_text().splitlines()) == 1
        print('GRANT INTERVAL', lower, upper, 'first eligible', slot, flush=True)
        deadline = time.monotonic() + 45
        while progress()['in_flight'] and int(progress()['consumed_through_utc_ns']) == slot:
            assert time.monotonic() < deadline, progress()
            time.sleep(.2)
        observed = events(pid)
        kinds = [e['kind'] for e in observed]
        print('SLOT TRACE', kinds[:15], flush=True)
        assert kinds.count('execution_start') == 1 and 'complete' in kinds and any(e['rf_on'] for e in observed)
        if name.endswith('-interrupt'):
            old = (vm.ROOT/'interrupted-pid').read_text()
            interrupted = [e['kind'] for e in events(old)]
            assert interrupted.count('execution_start') == interrupted.count('cancelled') == 1, interrupted
            assert 'complete' not in interrupted and 'cleanup' in interrupted, interrupted
            journal = vm.output('journalctl', '-b', '--no-pager', '-o', 'cat', '_PID=' + old)
            assert journal.index('Started QRSS transmission') < journal.index('received SIGTERM') < journal.index('Transmission canceled')
            print('CLEAN INTERRUPTION', old, interrupted, flush=True)
    else:
        time.sleep(61)
        assert not (FIXTURE/f'configured-{pid}').exists()
        assert not reservations(pid) and not any(e['kind'] == 'execution_start' for e in events(pid))
    vm.verify_services(executable(), vm.apt.OLD_UNITS if migration == 'driver' else vm.apt.VENDOR)
    trace.audit()
    driver.ordinary_package(3)
    assert not vm.output('dpkg', '--audit')
    assert trace.property_of(trace.DAEMON, 'MainPID') == pid
    assert intent()['effective'] is resumed
    if not app_only and not busy and not name.endswith('-ready-cut'):
        vm.apt.rp1_selection(completed=True)

def retry_boot():
    import direct_driver as driver
    trace.guard()
    name = SCENARIO.read_text().strip()
    marker = vm.ROOT/'reboot-next'
    prior = json.loads(marker.read_bytes())
    assert matches(name) and ('-boot' in name or '-busy-' in name or name.endswith('-gap-reboot')) and trace.BOOT.read_text() != prior['boot']
    marker.unlink()
    driver.board()
    if '-busy-' in name:
        verify_correction(name, prior)
        return
    trace.begin()
    if name.endswith('-gap-reboot'):
        assert (vm.ROOT/'cut-binding').exists()
        assert vm.apt.file_digest(vm.provider.owner.DEFAULT_RECORD) == prior['previous']
        assert vm.apt.driver_record()['phase'] == 'releasing'
        assert vm.output('dpkg-query','-W','-f=${Version}',vm.apt.DRIVER) == '1.1.4-1'
    assert vm.apt.file_digest(vm.apt.RESUME_RECORD) == prior['custody']
    assert vm.provider.recovery.takeover_phase() == 'package'
    assert not trace.BINDING.exists() and vm.provider.Station().active is None
    if name.endswith('-gap-reboot'):
        trace.start_and_wait('start', *vm.apt.UNITS[:2])
    else:
        vm.run('systemctl', 'start', *vm.apt.UNITS[:2])
    if name.startswith('combined-'):
        vm.apt.joint_fence(vm.apt.driver_record())
    else:
        vm.verify_idle_backend(vm.NEW)
        assert not intent()['effective']
        intervene(name)
    assert not GRANT.exists()
    print('NEW BOOT CUSTODY VERIFIED', trace.BOOT.read_text().strip(), flush=True)
    if name.endswith('-dpkg'):
        args = ['dpkg', '--configure', '-a']
    else:
        args = ['apt','-y','-o','Dir::Etc::sourcelist='+str(vm.apt.SOURCE),'-o','Dir::Etc::sourceparts=-']
        args += ['upgrade'] if name.startswith('combined-') else ['install',vm.apt.DRIVER]
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(result.stdout, flush=True)
    result.check_returncode()
    assert not vm.apt.PENDING.exists() and not vm.apt.RESUME.exists()
    assert vm.output('dpkg-query','-W','-f=${Version}',vm.apt.DRIVER) == '1.1.5-1'
    assert vm.output('dpkg-query','-W','-f=${Version}','wsprrypi') == ('4.0~phase2' if name.startswith('combined-') else '4.0~phase1')
    finish(name, prior['baseline'], result.stdout)
    print('ORDINARY_VERIFIED', name, 'updated', flush=True)


def correct(name):
    # D05. Model the provider's switch, including its offline write through
    # the real application owner. Require a live application acknowledgement.
    import direct_driver as driver
    from application_ack import restart_with_ack
    from unittest.mock import patch as replace
    trace.guard()
    recovery = vm.provider.recovery
    station = driver.RunningStation()
    (vm.ROOT/'manual-correction').touch(exist_ok=False)
    assert recovery.takeover_phase() == 'selection' and recovery.package_switch_available()
    assert station.configuration() == dict(backend='rp1-gpclk',route='gpio4',transmit=False)
    if name.endswith('-clear'):
        recovery.operator_remove(station, 'gpio4')
    elif name.endswith('-external'):
        old = station.service_pid()
        recovery.select_external_output(station, old)
        deadline = time.monotonic() + 45
        while station.service_pid() in (old, 0) or recovery.EXTERNAL_SELECTION.exists():
            assert time.monotonic() < deadline, 'external restart timed out'
            time.sleep(.2)
        assert station.installation_editing_state() == 'ready'
    else:
        route = 'gpio20' if name.endswith('-replace') else 'gpio4'
        station.config['route'] = route
        original = station.call
        def select(op, args=()):
            if op != 'route-ensure':
                return original(op, args)
            assert args == ['--route', route, '--plan-sha256', 'c'*64]
            vm.run('systemctl','stop',trace.DAEMON)
            vm.run(vm.NEW, '--route-maintenance', '--state-directory', vm.STATE, '--configure-route', route)
            station.observe_route('exact_ready', route)
            pid = restart_with_ack(installed=True, route=route)
            (vm.ROOT/'ack-pid').write_text(str(pid))
            return dict(operation=op,planSha256='c'*64,response=dict(status='restored'))
        with replace.object(station, 'call', side_effect=select):
            recovery.operator_switch(station, route, 'c'*64, station.ownership()['runtime']['bindingSha256'], True)
    verify_choice(name, station)
    trace.audit()
    vm.put(vm.ROOT/'reboot-next',vm.apt.json_bytes(dict(boot=trace.BOOT.read_text(),baseline=intent())),0o600)
    print('CORRECTED BEFORE REBOOT', name, flush=True)


def verify_choice(name, station):
    expected = 'gpio20' if name.endswith('-replace') else 'gpio4'
    backend = 'si5351' if name.endswith('-external') else 'rp1-gpclk'
    assert station.configuration() == dict(backend=backend, route=expected, transmit=False), station.configuration()
    assert vm.provider.Station().active == (None if name.endswith(('-clear','-external')) else expected)
    assert not vm.provider.recovery.ROUTE_NOTICE.exists() and not GRANT.exists()
    assert vm.provider.recovery.takeover_phase() == ('selection' if name.endswith('-clear') else 'complete')
    assert not intent()['effective']
    assert not (FIXTURE/f'configured-{station.service_pid()}').exists()


def verify_correction(name, prior):
    import direct_driver as driver
    trace.begin()
    vm.run('systemctl','start', *vm.apt.UNITS[:2])
    station = driver.RunningStation()
    assert station.installation_editing_state() == 'ready'
    assert intent()['process'] != prior['baseline']['process']
    verify_choice(name, station)
    time.sleep(61)
    verify_choice(name, station)
    vm.verify_services(executable(), vm.apt.OLD_UNITS if migration == 'driver' else vm.apt.VENDOR)
    trace.audit()
    assert not vm.output('dpkg','--audit')
    print('ORDINARY_VERIFIED', name, 'updated', flush=True)


def release_cuts(command, reboot=False):
    trace.guard()
    previous = vm.provider.owner.DEFAULT_RECORD.read_bytes()
    original = intent()
    for point in ('kill-planner', 'kill-review', 'held', 'idle', 'before', 'binding', 'gap', 'released'):
        if reboot and point != 'gap':
            continue
        if point.startswith('kill-'):
            (vm.ROOT/point).touch(exist_ok=False)
        elif point in ('held', 'idle'):
            (vm.ROOT/'hold-fault').write_text(point)
        elif point == 'before':
            (vm.ROOT/'release-fault').write_text('before')
        result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(result.stdout, flush=True)
        assert result.returncode and not GRANT.exists(), point
        if point.startswith('kill-'):
            assert not (vm.ROOT/point).exists() and intent() == original
            assert vm.provider.recovery.takeover_phase() == 'complete'
        elif point in ('held', 'idle'):
            assert (vm.ROOT/('cut-' + point)).exists() and trace.BINDING.exists()
            assert vm.provider.recovery.takeover_phase() == 'maintenance'
            tx = vm.apt.driver_record()
            assert tx['phase'] == 'releasing' and tx['station']['schedule'] == original
            # The hold inhibits effective operation before the idle override is persisted.
            current = intent()
            print('HELD INTENT', point, current, flush=True)
            assert 'suspended' not in tx and not current['effective'], current
            if point == 'held':
                assert current['generation'] == original['generation'] and current['transmit'], current
            else:
                assert vm.provider.recovery.suppressed_schedule(tx['station'], current), current
        else:
            tx = vm.apt.driver_record()
            assert tx['phase'] == 'releasing' and tx['station']['schedule'] == original
            assert vm.provider.recovery.takeover_phase() == 'package'
            assert vm.provider.Station().active is None and not intent()['effective']
            assert trace.BINDING.exists() == (point in ('before','binding'))
            if point == 'gap':
                assert (vm.ROOT/'cut-binding').exists()
                trace.start_and_wait('restart', trace.DAEMON)
                vm.verify_idle_backend(vm.NEW)
                trace.audit()
            if point == 'released':
                assert vm.provider.owner.apt_ticket()['phase'] == 'released'
        if point != 'released':
            assert vm.provider.owner.DEFAULT_RECORD.read_bytes() == previous
        print('INTERRUPTION VERIFIED', point, flush=True)


def retry_cut(name, result):
    trace.guard()
    tx = vm.apt.driver_record()
    assert result.returncode and set(tx['configured']) == set(tx['targets'])
    point = name.split('-')[-2]
    phase = dict(accept='package', ready='selection', grant='complete')[point]
    assert vm.provider.recovery.takeover_phase() == phase and trace.BINDING.exists()
    assert intent()['effective'] == GRANT.exists() == (point == 'grant')
    if point == 'accept':
        assert not (vm.ROOT/'interrupt-accept').exists() and vm.provider.Station().active is None
        assert vm.provider.owner.apt_ticket()['phase'] == 'complete'
        assert json.loads(vm.provider.owner.DEFAULT_RECORD.read_bytes())['manifest']['debianVersion'] == '1.1.5-1'
    else:
        assert (vm.ROOT/('cut-' + point)).exists() and vm.provider.Station().active == 'gpio4'
    print('INTERRUPTION VERIFIED', point, flush=True)
    retry = subprocess.run(['dpkg','--configure','-a'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    print(retry.stdout, flush=True)
    return retry
