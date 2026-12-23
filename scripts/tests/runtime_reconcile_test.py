#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline startup orchestration tests; fake public provider, no system effects."""
import contextlib
import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtime_reconcile as recovery
import apt_enrollment as enrollment


def digest(value):
    return recovery.installer.sha256_bytes(recovery.installer.canonical(value))


def digest_bytes(value):
    return recovery.installer.sha256_bytes(value)


class System:
    def __init__(self, route='gpio4', history=True):
        self.record = {'runtime': {'bindingSha256': 'a'*64, 'artifactSetSha256': 'b'*64,
                                  'activationPlanSha256': 'd'*64}}
        self.config = {'backend': 'rp1-gpclk', 'route': route, 'transmit': False}
        self.saved = None
        self.env = None
        self.calls = []
        self.state = 'activation_required'
        self.service_state = {'LoadState': 'loaded', 'ActiveState': 'active', 'UnitFileState': 'enabled'}
        self.current_boot = '00000000-0000-0000-0000-000000000002'
        prior = '00000000-0000-0000-0000-000000000001'
        transaction = dict(phase='complete-inhibited', boot=prior, binding='a'*64,
                           target=1 if route == 'gpio4' else 2)
        self.plan = {'version': 1, 'activationContext': 'post-reboot', 'operation': 'neutral-activation',
            'bindingSha256': 'a'*64, 'artifactSetSha256': 'b'*64,
            'bootId': self.current_boot, 'rebootEvidence': {'bootId': prior,
                'transactions': {'transaction.json': transaction if history else None}}}
        self.plan_hash = digest(self.plan)
        self.journal = {'phase': 'complete-neutral', 'plan': {'bootId': '00000000-0000-0000-0000-000000000001'}}
        self.active = None
        self.interrupt = None

    def inspect_service_command(self): pass
    def backend(self, *, wait_for_backend=False): return self.config["backend"]
    def installation_editing_state(self, *, allow_starting=False): return 'starting' if allow_starting else 'ready'
    def service_pid(self): return 123
    def bootstrap_capable(self): pass
    def lock(self, wait=False): return contextlib.nullcontext()
    def ownership(self): return copy.deepcopy(self.record)
    def configuration(self): return copy.deepcopy(self.config)
    def checkpoint(self): return copy.deepcopy(self.saved)
    def activation_journal(self, name='activation.json'):
        return copy.deepcopy(self.journal) if name == 'activation.json' else None
    def boot(self): return self.current_boot
    def service(self): return copy.deepcopy(self.service_state)
    def environment(self, idle): self.env = idle
    def save(self, value):
        self.saved = copy.deepcopy(value)
        if self.interrupt == value['phase']: raise KeyboardInterrupt()
    def call(self, operation, arguments=()):
        self.calls.append((operation, tuple(arguments)))
        if operation == 'inspect':
            return {'result': self.state, 'identities': {'installedBinding': {
                'status': 'valid', 'sha256': 'a'*64, 'value': {'artifactSetSha256': 'b'*64}}},
                'activation': {'value': {'activationJournal': copy.deepcopy(self.journal)}},
                'routes': {'active': self.active, **{key: self.config['route'] for key in
                    ('requested', 'configured', 'persisted')}},
                'manager': {'query': {'state': {'outputEnabled': False,
                    'application': {'phase': 'restored', 'ready': {'pid': 123, 'route': self.active}}
                        if self.active else None}}},
                'safety': {'owner': False, 'lease': False, 'operationalReady': self.state == 'exact_ready', 'endpointOpen': False,
                           'clock': 'quiescent', 'gpio': 'quiescent', 'dma': 'quiescent'}}
        if operation == 'activation-plan':
            return {'activationPlan': dict(self.plan, planSha256=self.plan_hash)}
        if operation == 'activation-ensure':
            assert arguments == ['--plan-sha256', self.plan_hash]
            self.journal = {'phase': 'complete-neutral', 'plan': copy.deepcopy(self.plan), 'planSha256': self.plan_hash}
            self.state = 'neutral_ready'
            if self.interrupt == operation: raise KeyboardInterrupt()
            return {'operation': operation, 'response': {'status': 'activated-neutral'}}
        if operation == 'route-plan':
            body = {'version': 1, 'operation': 'select', 'alreadyReady': self.state == 'exact_ready',
                'route': self.config['route'], 'bindingSha256': 'a'*64,
                **{key: self.config['route'] for key in
                   ('requestedRoute', 'configuredRoute', 'persistedRoute')}}
            return {'routePlan': dict(body, planSha256=digest(body))}
        if operation == 'route-ensure':
            assert arguments[:8] == ['--route', self.config['route'], '--requested-route', self.config['route'],
                                     '--configured-route', self.config['route'], '--persisted-route', self.config['route']]
            already_ready = self.state == 'exact_ready'
            self.state = 'exact_ready'
            self.active = self.config['route']
            if self.interrupt == operation: raise KeyboardInterrupt()
            return {'operation': operation, 'planSha256': arguments[-1],
                    'response': {'status': 'idempotent-ready' if already_ready else 'restored'}}
        raise AssertionError(operation)


class Tests(unittest.TestCase):
    def test_automatic_inactivity_requires_proof_and_no_binding(self):
        system = System()
        system.record = None
        with (patch.object(enrollment, 'driver_runtime', return_value=(recovery, system)),
              patch.object(enrollment.os.path, 'lexists', return_value=False) as exists,
              patch.object(enrollment, 'inactive_provider', return_value=False) as inactive):
            for policy in ('auto', 'preserve'):
                with self.assertRaisesRegex(ValueError, 'unverified installer provider'):
                    enrollment.installer_provider_state(policy)
            inactive.return_value = True
            self.assertEqual(enrollment.installer_provider_state('auto')['policy'], 'auto')
            exists.side_effect = lambda path: path == recovery.BINDING
            with self.assertRaisesRegex(ValueError, 'unverified installer provider'):
                enrollment.installer_provider_state('auto')
            exists.side_effect = None
            system.config['transmit'] = True
            with self.assertRaisesRegex(ValueError, 'unverified installer provider'):
                enrollment.installer_provider_state('auto', scheduled=True)

    def test_inactive_policy_blocks_writes_even_after_a_valid_plan(self):
        with (patch.object(recovery, 'provider_enabled', return_value=False),
              patch.object(recovery.installer, 'runtime_call') as call):
            for operation in ('activation-ensure', 'route-ensure'):
                with self.assertRaisesRegex(recovery.installer.ContractError, 'RP1 is inactive'):
                    recovery.Linux().call(operation)
            call.assert_not_called()
            station = System()
            recovery.prepare(station)
            self.assertTrue(station.env)
            self.assertEqual(recovery.reconcile(station), 'not-applicable')
            station.config['backend'] = 'si5351'
            recovery.prepare(station)
            self.assertFalse(station.env)
            self.assertFalse(station.calls)

    def test_missing_policy_helper_only_allows_unmanaged_script(self):
        with patch.object(recovery.os.path, 'lexists', return_value=False) as exists:
            for root in ('/usr/lib/wsprrypi', '/usr/local/lib/wsprrypi-apt'):
                with patch.object(recovery, '__file__', root+'/runtime_reconcile.py'):
                    self.assertFalse(recovery.provider_enabled())
            with patch.object(recovery, '__file__', '/usr/local/lib/wsprrypi/runtime_reconcile.py'):
                self.assertTrue(recovery.provider_enabled())
                exists.side_effect = lambda name: str(name).endswith('enrollment.json')
                self.assertFalse(recovery.provider_enabled())

    def test_provider_policy_never_defaults_to_eligible_after_a_failed_check(self):
        with (patch.object(recovery.os.path, 'lexists', side_effect=lambda name: str(name).endswith('preflight.py')),
              patch.object(recovery.companion, 'trusted'),
              patch.object(recovery.subprocess, 'check_output', return_value='eligible\n') as check):
            self.assertTrue(recovery.provider_enabled())
            check.return_value = 'inactive\n'
            self.assertFalse(recovery.provider_enabled())
            check.return_value = 'deferred'
            with self.assertRaises(recovery.installer.ContractError):
                recovery.provider_enabled()
            check.side_effect = subprocess.TimeoutExpired('policy', 15)
            station = System()
            recovery.prepare(station)
            self.assertTrue(station.env)
            self.assertFalse(station.calls)

    def schedule_case(self):
        system = System()
        system.config['transmit'] = True
        system.state, system.active = 'exact_ready', 'gpio4'
        system.verify_takeover_installation = lambda: None
        source = dict(schema='scheduling-intent/1', station='a'*32, process='b'*32,
                      generation='7', configuration='11', settings='11', recurrence='11',
                      suppressedFrom=None, effective=True, **system.config)
        system.scheduling_intent = lambda: source.copy()
        station = recovery.capture_driver_intent(system, system.configuration())
        idle = dict(source, transmit=False, effective=False, suppressedFrom='7', generation='8',
                    process='c'*32, configuration='12', settings='12', recurrence='12')
        current = dict(idle, process='d'*32, suppressedFrom=None)
        system.scheduling_intent = lambda: current.copy()
        system.config['transmit'] = False
        return system, dict(driver=True, restoring=True, station=station, suspended=idle), current

    def test_scheduler_owner_refuses_malformed_or_unstable_observations(self):
        system, tx, current = self.schedule_case()
        for field in current:
            bad = current.copy()
            del bad[field]
            with self.assertRaises(recovery.installer.ContractError):
                recovery.checked_schedule(bad)
        for key, value in [('station', 'a'), ('extra', True), ('generation', '01'), ('settings', '١'),
                           ('process', None), ('transmit', 0), ('effective', True), ('recurrence', 1),
                           ('configuration', str(2**64)), ('backend', 'gpio'), ('route', 'gpio8')]:
            with self.subTest(key=key), self.assertRaises(recovery.installer.ContractError):
                recovery.checked_schedule(dict(current, **{key:value}))
        with patch.object(system, 'service_pid', side_effect=[10,11]), self.assertRaises(recovery.installer.ContractError):
            recovery.observe_schedule(system, system.configuration())

    def test_scheduler_ack_needs_fresh_effective_readback(self):
        system, tx, current = self.schedule_case()
        station, idle = tx['station'], tx['suspended']
        grant = recovery.schedule_grant(system, station, idle)
        current.update(effective=True, transmit=True, generation='9')
        recovery.verify_schedule_commit(system, station, idle, grant)
        for change in (dict(generation='10'), dict(effective=False), dict(process='f'*32),
                       dict(station='b'*32), dict(route='gpio20'), dict(transmit=False)):
            with patch.dict(current, change), self.assertRaises(recovery.installer.ContractError):
                recovery.verify_schedule_commit(system, station, idle, grant)

    def test_maintenance_schedule_only_once_for_current_owner(self):
        for fault in ('success','lost-response','explicit-stop','suspended','same-value','schedule',
                      'changed-route','changed-backend','foreign','legacy','failure','unverified','masked'):
            system, tx, current = self.schedule_case()
            if fault == 'explicit-stop': tx['suspended']['suppressedFrom'] = None
            if fault == 'suspended': tx['station']['schedule']['effective'] = False
            if fault == 'same-value': current['generation'] = '9'
            if fault == 'schedule': current['recurrence'] = '13'
            if fault == 'changed-route': current['route'] = 'gpio20'
            if fault == 'changed-backend': current['backend'] = 'si5351'
            if fault == 'foreign': current['station'] = 'e'*32
            if fault == 'legacy': del tx['suspended']
            if fault == 'masked': system.service_state['UnitFileState'] = 'masked'
            phase = 'selection' if fault == 'failure' else 'complete'
            with (self.subTest(fault=fault), patch.object(recovery, 'takeover_phase', return_value=phase),
                  patch.object(enrollment, 'rp1_selection'), patch.object(recovery, 'verify_completed_route') as verify,
                  patch.object(enrollment, 'write') as write, patch.object(subprocess, 'run') as submit,
                  contextlib.redirect_stderr(io.StringIO()) as messages):
                if fault == 'success':
                    def commit(*args, **kwargs):
                        current.update(effective=True, transmit=True, generation='9')
                        return submit.return_value
                    submit.side_effect = commit
                if fault == 'unverified': verify.side_effect = ValueError('lost acknowledgement')
                if fault == 'lost-response': submit.side_effect = subprocess.TimeoutExpired('resume',15)
                submit.return_value.stdout = b'{"scheduled":true}'
                enrollment.finish_schedule(recovery, system, tx)
                enrollment.finish_schedule(recovery, system, tx)
                self.assertEqual('Scheduling resumed' in messages.getvalue(), fault == 'success')
                if fault in ('success','lost-response'):
                    write.assert_called_once_with(enrollment.RESUME_RECORD,enrollment.json_bytes(tx))
                    self.assertEqual(submit.call_count, 1)
                    self.assertEqual(submit.call_args.args[0][1:], ['--resume-scheduling', digest_bytes(enrollment.json_bytes(tx))])
                    self.assertEqual(tx['resumeSchedule']['process'], current['process'])
                else:
                    write.assert_not_called()
                    submit.assert_not_called()

    def test_verified_successor_restarts_after_each_station_write(self):
        old = dict(state='/old', digest='a'*64)
        new = dict(state='/new', digest='b'*64)
        for interruption in (1, 2, None):
            with self.subTest(interruption=interruption), contextlib.ExitStack() as stack:
                root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
                for key in ('PACKAGE_INTENT', 'PACKAGE_COMPLETE', 'HANDED_BACK', 'HOLD'):
                    stack.enter_context(patch.object(recovery, key, root/key))
                stack.enter_context(patch.object(recovery.companion, 'trusted',
                                                  side_effect=lambda path: (path.read_bytes(), path.stat())))
                writes = []
                def save(path, value):
                    path.write_bytes(recovery.installer.canonical(value))
                    path.chmod(0o600)
                    writes.append(path)
                    if len(writes) == interruption:
                        raise InterruptedError()
                stack.enter_context(patch.object(recovery.installer, 'atomic_json', side_effect=save))
                for path, value in ((recovery.PACKAGE_COMPLETE, old), (recovery.PACKAGE_INTENT, old),
                                    (recovery.HANDED_BACK, 'selection')):
                    path.write_bytes(recovery.installer.canonical(value))
                    path.chmod(0o600)
                for bad in (old, dict(old, state='/elsewhere')):
                    with self.assertRaises(recovery.installer.ContractError):
                        recovery.begin_successor(bad, old)
                with self.assertRaises(recovery.installer.ContractError):
                    recovery.begin_successor(new, dict(old, digest='c'*64))
                self.assertFalse(writes)
                if interruption:
                    with self.assertRaises(InterruptedError):
                        recovery.begin_successor(new, old)
                    self.assertEqual(recovery.takeover_phase(), 'maintenance')
                recovery.begin_successor(new, old)
                self.assertEqual(recovery.takeover_phase(), 'maintenance')
                self.assertFalse(recovery.HANDED_BACK.exists())
                self.assertEqual(recovery.strict_json(recovery.PACKAGE_INTENT.read_bytes()), new)
                self.assertEqual(recovery.strict_json(recovery.PACKAGE_COMPLETE.read_bytes()), old)

    def test_grant_checkpoint_interruption_never_submits_on_retry(self):
        driver = enrollment.DRIVER
        for durable in (False, True):
            system, tx, current = self.schedule_case()
            tx.update(phase='held', legacy=False, intent={}, attempt={}, state='/plan',
                      targets={driver:dict(version='2', arch='all')}, configured=[driver])
            saved = enrollment.json_bytes(tx)

            def checkpoint(path, data):
                nonlocal saved
                if path == recovery.PACKAGE_APPLIED:
                    return
                self.assertEqual(path, enrollment.RESUME_RECORD)
                self.assertIn('resumeSchedule', json.loads(data))
                if durable:
                    saved = data
                raise KeyboardInterrupt()

            with self.subTest(durable=durable), contextlib.ExitStack() as stack:
                def stub(module, name, **kwargs):
                    return stack.enter_context(patch.object(module, name, **kwargs))
                stub(enrollment, 'write', side_effect=checkpoint)
                stub(enrollment, 'driver_runtime', return_value=(recovery, system))
                stub(enrollment, 'run', return_value='install ok installed 2 all')
                stub(enrollment, 'contents', return_value=b'{}')
                for name in ('verify_enrollment', 'require_active_driver_policy', 'application_ownership',
                             'verify_held_attempt', 'rp1_selection', 'sync', 'clean_retired'):
                    stub(enrollment, name)
                retired = stub(enrollment.os, 'rename')
                stub(recovery, 'takeover_phase', return_value='complete')
                stub(recovery, 'finish_package')
                verify = stub(recovery, 'verify_completed_route')
                submit = stub(subprocess, 'run')
                with self.assertRaises(KeyboardInterrupt):
                    enrollment.finish_schedule(recovery, system, tx)
                self.assertEqual('resumeSchedule' in json.loads(saved), durable)
                verify.reset_mock()
                with contextlib.redirect_stderr(io.StringIO()) as messages:
                    enrollment.driver_finish(json.loads(saved))
                self.assertIn('already attempted' if durable else 'handback interrupted', messages.getvalue())
                self.assertEqual(verify.call_count, int(not durable))
                submit.assert_not_called()
                retired.assert_called_once_with(enrollment.RESUME, enrollment.RETIRED)
                self.assertFalse(current['effective'])

    def test_joint_hold_precedes_provider_release(self):
        targets = {enrollment.CORE: {}, enrollment.DRIVER: {}}
        with patch.object(enrollment.subprocess, 'run') as query:
            query.return_value.returncode = 0
            query.return_value.stdout = 'hold'
            with self.assertRaisesRegex(ValueError, 'administrator hold'):
                enrollment.driver_before({}, targets, [], None)
            query.return_value.returncode = 2
            query.return_value.stdout = ''
            with self.assertRaisesRegex(ValueError, 'cannot verify package selection'):
                enrollment.check_joint_holds(targets)

    def test_joint_policy_denial_precedes_service_changes(self):
        tx = dict(active=list(enrollment.UNITS))
        for action in ('start', 'stop'):
            with self.subTest(action=action), patch.multiple(
                    enrollment, verify_joint_packages=lambda tx: None,
                    service_permitted=lambda u, a: (u, a) != (tx['active'][-1], action)), \
                    patch.object(enrollment.subprocess, 'run') as run:
                with self.assertRaisesRegex(ValueError, "service "+action+' denied'):
                    if action == 'stop':
                        enrollment.require_joint_policy(tx, stopping=True)
                    else:
                        enrollment.finish_joint_services(tx)
                run.assert_not_called()

    def test_joint_proxy_reload_failure_keeps_custody_before_web_start(self):
        with tempfile.TemporaryDirectory() as directory:
            pending = Path(directory)/'pending'
            pending.write_text('{}')
            tx = dict(targets={enrollment.WEB: {}}, active=[enrollment.UNITS[2]])
            with patch.multiple(enrollment, PENDING=pending, contents=Path.read_bytes,
                                verify_joint_packages=lambda tx: None,
                                service_permitted=lambda *_: True, joint_marker=lambda tx: {}, write=lambda *args: None), \
                 patch.object(enrollment.subprocess, 'run') as run, \
                 patch.object(enrollment, 'reload_apache', side_effect=OSError('reload failed')):
                with self.assertRaisesRegex(OSError, 'reload failed'):
                    enrollment.finish_joint_services(tx)
                self.assertTrue(pending.is_file())
                run.assert_called_once_with(['systemctl', 'daemon-reload'], check=True)

    def test_joint_handback_rechecks_archive_and_fence_before_service_start(self):
        driver = enrollment.DRIVER
        item = dict(version='1', arch='all', sha='a'*64)
        intent = dict(state='/plan', digest='b'*64)
        attempt = dict(digest=intent['digest'], archiveSha256=item['sha'], id='current')
        tx = dict(phase='held', legacy=False, intent=intent, attempt=attempt, state='/plan',
                  targets={driver:item, 'wsprrypi':item}, configured=[driver,'wsprrypi'])
        coordinator = SimpleNamespace(PACKAGE_INTENT=Path('/intent'), PACKAGE_ATTEMPT=Path('/attempt'),
                                      PACKAGE_SEEN=Path('/seen'), takeover_phase=lambda:'package')
        records = {enrollment.CONFIG:{}, coordinator.PACKAGE_INTENT:intent,
                   coordinator.PACKAGE_ATTEMPT:attempt, coordinator.PACKAGE_SEEN:attempt}
        with contextlib.ExitStack() as stack:
            def stub(name, **kwargs):
                return stack.enter_context(patch.object(enrollment,name,**kwargs))
            stub('run',return_value='install ok installed 1 all')
            stub('contents',side_effect=lambda path: enrollment.json_bytes(records[path]))
            stub('driver_runtime',return_value=(coordinator,None))
            for name in ('verify_enrollment', 'require_active_driver_policy', 'application_ownership'):
                stub(name)
            start = stub('finish_joint_services')
            stack.enter_context(patch.object(Path,'exists',return_value=False))
            for key in (coordinator.PACKAGE_INTENT, coordinator.PACKAGE_ATTEMPT, coordinator.PACKAGE_SEEN):
                with patch.dict(records,{key:{}}), self.assertRaises(ValueError):
                    enrollment.driver_finish(tx)
            with (patch.object(enrollment, 'run', side_effect=['install ok installed 1 all', 'install ok installed 0 all']),
                  self.assertRaisesRegex(ValueError, 'configured application differs')):
                enrollment.driver_finish(tx)
            with self.assertRaisesRegex(ValueError,'lost service fence'):
                enrollment.driver_finish(tx)
            start.assert_not_called()

    def test_split_package_status_cuts_keep_custody_until_both_configure(self):
        driver = enrollment.DRIVER
        # Keep the original monolithic predecessor case and exercise both
        # packaged profiles with the provider first and last at each stage.
        for station in (('wsprrypi',), (enrollment.CORE,),
                        (enrollment.CORE, enrollment.WEB, 'wsprrypi')):
            targets = {name: dict(version='2', arch='all' if name in (driver, enrollment.WEB)
                                  or (name == 'wsprrypi' and enrollment.CORE in station) else 'arm64')
                       for name in (*station, driver)}
            self.check_status_cuts(targets, ((*station, driver), (driver, *station)))

    def check_status_cuts(self, targets, orders):
        for unpack in orders:
            for configure in orders:
                tx = dict(driver=True, phase='held', targets=targets, unpacked=[], configured=[])
                def checkpoint(path, data):
                    self.assertEqual(path, enrollment.RESUME_RECORD)
                    tx.update(json.loads(data))
                with (self.subTest(unpack=unpack, configure=configure),
                      patch.object(Path, 'exists', return_value=True),
                      patch.object(enrollment, 'lock', side_effect=contextlib.nullcontext),
                      patch.object(enrollment, 'driver_record', return_value=tx),
                      patch.object(enrollment, 'contents', side_effect=lambda _: enrollment.json_bytes(tx)),
                      patch.object(enrollment, 'write', side_effect=checkpoint),
                      patch.object(enrollment, 'run', return_value='install ok unpacked 2 all'),
                      patch.object(subprocess, 'run') as query,
                      patch.object(enrollment, 'driver_runtime') as runtime):
                    def native(args, **kwargs):
                        name = args[-1]
                        state = 'unpacked' if name in tx['unpacked'] else 'installed'
                        version = '2' if state == 'unpacked' else '1'
                        return SimpleNamespace(returncode=0, stdout=f"install ok {state} {version} {targets[name]['arch']}")
                    query.side_effect = native
                    for action, status, order, key in [('upgrade','unpacked',unpack,'unpacked'),
                                                       ('configure','installed',configure,'configured')]:
                        for index, name in enumerate(order):
                            start = f'processing: {action}: {name}'
                            end = f'status: {name}: {status}'
                            # A new logger cannot inherit the previous process's in-flight event.
                            enrollment.progress([start])
                            enrollment.progress([end])
                            self.assertEqual(tx[key], list(order[:index]))
                            enrollment.driver_finish(copy.deepcopy(tx))
                            runtime.assert_not_called()
                            for _ in range(2):
                                enrollment.progress([start, end])
                                self.assertEqual(tx[key], list(order[:index+1]))
                    self.assertEqual(set(tx['configured']), set(targets))

    def test_preinst_rollback_does_not_witness_successor_unpack(self):
        app, driver = 'wsprrypi', enrollment.DRIVER
        for outcome in ('half-installed', 'installed', 'not-installed', 'unpacked'):
            tx = dict(driver=True, phase='held', targets={app:{}, driver:{}}, unpacked=[driver], configured=[])
            with (self.subTest(outcome=outcome), patch.object(Path, 'exists', return_value=True),
                  patch.object(enrollment, 'lock', side_effect=contextlib.nullcontext),
                  patch.object(enrollment, 'driver_record', return_value=tx),
                  patch.object(enrollment, 'contents', side_effect=lambda _: enrollment.json_bytes(tx)),
                  patch.object(enrollment, 'write', side_effect=lambda path, data: tx.update(json.loads(data)))):
                enrollment.progress(['processing: upgrade: wsprrypi:arm64',
                                     'status: wsprrypi:arm64: unpacked',
                                     'status: wsprrypi:arm64: ' + outcome,
                                     'processing: configure: wsprrypi:arm64',
                                     'status: wsprrypi:arm64: installed'])
                self.assertEqual(tx['unpacked'], [driver, app] if outcome == 'unpacked' else [driver])
                self.assertEqual(tx['configured'], [app] if outcome == 'unpacked' else [])

    def test_interrupted_status_logger_requires_matching_native_package(self):
        app, driver = 'wsprrypi', enrollment.DRIVER
        targets = {app:dict(version='2', arch='arm64'), driver:dict(version='2', arch='all')}
        for native in ('installed 1 arm64', 'unpacked 2 armhf', 'half-configured 2 arm64', 'unpacked 2 arm64'):
            tx = dict(phase='held', targets=targets, unpacked=[driver, app], configured=[driver])
            with (self.subTest(native=native), patch.object(enrollment,'run',return_value='install ok installed 2 all'),
                  patch.object(subprocess,'run',return_value=SimpleNamespace(returncode=0, stdout='install ok '+native)),
                  patch.object(enrollment,'write') as write):
                enrollment.driver_finish(tx)
                self.assertEqual(app in tx['unpacked'], native.endswith('2 arm64'))
                self.assertEqual(write.call_count, int(app not in tx['unpacked']))
                self.assertEqual(tx['configured'], [driver])

    def test_application_migration_requires_current_installer_and_unedited_schedule(self):
        for fault in ('success', 'lost-response', 'stop', 'route', 'boot', 'receipt', 'settings',
                      'ticket', 'masked', 'other-package', 'process', 'foreign', 'replay'):
            system, tx, current = self.schedule_case()
            current.update(tx.pop('suspended'))
            del tx['driver'], tx['restoring']
            settings = dict(system.configuration())
            provider = dict(route=settings['route'], settings=settings, receipt='b'*64, policy='preserve')
            tx.update(applicationMigration=True, predecessor={'script':'digest'}, targets={'wsprrypi':{}},
                      installer_provider=dict(provider, settings=dict(settings, transmit=True)))
            if fault == 'stop': current['suppressedFrom'] = None
            if fault == 'route': current['route'] = 'gpio20'
            if fault == 'boot': tx['station']['boot'] = 'different'
            if fault == 'receipt': provider['receipt'] = 'c'*64
            if fault == 'masked': system.service_state['UnitFileState'] = 'masked'
            if fault == 'other-package': tx['targets']['other'] = {}
            if fault == 'foreign': current['station'] = 'f'*32
            if fault == 'replay': tx['resumeSchedule'] = {}
            def observe():
                value = current.copy()
                if fault == 'settings': current['settings'] = '13'
                if fault == 'process': current['process'] = 'e'*32
                return value
            system.scheduling_intent = observe
            with (self.subTest(fault=fault), patch.object(recovery, 'takeover_phase',
                  return_value='complete' if fault == 'ticket' else None),
                  patch.object(enrollment, 'installer_provider_state', return_value=provider),
                  patch.object(enrollment, 'write'), patch.object(subprocess, 'run') as submit,
                  contextlib.redirect_stderr(io.StringIO()) as messages):
                def commit(*args, **kwargs):
                    if fault == 'lost-response':
                        raise subprocess.TimeoutExpired('resume', 15)
                    current.update(effective=True, transmit=True, generation='9', suppressedFrom=None)
                    return submit.return_value
                submit.side_effect = commit
                submit.return_value.stdout = b'{"scheduled":true}'
                enrollment.finish_schedule(recovery, system, tx)
                if 'resumeSchedule' in tx:
                    enrollment.finish_schedule(recovery, system, tx)
                self.assertEqual(submit.call_count, int(fault in ('success','lost-response')))
                self.assertEqual('Scheduling resumed' in messages.getvalue(), fault == 'success')

    def test_installer_provider_requires_consistent_idle_custody(self):
        system = System()
        system.record.update(client='WsprryPi/WsprryPi', owner='RP1-GPCLK-DKMS', channel='release',
                             repository=enrollment.DRIVER_REPOSITORY, tag='v2.0.0', sourceCommit='a'*40,
                             manifest=dict(debianVersion='2.0.0-1', productVersion='2.0.0',
                                           repository=enrollment.DRIVER_REPOSITORY,
                                           sourceCommit='a'*40, releaseTag='v2.0.0'))
        system.active, system.state = 'gpio4', 'exact_ready'
        verify = enrollment.installer_provider_state
        with (patch.object(enrollment, 'driver_runtime', return_value=(recovery, system)),
              patch.object(enrollment.os.path, 'lexists', return_value=False) as exists,
              patch.object(enrollment, 'file_digest', return_value='b'*64),
              patch.object(enrollment, 'run', return_value='install ok installed 2.0.0-1') as query):
            self.assertEqual(verify('preserve')['route'], 'gpio4')
            with patch.dict(system.config, transmit=True):
                self.assertEqual(verify('preserve', scheduled=True)['route'], 'gpio4')
                with patch.object(system, 'active', None), self.assertRaises(ValueError):
                    verify('preserve', scheduled=True)
                with patch.object(system, 'record', None), self.assertRaises(ValueError):
                    verify('disabled', scheduled=True)
                with patch.dict(system.config, backend='si5351'), self.assertRaises(ValueError):
                    verify('preserve', scheduled=True)
            with self.assertRaises(ValueError):
                verify('preserve', scheduled=True)
            with self.assertRaises(ValueError):
                verify('disabled')
            for target, key, value in ((system.record,'client','other'), (system.config,'transmit',True),
                                       (system.record,'repository','other'), (system.record,'channel','development'),
                                       (system.record['manifest'],'sourceCommit','b'*40),
                                       (system.record['manifest'],'debianVersion','1.1.2-1'),
                                       (system.config,'route','gpio20'), (system.config,'backend','si5351')):
                with patch.dict(target, {key:value}), self.assertRaises(ValueError):
                    verify('preserve')
            for field, key, value in [('safety','lease',True), ('routes','persisted','gpio20')]:
                observation = system.call('inspect')
                observation[field][key] = value
                with patch.object(system,'call',return_value=observation), self.assertRaises(ValueError):
                    verify('preserve')
            system.active, system.state = None, 'neutral_ready'
            self.assertIsNone(verify('preserve')['route'])
            query.return_value = 'install ok installed 2.0.1-1'
            with self.assertRaises(ValueError):
                verify('preserve')
            system.record = None
            with self.assertRaises(ValueError):
                verify('preserve')
            self.assertEqual(verify('disabled')['settings'], system.config)
            for path in (recovery.BINDING, recovery.OWNERSHIP, recovery.HOLD, recovery.PACKAGE_INTENT,
                         Path('/var/lib/rp1-gpclk-dkms/apt-handoff.json')):
                exists.side_effect = lambda candidate: candidate == path
                with self.assertRaises(ValueError):
                    verify('disabled')

    def test_joint_custody_between_installer_retirement_and_package_unpack(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules):
            root = Path(tmp)
            runtime = root/'legacy'
            runtime.mkdir()
            companion = runtime/'route_application.py'
            companion.write_bytes(b'reviewed = True\n')
            coordinator = root/'rp1_coordinator.py'
            coordinator.write_text('import route_application as companion\nclass Linux: pass\n')
            manifest = {str(companion): digest_bytes(companion.read_bytes())}
            config = dict(predecessor=manifest, files={str(coordinator): 'verified'})
            tx = dict(predecessor=manifest)
            with (patch.object(enrollment, 'ROOT', root),
                  patch.object(enrollment, 'RUNTIME', runtime),
                  patch.object(enrollment, 'COORDINATOR', coordinator),
                  patch.object(enrollment, 'verify_file'),
                  patch.object(enrollment, 'driver_runtime', side_effect=AssertionError)):
                retired = enrollment.retained(companion)
                for phase in ('retiring', 'held'):
                    if phase == 'held':
                        companion.rename(retired)
                    for name in ('rp1_coordinator', 'route_application'):
                        sys.modules.pop(name, None)
                    worker, system = enrollment.joint_custody_runtime(config, tx)
                    self.assertTrue(worker.companion.reviewed)
                    self.assertIsInstance(system, worker.Linux)
                companion.write_bytes(retired.read_bytes())
                with self.assertRaisesRegex(ValueError, 'conflicting'):
                    enrollment.joint_custody_runtime(config, tx)
                companion.unlink()
                retired.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError, 'differs'):
                    enrollment.joint_custody_runtime(config, tx)

    def test_joint_retirement_rechecks_fence_before_moving_fragments(self):
        targets = {enrollment.DRIVER: {}, 'wsprrypi': {}}
        config = dict(predecessor={'path':'digest'}, rp1='preserve', suite='trixie', arch='arm64')
        tx = dict(phase='retiring', targets=targets, legacy=True, predecessor=config['predecessor'],
                  state='private', intent={'digest':'expected'})
        with (patch.object(enrollment,'takeover_complete',return_value=False),
              patch.object(enrollment,'suite_arch',return_value=('trixie','arm64')),
              patch.object(enrollment.os.path,'lexists',return_value=False),
              patch.dict(enrollment.os.environ, SYSTEMD_OFFLINE='0'),
              patch.object(enrollment,'joint_custody_runtime',return_value=(recovery,System())),
              patch.object(enrollment,'verify_held_attempt'),
              patch.object(enrollment,'contents',side_effect=lambda path: enrollment.json_bytes(
                  dict(driverState='private') if path == enrollment.PENDING else tx['intent'])),
              patch.object(enrollment,'unit_state',return_value=False) as running,
              patch.object(recovery,'takeover_phase',return_value='selection') as phase,
              patch.object(enrollment,'retire_predecessor') as retire,
              patch.object(enrollment,'resume_joint') as resume):
            for state, active, count in [('selection',False,2), ('package',True,2), ('package',False,3)]:
                phase.return_value, running.return_value = state, active
                with self.assertRaises(ValueError):
                    enrollment.driver_before(config, targets, ['archive']*count, tx)
            retire.assert_not_called()
            resume.assert_not_called()
            enrollment.driver_before(config, targets, ['archive']*2, tx)
            retire.assert_called_once_with(config['predecessor'])
            self.assertEqual(tx['phase'], 'held')
            resume.assert_called_once()

    def test_retiring_restarts_from_each_prefix_and_refuses_replacement(self):
        for count in range(len(enrollment.PREDECESSOR)+1):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as work:
                paths = [Path(work)/p.name for p in enrollment.PREDECESSOR]
                for path in paths:
                    path.write_text(path.name)
                manifest = {str(p):enrollment.file_digest(p) for p in paths}
                for path in paths[:count]:
                    path.rename(enrollment.retained(path))
                with (patch.object(enrollment,'PREDECESSOR',paths),
                      patch.object(enrollment,'verify_file'), patch.object(enrollment,'sync'),
                      patch.object(enrollment.subprocess,'run') as reload,
                      patch.object(enrollment,'write') as write):
                    if count:
                        old = enrollment.retained(paths[0])
                        old.write_text('replacement')
                        with self.assertRaises(ValueError):
                            enrollment.retire_predecessor(manifest)
                        self.assertEqual(old.read_text(), 'replacement')
                        reload.assert_not_called()
                        old.write_text(paths[0].name)
                    enrollment.retire_predecessor(manifest)
                    reload.assert_called_once_with(['systemctl','daemon-reload'],check=True)
                    for path in paths:
                        self.assertFalse(path.exists())
                        self.assertEqual(enrollment.retained(path).read_text(), path.name)
                    enrollment.complete_migration(dict(predecessor=manifest))
                    write.assert_called_once_with(enrollment.ROOT/'rp1-application-takeover.json',
                                                  enrollment.json_bytes(manifest))
                    self.assertFalse(list(Path(work).iterdir()))

    def test_driver_retry_preserves_admitted_attempt(self):
        driver = enrollment.DRIVER
        targets = {driver: dict(sha='a'*64, version='2.0.3-1', arch='all')}
        intent = dict(state='/plan', digest='b'*64)
        attempt = dict(digest=intent['digest'], archiveSha256='a'*64, nonce='first')
        tx = dict(phase='held', driver=True, legacy=False, state='/plan', attempt=attempt,
                  intent=intent, targets=targets, configured=[], unpacked=[driver])
        records = {recovery.PACKAGE_INTENT:intent, recovery.PACKAGE_SEEN:attempt,
                   recovery.PACKAGE_ATTEMPT:attempt, enrollment.CONFIG:{}}
        config = dict(files={str(enrollment.COORDINATOR):''})
        with contextlib.ExitStack() as stack:
            def stub(module, name, **kwargs):
                return stack.enter_context(patch.object(module, name, **kwargs))
            for name in ('application_ownership', 'clean_retired', 'finish_driver_draft',
                         'require_active_driver_policy', 'verify_enrollment'):
                stub(enrollment, name)
            stub(enrollment, 'driver_runtime', return_value=(recovery, System()))
            stub(enrollment, 'driver_record', return_value=tx)
            stub(Path, 'exists', return_value=True)
            stub(enrollment, 'lock', side_effect=contextlib.nullcontext)
            stub(enrollment, 'contents', side_effect=lambda p: enrollment.json_bytes(records[p]))
            stub(enrollment, 'candidates', return_value=targets)
            stub(enrollment, 'file_digest', return_value='a'*64)
            stub(recovery, 'takeover_phase', return_value='package')
            prepare = stub(recovery, 'prepare_package', return_value=(intent, ('/archive', 'a'*64)))
            begin = stub(recovery, 'begin_attempt')
            archives = stub(recovery, 'package_archives')
            write = stub(enrollment, 'write')
            stack.enter_context(patch.dict(enrollment.os.environ, DPKG_HOOK_ACTION='configure'))
            def retry():
                enrollment.driver_before(config, targets, ['/archive'], copy.deepcopy(tx))
            for path in records.keys() - {enrollment.CONFIG}:
                with self.subTest(path=path), patch.dict(records, {path:{}}):
                    with self.assertRaises(ValueError):
                        retry()
                    with self.assertRaises(ValueError):
                        enrollment.dpkg_before()
            prepare.assert_not_called()
            prepare.side_effect = KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):
                retry()
            write.assert_not_called()
            prepare.side_effect = None
            retry()
            begin.assert_not_called()
            archives.assert_called_once()
            write.assert_called_once_with(enrollment.RESUME_RECORD,
                                          enrollment.json_bytes(dict(tx, unpacked=[])))

    def test_joint_recovery_authenticates_remaining_archives(self):
        driver, app = enrollment.DRIVER, 'wsprrypi'
        targets = {driver: dict(sha='a'*64), app: dict(sha='b'*64)}
        tx = dict(state='/plan', targets=targets, intent={'digest':'x'}, unpacked=[driver], configured=[driver])
        coordinator = SimpleNamespace(takeover_phase=lambda: 'package', PACKAGE_INTENT=Path('/intent'))
        with (patch.object(enrollment, 'joint_fence'), patch.object(enrollment, 'verify_held_attempt'),
              patch.object(enrollment, 'contents', return_value=enrollment.json_bytes(tx['intent'])),
              patch.object(enrollment, 'write') as save):
            for subset in ({driver:targets[driver]}, {app:dict(sha='changed')}, {'other':{}}):
                with self.assertRaises(ValueError):
                    enrollment.resume_joint(coordinator, tx, subset)
            save.assert_not_called()
            enrollment.resume_joint(coordinator, tx, {app:targets[app]})
            self.assertEqual(tx['configured'], [driver])
            enrollment.resume_joint(coordinator, tx, targets)
            self.assertEqual((tx['configured'],tx['unpacked']), ([],[]))


    def test_fresh_grant_requires_current_route_acknowledgement(self):
        # D03/D10. A restarted service can have the same configuration and
        # revisions while the provider still reports its predecessor.
        for fault in ('none', 'missing', 'old-pid', 'wrong-route', 'changed-pid', 'not-ready'):
            system, tx, current = self.schedule_case()
            recovery.restore_installation(system)
            original = system.call
            def inspect(*args):
                value = original(*args)
                state = value['manager']['query']['state']
                if fault == 'missing':
                    state['application'] = None
                elif fault == 'old-pid':
                    state['application']['ready']['pid'] = 122
                elif fault == 'wrong-route':
                    state['application']['ready']['route'] = 'gpio20'
                elif fault == 'changed-pid':
                    system.service_pid = lambda: 124
                elif fault == 'not-ready':
                    state['application']['phase'] = 'starting'
                return value
            system.call = inspect
            with (self.subTest(fault=fault), patch.object(recovery, 'takeover_phase', return_value='complete'),
                  patch.object(enrollment, 'rp1_selection'), patch.object(enrollment, 'write') as write,
                  patch.object(subprocess, 'run') as submit, contextlib.redirect_stderr(io.StringIO())):
                submit.side_effect = subprocess.TimeoutExpired('resume', 15)
                enrollment.finish_schedule(recovery, system, tx)
                self.assertEqual(submit.call_count, int(fault == 'none'))
                self.assertEqual(write.call_count, submit.call_count)

    def test_completed_driver_proof_is_bound_to_boot_route_and_provider(self):
        s = System('gpio20')
        s.state, s.active = 'exact_ready', 'gpio20'
        recovery.restore_installation(s)
        with patch.object(recovery, 'takeover_phase', return_value='complete'):
            recovery.verify_completed_route(s, 'gpio20')
            for key in ('route', 'bootId', 'bindingSha256', 'activationPlanSha256', 'phase'):
                with self.subTest(key=key), patch.dict(s.saved, {key: 'changed'}):
                    with self.assertRaises(recovery.installer.ContractError):
                        recovery.verify_completed_route(s, 'gpio20')
            s.config['transmit'] = True
            with self.assertRaises(recovery.installer.ContractError):
                recovery.verify_completed_route(s, 'gpio20')

    def test_native_completion_transfers_route_failure_without_replay(self):
        s = System()
        station = dict(route='gpio4', service=s.service(), transmit=True)
        tx = dict(station=station)
        writes = []
        def record(path, data, mode=0o600):
            writes.append((path, data, mode))
        with patch.object(enrollment, 'write', side_effect=record), patch.object(
                recovery, 'takeover_phase', return_value='selection') as phase, patch.object(
                recovery, 'restore_driver_locked', side_effect=recovery.installer.ContractError('private failure')) as restore, contextlib.redirect_stderr(io.StringIO()) as output:
            for previous in ({}, {'station':dict(station, route=None)}, {'station':dict(station, service={'ActiveState':'inactive'})}):
                enrollment.finish_route(recovery, s, previous)
            restore.assert_not_called()
            self.assertFalse(writes)
            enrollment.finish_route(recovery, s, tx)
            enrollment.finish_route(recovery, s, tx)
            restore.assert_called_once_with(s, station)
            self.assertEqual(writes[0][0], enrollment.RESUME_RECORD)
            self.assertTrue(json.loads(writes[0][1])['restoring'])
            self.assertEqual(writes[1:], [(recovery.ROUTE_NOTICE, b'route-review\n', 0o644)]*2)
            self.assertNotIn('private failure', output.getvalue())
            self.assertIn('Transmission remains disabled', output.getvalue())
            with patch.object(enrollment, 'write', side_effect=OSError('private failure')):
                enrollment.finish_route(recovery, s, tx)
            self.assertIn('Could not publish', output.getvalue())
            self.assertNotIn('private failure', output.getvalue())
            restore.assert_called_once_with(s, station)
            phase.return_value = None
            with self.assertRaises(ValueError):
                enrollment.finish_route(recovery, s, dict(station=station))

    def test_driver_restoration_requires_attributable_live_selection(self):
        for fault in ('none', 'cleared', 'changed', 'masked', 'stopped', 'bootstrapping',
                      'enabled', 'stale-pid', 'foreign-binding', 'lost-hold'):
            with self.subTest(fault=fault), patch.object(recovery, 'takeover_phase', return_value='selection') as phase, patch.object(recovery, 'complete_selection') as done:
                s = System()
                s.verify_takeover_installation = lambda: None
                s.state, s.active = 'exact_ready', 'gpio4'
                if fault == 'cleared':
                    s.state, s.active = 'neutral_ready', None
                intent = recovery.capture_driver_intent(s, s.configuration())
                self.assertEqual(intent['route'], None if fault == 'cleared' else 'gpio4')
                s.state, s.active = 'neutral_ready', None
                if fault == 'changed': s.config['route'] = 'gpio20'
                if fault == 'enabled': s.config['transmit'] = True
                if fault == 'masked': s.service_state['UnitFileState'] = 'masked'
                if fault == 'stopped': s.service_state['ActiveState'] = 'inactive'
                if fault == 'bootstrapping': s.installation_editing_state = lambda: 'setup_required'
                if fault == 'stale-pid': s.service_pid = lambda: 999
                if fault == 'foreign-binding': s.record['runtime']['bindingSha256'] = 'f'*64
                if fault == 'lost-hold': phase.return_value = 'complete'
                if fault == 'none':
                    recovery.restore_driver_locked(s, intent)
                    done.assert_called_once_with()
                    self.assertFalse(s.configuration()['transmit'])
                else:
                    with self.assertRaises(recovery.installer.ContractError):
                        recovery.restore_driver_locked(s, intent)
                    done.assert_not_called()
                self.assertEqual(sum(op == 'route-ensure' for op, _ in s.calls), int(fault in ('none', 'stale-pid')))

    def test_output_changes_at_restore_are_not_overwritten_on_retry_or_reboot(self):
        for choice in ('clear', 'replace', 'external'):
            for boundary in ('planning', 'acknowledgement'):
                system, tx, _ = self.schedule_case()
                tx.pop('restoring')
                system.active, system.state = None, 'neutral_ready'
                original = system.call
                change = 'route-plan' if boundary == 'planning' else 'route-ensure'
                def intervene(operation, arguments=()):
                    result = original(operation, arguments)
                    if operation == change:
                        if choice == 'clear':
                            system.active, system.state = None, 'neutral_ready'
                            system.config['route'] = None
                        elif choice == 'replace':
                            system.config['route'] = 'gpio20'
                        else:
                            system.config['backend'] = 'si5351'
                    return result
                system.call = intervene
                with (self.subTest(choice=choice, boundary=boundary),
                      patch.object(recovery, 'takeover_phase', return_value='selection'),
                      patch.object(recovery, 'complete_selection') as complete,
                      patch.object(enrollment, 'write') as write,
                      patch.object(subprocess, 'run') as submit, contextlib.redirect_stderr(io.StringIO())):
                    enrollment.finish_route(recovery, system, tx)
                    selected = system.configuration()
                    self.assertNotEqual(selected, dict(backend='rp1-gpclk', route='gpio4', transmit=False))
                    for boot in (system.boot(), '00000000-0000-0000-0000-000000000003'):
                        system.current_boot = boot
                        enrollment.finish_route(recovery, system, tx)
                        enrollment.finish_schedule(recovery, system, tx)
                        self.assertEqual(system.configuration(), selected)
                    self.assertFalse(selected['transmit'])
                    self.assertEqual(sum(op == 'route-ensure' for op, _ in system.calls),
                                     int(boundary == 'acknowledgement'))
                    self.assertNotIn('resumeSchedule', tx)
                    self.assertTrue(write.called)
                    complete.assert_not_called()
                    submit.assert_not_called()

    def test_interrupted_handback_requires_same_idle_owner_and_selection(self):
        for fault in ('none', 'other', 'stale', 'restarted', 'binding', 'enabled', 'editing', 'late-edit'):
            station = System()
            station.active, station.state = 'gpio4', 'exact_ready'
            if fault == 'enabled':
                station.config['transmit'] = True
            if fault == 'editing':
                station.installation_editing_state = lambda: 'starting'
            if fault == 'late-edit':
                def change_route():
                    station.config['route'] = 'gpio20'
                    return 'ready'
                station.installation_editing_state = change_route
            if fault in ('stale', 'restarted'):
                pids = iter([124] if fault == 'stale' else [123, 124])
                station.service_pid = lambda: next(pids)
            route = 'gpio20' if fault == 'other' else 'gpio4'
            binding = 'b'*64 if fault == 'binding' else 'a'*64
            with (self.subTest(fault=fault), patch.object(recovery, 'takeover_phase', return_value='selection'),
                  patch.object(recovery, 'package_switch_available', return_value=True),
                  patch.object(recovery, 'complete_selection') as complete):
                if fault == 'none':
                    recovery.operator_switch(station, route, 'c'*64, binding, True)
                    complete.assert_called_once()
                    self.assertEqual(station.saved['phase'], 'complete')
                else:
                    with self.assertRaises(recovery.installer.ContractError):
                        recovery.operator_switch(station, route, 'c'*64, binding, True)
                    complete.assert_not_called()
                    self.assertIsNone(station.saved)
                self.assertTrue(all(op == 'inspect' for op, _ in station.calls))

    def test_clear_after_route_failure_keeps_neutral_custody(self):
        for fault in ('none', 'pending', 'changed', 'enabled', 'busy', 'ordinary', 'late-edit'):
            station = System()
            station.state = 'neutral_ready'
            if fault == 'changed':
                station.config['route'] = 'gpio20'
            if fault == 'enabled':
                station.config['transmit'] = True
            if fault == 'busy':
                station.active = 'gpio4'
            if fault == 'late-edit':
                inspect = station.call
                def change_route(*args):
                    result = inspect(*args)
                    station.config['route'] = 'gpio20'
                    return result
                station.call = change_route
            phase = 'complete' if fault == 'ordinary' else 'selection'
            with (self.subTest(fault=fault), patch.object(recovery, 'takeover_phase', return_value=phase),
                  patch.object(recovery, 'package_switch_available', return_value=fault != 'pending'),
                  patch.object(recovery, 'clear_route_notice') as clear,
                  patch.object(recovery, 'complete_selection') as complete,
                  patch.object(station, 'release_route', create=True) as release):
                if fault in ('ordinary', 'none'):
                    recovery.operator_remove(station, 'gpio4')
                else:
                    with self.assertRaises(recovery.installer.ContractError):
                        recovery.operator_remove(station, 'gpio4')
                self.assertEqual(clear.call_count, int(fault == 'none'))
                self.assertEqual(release.call_count, int(fault == 'ordinary'))
                complete.assert_not_called()

    def test_select_si5351_from_idle_without_applying_a_gpio_route(self):
        station = System()
        station.state = 'neutral_ready'
        with tempfile.TemporaryDirectory() as directory, contextlib.ExitStack() as stack:
            intent = Path(directory).resolve() / 'selection.json'
            stack.enter_context(patch.object(recovery, 'EXTERNAL_SELECTION', intent))
            gate = stack.enter_context(patch.object(recovery, 'package_switch_available', return_value=True))
            stack.enter_context(patch.object(recovery, 'takeover_phase', return_value='complete'))
            stack.enter_context(patch.object(station, 'installation_editing_state', return_value='output_recovery'))
            stack.enter_context(patch.object(recovery.companion, 'trusted', side_effect=lambda path: (path.read_bytes(), path.stat())))
            execute = stack.enter_context(patch.object(recovery.subprocess, 'run'))
            with self.assertRaises(recovery.installer.ContractError):
                recovery.select_external_output(station, 111)
            recovery.select_external_output(station, 123)
            self.assertEqual(execute.call_args.args[0], ['/usr/bin/systemctl', '--no-block', 'try-restart', 'wsprrypi.service'])
            self.assertEqual(station.config['backend'], 'rp1-gpclk')
            gate.return_value = False
            recovery.prepare(station)
            self.assertTrue(station.env)
            self.assertFalse(intent.exists())
            self.assertEqual(execute.call_count, 1)
            gate.return_value = True
            recovery.select_external_output(station, 123)
            def persist(args, **kwargs):
                self.assertEqual(args[-1], '--select-si5351')
                station.config['backend'] = 'si5351'
            execute.side_effect = persist
            recovery.prepare(station)
            self.assertFalse(intent.exists())
            self.assertEqual(station.config, {'backend':'si5351','transmit':False,'route':'gpio4'})
            self.assertTrue(station.env)
            self.assertTrue(all(op == 'inspect' for op, _ in station.calls))

    def test_package_helper_requires_matching_post_import_plan(self):
        installer = recovery.installer
        manifest = dict(repository=installer.REPOSITORY, productVersion='2.0.0', releaseTag='v2.0.0',
                        sourceCommit='a'*40, package={'sha256':'b'*64})
        plan = dict(providerRepository=installer.REPOSITORY, client='WsprryPi/WsprryPi',
                    resolved=dict(channel='release', commit='a'*40, tag='v2.0.0', manifest=manifest))
        state = Path('/fixture')
        with patch.object(recovery.companion, 'trusted', side_effect=lambda path:(installer.canonical(plan),None)), \
             patch.object(installer, 'validate_source', return_value='2.0.0') as validate, \
             patch.object(installer, 'invoke') as invoke:
            for field, bad in [('productVersion','1.1.2'), ('repository','other'), ('sourceCommit','c'*40)]:
                with patch.dict(manifest,{field:bad}), self.assertRaises(installer.ContractError):
                    recovery.package_provider('apt-check', state, digest_bytes(installer.canonical(plan)))
            validate.assert_not_called()
            invoke.assert_not_called()
            digest = digest_bytes(installer.canonical(plan))
            recovery.verify_package_candidate(state, digest, 'b'*64)
            recovery.package_provider('apt-check', state, digest)
            validate.assert_called_once_with(state/'provider-source','a'*40)
            invoke.assert_called_once()

    def test_package_takeover_requires_live_neutral_selection(self):
        station = System()
        station.state = 'neutral_ready'
        with patch.object(recovery, 'takeover_phase', return_value='selection'):
            recovery.verify_takeover_selection(station)
            for key, value in [('backend', 'si5351'), ('route', 'gpio17')]:
                with self.subTest(key=key), patch.dict(station.config, {key: value}):
                    with self.assertRaises(recovery.installer.ContractError):
                        recovery.verify_takeover_selection(station)
            observed = station.call('inspect')
            for key, value in [('owner', True), ('lease', True), ('endpointOpen', True), ('clock', 'active'),
                               ('gpio', 'active'), ('dma', 'active'), ('operationalReady', True)]:
                with self.subTest(key=key), patch.dict(observed['safety'], {key: value}), patch.object(station, 'call', return_value=observed):
                    with self.assertRaises(recovery.installer.ContractError):
                        recovery.verify_takeover_selection(station)
            for route, transmit in [('gpio4', False), (None, True)]:
                with self.subTest(route=route, transmit=transmit):
                    station.active = route
                    station.config['transmit'] = transmit
                    with self.assertRaises(recovery.installer.ContractError):
                        recovery.verify_takeover_selection(station)
        with patch.object(recovery, 'takeover_phase', return_value='complete'):
            station.config['transmit'] = False
            with self.assertRaises(recovery.installer.ContractError):
                recovery.verify_takeover_selection(station)

    def test_clean_install_waits_for_setup_without_selecting_a_route(self):
        system = System()
        system.state = 'neutral_ready'
        with patch.object(system, 'installation_editing_state', return_value='setup_required'):
            self.assertIn('initial transmitter setup', recovery.restore_installation(system))
            self.assertEqual(system.calls, [('inspect', ())])
            self.assertIsNone(system.saved)
            system.state = 'exact_ready'
            system.active = 'gpio4'
            with self.assertRaises(recovery.installer.ContractError):
                recovery.restore_installation(system)

    def test_first_save_restores_only_the_selected_idle_route(self):
        for route in ('gpio4', 'gpio20'):
            system = System(route)
            system.state = 'neutral_ready'
            recovery.restore_installation(system, setup_pid=123, setup_route=route)
            self.assertEqual([op for op, args in system.calls], ['inspect', 'route-plan', 'route-ensure', 'inspect'])
            self.assertEqual(system.saved['route'], route)
            self.assertFalse(system.config['transmit'])

    def test_first_save_refuses_changed_authority_before_route_ensure(self):
        for backend, transmit, route, pid, states in (
                ('si5351', False, 'gpio4', 123, ['starting']),
                ('rp1-gpclk', True, 'gpio4', 123, ['starting']),
                ('rp1-gpclk', False, 'gpio20', 123, ['starting']),
                ('rp1-gpclk', False, 'gpio4', 234, ['starting']),
                ('rp1-gpclk', False, 'gpio4', 123, ['setup_required']),
                ('rp1-gpclk', False, 'gpio4', 123, ['starting', 'storage_recovery'])):
            with self.subTest(backend=backend, transmit=transmit, route=route, pid=pid, states=states):
                system = System(route)
                system.state = 'neutral_ready'
                system.config.update(backend=backend, transmit=transmit)
                with patch.object(system, 'installation_editing_state', side_effect=states), self.assertRaises(recovery.installer.ContractError):
                    recovery.restore_installation(system, setup_pid=pid, setup_route='gpio4')
                self.assertNotIn('route-ensure', [op for op, args in system.calls])
                self.assertIsNone(system.saved)

    def test_fresh_setup_requires_confirmed_idle_provider(self):
        for field in ('outputEnabled', 'clock', 'gpio', 'dma', 'active', 'endpointOpen', 'operationalReady'):
            with self.subTest(field=field):
                system = System()
                system.state = 'neutral_ready'
                observation = system.call('inspect')
                if field == 'outputEnabled':
                    observation['manager']['query']['state'][field] = True
                elif field == 'active':
                    del observation['routes'][field]
                else:
                    observation['safety'][field] = 'unknown'
                with patch.object(system, 'installation_editing_state', return_value='setup_required'), \
                        patch.object(system, 'call', return_value=observation) as call, \
                        self.assertRaises(recovery.installer.ContractError):
                    recovery.restore_installation(system)
                call.assert_called_once_with('inspect')

    def test_takeover_waits_for_idle_startup_before_reading_route(self):
        system = recovery.Linux()
        observed = []
        def run(command, **kwargs):
            if command[0] == '/usr/bin/systemctl':
                observed.append('restart')
                return subprocess.CompletedProcess(command, 0)
            phase = 'starting' if len(observed) == 1 else 'ready'
            observed.append(phase)
            return subprocess.CompletedProcess(command, 0, json.dumps(dict(
                schema='advanced-settings/1', role='pi', editing=phase)))

        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(system, 'bootstrap_capable'))
            stack.enter_context(patch.object(system, 'service', return_value=dict(
                ActiveState='active', LoadState='loaded', UnitFileState='enabled')))
            stack.enter_context(patch.object(recovery.subprocess, 'run', side_effect=run))
            stack.enter_context(patch.object(recovery.time, 'sleep'))
            stack.enter_context(patch.object(system, 'backend', side_effect=lambda **kw: observed.append('route')))
            system.quiesce_for_takeover()
        self.assertEqual(observed, ['restart', 'starting', 'ready', 'route'])

    def test_setup_readback_waits_for_startup_and_refuses_other_holds(self):
        def readback(state, role='pi'):
            value = {'schema': 'advanced-settings/1', 'role': role, 'editing': state}
            return subprocess.CompletedProcess([], 0, json.dumps(value))

        system = recovery.Linux()
        with patch.object(recovery.subprocess, 'run', side_effect=[
                subprocess.CompletedProcess([], 3), readback('starting'), readback('setup_required')]), \
                patch.object(recovery.time, 'sleep'):
            self.assertEqual(system.installation_editing_state(), 'setup_required')
        for state in ('ready', 'output_recovery', 'configuration_recovery', 'storage_recovery', 'stopping'):
            with patch.object(recovery.subprocess, 'run', return_value=readback(state)):
                self.assertEqual(system.installation_editing_state(), state)
        for state, role in [('unknown', 'pi'),
                            ('setup_required', 'controller')]:
            with patch.object(recovery.subprocess, 'run', return_value=readback(state, role)), \
                    self.assertRaises(recovery.installer.ContractError):
                system.installation_editing_state()

    def test_setup_change_before_completion_is_refused(self):
        system = System()
        system.state = 'neutral_ready'
        with patch.object(system, 'installation_editing_state', side_effect=['setup_required', 'ready']), \
                self.assertRaisesRegex(recovery.installer.ContractError, 'state changed'):
            recovery.restore_installation(system)
        self.assertEqual(system.calls, [])
        self.assertIsNone(system.saved)

    def test_unknown_or_unavailable_setup_readback(self):
        system = recovery.Linux()
        for data in ('null', '[]', '{"schema":1,"schema":2}'):
            with patch.object(recovery.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, data)), \
                    self.assertRaises(recovery.installer.ContractError):
                system.installation_editing_state()
        with patch.object(recovery.time, 'monotonic', side_effect=[0, 1, 11]), \
                patch.object(recovery.time, 'sleep'), \
                patch.object(recovery.subprocess, 'run', return_value=subprocess.CompletedProcess([], 3)), \
                self.assertRaisesRegex(recovery.installer.ContractError, 'unavailable'):
            system.installation_editing_state()

    def setUp(self):
        scratch=tempfile.TemporaryDirectory();self.addCleanup(scratch.cleanup)
        checkpoint=patch.object(recovery,'CHECKPOINT',Path(scratch.name)/'checkpoint.json')
        checkpoint.start();self.addCleanup(checkpoint.stop)

    @contextlib.contextmanager
    def installed_ownership(self, repository, version):
        """Real ownership parsing and binding hashes with mapped trusted files."""
        installer = recovery.installer
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            ownership, binding_path, helper = (root/name for name in ('ownership.json', 'binding.json', 'provider.py'))
            helper.write_bytes(b'# offline bound helper\n')
            requirements=json.loads(installer.requirements_path().read_bytes())
            binding = {'uapiSha256':requirements['uapiSha256'],'sourceCommit': 'a'*40, 'productVersion': version,
                       'artifactSetSha256': 'b'*64, 'kernel': installer.platform.release(),
                       'files': {str(helper): digest_bytes(helper.read_bytes())}, 'externalFiles': {}}
            binding_path.write_bytes(installer.canonical(binding))
            record = {
                'schema': installer.RECORD_SCHEMA, 'repository': repository,
                'owner': 'RP1-GPCLK-DKMS', 'client':'WsprryPi/WsprryPi', 'channel': 'development',
                'installationMethod': 'upstream-development-rollback',
                'sourceCommit': 'a'*40, 'productVersion': version, 'sourceTree': 'c'*40,
                'uapiSha256': 'd'*64, 'versionSource': 'include/rp1_gpclk/version.h',
                'versionSourceSha256': 'e'*64, 'targetKernel': installer.platform.release(),
                'compatibilityIdentity': 'v'+version+'-rp1-development',
                'routeActivation': 'disabled', 'output': 'disabled', 'qualificationClaim': False,
                **{name: 'offline-evidence' for name in (
                    'upstreamEvidence', 'rollbackRecord', 'rollbackRecordSha256',
                    'rollbackEntrypoint', 'rollbackEntrypointSha256', 'installedModulePath',
                    'installedModuleSha256', 'decompressedModuleSha256')},
                'runtime': {
                    'readinessContract': installer.RUNTIME_READINESS_CONTRACT,
                    'bindingSha256': digest_bytes(binding_path.read_bytes()),
                    'artifactSetSha256': 'b'*64, 'sourceCommit': 'a'*40,
                    'productVersion': version, 'targetKernel': installer.platform.release(),
                    'compatibilityIdentities': {r: f'v{version}-rp1-{r}' for r in ('gpio4', 'gpio20')},
                    'deploymentPlanSha256': 'c'*64, 'activationPlanSha256': 'd'*64,
                    'activationRequestId': 'offline-request', 'controllerSession': 1,
                    'controllerGeneration': 0, 'state': 'neutral_ready', 'route': None,
                    'output': 'disabled',
                },
            }
            ownership.write_bytes(installer.canonical(record))
            ownership.chmod(0o600)
            def trusted(path):
                self.assertIn(path, (ownership, binding_path, helper))
                return path.read_bytes(), path.stat()
            requirements = json.loads(installer.requirements_path().read_bytes())
            metadata = {'schemaVersion':1,'contract':'rp1-gpclk-provider-identity-v1',
                        'repository':repository,'module':'rp1-gpclk-dkms','productVersion':version,
                        'debianVersion':version+'-1', 'interfaces':requirements['interfaces'],
                        'capabilities':requirements['capabilities'],'uapiSha256':requirements['uapiSha256'],
                        'compatibilityIdentities':{r:'v'+version+'-rp1-'+r for r in ('gpio4','gpio20')}}
            def public_call(entrypoint, operation, *arguments):
                if operation == 'identity':return {'providerIdentity':metadata}
                if operation == 'status':return {'receipt':json.loads(ownership.read_bytes()),
                                                'recordSha256':digest_bytes(ownership.read_bytes())}
                raise AssertionError('unexpected provider effect: '+operation)
            with patch.object(installer,'trusted',side_effect=lambda path:path.read_bytes()), \
                 patch.object(installer,'retained_facade',return_value=helper), \
                 patch.object(installer,'invoke',side_effect=public_call), \
                 patch.object(recovery, 'OWNERSHIP', ownership), \
                 patch.object(recovery, 'BINDING', binding_path), \
                 patch.object(recovery.companion, 'trusted', side_effect=trusted):
                yield record, ownership, binding_path, helper

    def test_owned_repository_drives_real_startup_validation_and_retries(self):
        installer = recovery.installer
        original = (installer.REPOSITORY, installer.REPOSITORY_URL, installer.REPOSITORY_URL)
        for repository, version in ((installer.REPOSITORY, '2.0.0'),(installer.REPOSITORY,'12.34.56-rc.2+build')):
            for route in ('gpio4', 'gpio20'):
                with self.subTest(repository=repository, route=route), \
                     self.installed_ownership(repository, version) as (record, path, unused, helper):
                    system = System(route)
                    binding_hash = record['runtime']['bindingSha256']
                    # Bind the existing public-plan fake to the real parsed ownership.
                    system.record = record
                    system.plan['bindingSha256'] = binding_hash
                    system.plan['rebootEvidence']['transactions']['transaction.json']['binding'] = binding_hash
                    system.plan_hash = digest(system.plan)
                    fake_call = system.call
                    def call(operation, arguments=()):
                        value = fake_call(operation, arguments)
                        if operation == 'inspect':
                            value['identities']['installedBinding']['sha256'] = binding_hash
                        if operation == 'route-plan':
                            plan = value['routePlan']
                            plan['bindingSha256'] = binding_hash
                            plan['planSha256'] = digest({k: v for k, v in plan.items() if k != 'planSha256'})
                        return value
                    original_bytes = path.read_bytes()
                    with patch.object(system, 'ownership', side_effect=recovery.Linux().ownership), \
                         patch.object(system, 'call', side_effect=call):
                        recovery.prepare(system)
                        self.assertTrue(system.env)
                        self.assertFalse(system.calls, 'startup preparation must not contact the provider')
                        self.assertEqual(recovery.reconcile(system), 'reconciled-idle')
                        calls = copy.deepcopy(system.calls)
                        self.assertEqual(recovery.reconcile(system), 'already-complete')
                        self.assertEqual(system.calls, calls)
                        self.assertEqual(system.active, route)
                        self.assertFalse(system.config['transmit'])
                        helper.write_bytes(b'changed')
                        with self.assertRaisesRegex(installer.ContractError, 'bound runtime file changed'):
                            recovery.reconcile(system)
                        self.assertEqual(system.calls, calls)
                    self.assertEqual(path.read_bytes(), original_bytes)
                    self.assertEqual((installer.REPOSITORY, installer.REPOSITORY_URL, installer.REPOSITORY_URL), original)
                    default_record, unused, reason = installer.load_ownership_record(path)
                    if repository == installer.REPOSITORY:
                        self.assertEqual(default_record, record)
                    else:
                        self.assertIsNone(default_record, 'startup must not change installer selection')
                        self.assertIn('repository differs', reason)

    def test_real_startup_rejects_unknown_authority_versions_and_binding_changes(self):
        installer = recovery.installer
        cases = [
            ('attacker/provider', '0.0.1', None),
            ('WsprryPi/RP1-DKMS', '1.0.1', None),
            ('WsprryPi/RP1-GPCLK-DKMS', '0.0.1', None),
            (installer.REPOSITORY, '2.0.0', 'productVersion'),
            (installer.REPOSITORY, '2.0.0', 'sourceCommit'),
            (installer.REPOSITORY, '2.0.0', 'artifactSetSha256'),
            (installer.REPOSITORY, '2.0.0', 'kernel'),
        ]
        for repository, version, changed in cases:
            with self.subTest(repository=repository, version=version, changed=changed), \
                 self.installed_ownership(repository, version) as (record, path, binding, unused):
                if changed:
                    value = json.loads(binding.read_bytes())
                    value[changed] = 'changed'
                    binding.write_bytes(installer.canonical(value))
                    record['runtime']['bindingSha256'] = digest_bytes(binding.read_bytes())
                    path.write_bytes(installer.canonical(record))
                system = System()
                original = path.read_bytes()
                with patch.object(system, 'ownership', side_effect=recovery.Linux().ownership):
                    recovery.prepare(system)
                    self.assertTrue(system.env)
                    with self.assertRaises(installer.ContractError): recovery.reconcile(system)
                    self.assertFalse(system.calls)
                    self.assertIsNone(system.saved)
                self.assertEqual(path.read_bytes(), original)

    def test_startup_refuses_changed_or_duplicate_ownership_before_provider_calls(self):
        installer = recovery.installer
        with self.installed_ownership(installer.REPOSITORY, '2.0.0') as (record, path, unused, helper):
            changed = copy.deepcopy(record)
            changed['sourceTree'] = 'f'*40
            with patch.object(installer, 'load_ownership_record', return_value=(changed, path.stat(), None)):
                with self.assertRaisesRegex(installer.ContractError, 'ownership changed'):
                    recovery.Linux().ownership()
            path.write_text(path.read_text()[:-1] + ',"repository":"attacker/provider"}')
            with self.assertRaisesRegex(installer.ContractError, 'duplicate JSON key'):
                recovery.Linux().ownership()

    def test_release_ownership_uses_the_same_repository_version_boundary(self):
        installer = recovery.installer
        for repository, version in ((installer.REPOSITORY, '2.0.0'),):
            with self.subTest(repository=repository), \
                 self.installed_ownership(repository, version) as (development, path, unused, helper):
                record = {name: development[name] for name in (
                    'schema', 'repository', 'owner', 'client', 'routeActivation', 'output',
                    'qualificationClaim', 'sourceCommit', 'runtime')}
                record.update(channel='release', installationMethod='debian-package',
                              tag='v'+version, manifest={'productVersion': version, 'repository': repository,
                              'sourceCommit': record['sourceCommit'], 'releaseTag':'v'+version}, moduleArtifacts=[])
                path.write_bytes(installer.canonical(record))
                self.assertEqual(recovery.Linux().ownership(), record)
                record['manifest']['productVersion'] = '2.0.2'
                record['tag'] = record['manifest']['releaseTag'] = 'v2.0.2'
                record['runtime']['productVersion'] = '2.0.2'
                record['runtime']['compatibilityIdentities'] = {
                    r: f'v2.0.2-rp1-{r}' for r in ('gpio4', 'gpio20')}
                path.write_bytes(installer.canonical(record))
                with self.assertRaisesRegex(installer.ContractError, 'runtime binding differs'):
                    recovery.Linux().ownership()

    def test_lock_contention_defers_workers_and_bounds_installer_wait(self):
        system = recovery.Linux()
        info = SimpleNamespace(st_mode=0o100600, st_uid=0, st_nlink=1)
        with patch.object(recovery.os, 'open', return_value=41), \
             patch.object(recovery.os, 'fstat', return_value=info), \
             patch.object(recovery.os, 'close') as close, \
             patch.object(recovery.fcntl, 'flock', side_effect=BlockingIOError), \
             patch.object(recovery.time, 'monotonic', side_effect=[0, 1, 0, 31]), \
             patch.object(recovery.time, 'sleep') as sleep:
            for wait in (False, True):
                with self.assertRaises(recovery.ReconciliationBusy):
                    with system.lock(wait=wait): self.fail('contended lock admitted')
            self.assertEqual(close.call_count, 2)
            sleep.assert_not_called()
        with patch.object(recovery.os, 'open', return_value=41), \
             patch.object(recovery.os, 'fstat', return_value=info), \
             patch.object(recovery.os, 'close') as close, \
             patch.object(recovery.fcntl, 'flock', side_effect=[BlockingIOError(), None]), \
             patch.object(recovery.time, 'monotonic', side_effect=[0, 1]), \
             patch.object(recovery.time, 'sleep') as sleep:
            with system.lock(wait=True): pass
            close.assert_called_once_with(41)
            sleep.assert_called_once_with(0.1)

    def test_retirement_lock_probe_never_creates_a_lock_and_refuses_busy_recovery(self):
        import install_runtime_reconcile as installation
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'worker.lock'
            with patch.object(recovery, 'LOCK', path):
                with installation.worker_lock(existing_only=True):
                    self.assertFalse(path.exists())
                path.touch(mode=0o600)
                metadata = SimpleNamespace(st_mode=0o100600, st_uid=0, st_nlink=1)
                with path.open('rb') as worker, patch.object(recovery.os, 'fstat', return_value=metadata):
                    recovery.fcntl.flock(worker, recovery.fcntl.LOCK_EX)
                    with self.assertRaisesRegex(ValueError, 'worker.lock'):
                        with installation.worker_lock(existing_only=True):
                            self.fail('retirement admitted while worker held lock')

    def test_installation_restores_both_configured_routes_and_retries(self):
        for route in ('gpio4', 'gpio20'):
            for boundary in (None, 'route-ensure', 'complete'):
                with self.subTest(route=route, boundary=boundary):
                    system = System(route)
                    system.state = 'neutral_ready'
                    system.interrupt = boundary
                    if boundary:
                        with self.assertRaises(KeyboardInterrupt):
                            recovery.restore_installation(system)
                    system.interrupt = None
                    self.assertIn('verified', recovery.restore_installation(system))
                    self.assertEqual(system.active, route)
                    self.assertFalse(system.config['transmit'])
                    self.assertEqual(system.saved['bindingSha256'], 'a'*64)
                    self.assertFalse(any(name.startswith('activation-') for name, _ in system.calls))
                    # A completed install checkpoint is never a bypass: retry
                    # must inspect provider state again, then use a fresh plan.
                    count = len(system.calls)
                    recovery.restore_installation(system)
                    self.assertGreater(len(system.calls), count)

    def test_upgrade_requires_ready_application_after_neutral_bootstrap(self):
        for final in ('ready', 'output_recovery', 'setup_required', 'storage_recovery', 'stopping'):
            with self.subTest(final=final):
                system = System()
                system.state = 'neutral_ready'
                with patch.object(system, 'installation_editing_state',
                                  side_effect=['output_recovery', final]):
                    if final == 'ready':
                        recovery.restore_installation(system)
                        self.assertEqual(system.saved['phase'], 'complete')
                    else:
                        with self.assertRaisesRegex(recovery.installer.ContractError, 'ready state'):
                            recovery.restore_installation(system)
                        self.assertIsNone(system.saved)
                self.assertEqual(system.active, 'gpio4')
                self.assertFalse(system.config['transmit'])

    def test_restoration_rejects_missing_replaced_or_unacknowledged_process(self):
        for pids in ([0], [124], [123, 124]):
            with self.subTest(pids=pids):
                system = System()
                system.state = 'neutral_ready'
                with patch.object(system, 'service_pid', side_effect=pids), self.assertRaises(
                        recovery.installer.ContractError):
                    recovery.restore_installation(system)
                self.assertIsNone(system.saved)

    def test_already_ready_route_accepts_stable_restarted_process(self):
        system = System()
        system.state = 'exact_ready'
        system.active = 'gpio4'
        with patch.object(system, 'service_pid', return_value=124):
            recovery.restore_installation(system)
        self.assertEqual(system.saved['phase'], 'complete')

    def test_fresh_restore_cannot_skip_acknowledgement(self):
        for fault in ('idempotent', 'missing', 'wrong-route', 'wrong-type'):
            with self.subTest(fault=fault):
                system = System()
                system.state = 'neutral_ready'
                call = system.call
                def changed(operation, arguments=()):
                    result = call(operation, arguments)
                    if operation == 'route-ensure' and fault == 'idempotent':
                        result['response']['status'] = 'idempotent-ready'
                    if operation == 'inspect' and system.active:
                        app = result['manager']['query']['state']['application']
                        if fault == 'missing':
                            del app['ready']
                        elif fault == 'wrong-route':
                            app['ready']['route'] = 'gpio20'
                        elif fault == 'wrong-type':
                            app['ready']['pid'] = 123.0
                    return result
                with patch.object(system, 'call', changed), self.assertRaises(recovery.installer.ContractError):
                    recovery.restore_installation(system)
                self.assertIsNone(system.saved)

    def test_installation_ignores_other_backends_without_provider_calls(self):
        for backend in ('gpio', 'si5351'):
            system = System()
            system.config['backend'] = backend
            system.record = None
            recovery.restore_installation(system)
            self.assertFalse(system.calls)
            self.assertIsNone(system.saved)

    def test_installation_rejects_unsafe_or_unproven_initial_state(self):
        changes = (
            lambda s: s.config.update(transmit=True),
            lambda s: s.config.update(route='gpio17'),
            lambda s: setattr(s, 'record', None),
            lambda s: setattr(s, 'state', 'conflict'),
            lambda s: setattr(s, 'state', 'recovery_required'),
            lambda s: setattr(s, 'state', 'activation_required'),
            lambda s: setattr(s, 'active', 'gpio20'),
            lambda s: setattr(s, 'saved', {'phase': 'pending'}),
            lambda s: s.service_state.update(ActiveState='inactive'),
            lambda s: s.service_state.update(UnitFileState='masked'),
            lambda s: s.record['runtime'].update(bindingSha256='c'*64),
        )
        for mutate in changes:
            system = System(); system.state = 'neutral_ready'; mutate(system)
            with self.subTest(mutate=mutate), self.assertRaises(recovery.installer.ContractError):
                recovery.restore_installation(system)
            self.assertFalse(any(name == 'route-ensure' for name, _ in system.calls))

    def test_installation_rejects_tampered_plans_and_concurrent_changes(self):
        changes = (
            lambda s, r: r['routePlan'].update(planSha256='0'*64),
            lambda s, r: r['routePlan'].update(bindingSha256='c'*64),
            lambda s, r: r['routePlan'].update(route='gpio20'),
            lambda s, r: s.config.update(route='gpio20'),
            lambda s, r: s.config.update(transmit=True),
            lambda s, r: s.record['runtime'].update(bindingSha256='c'*64),
            lambda s, r: s.service_state.update(ActiveState='inactive'),
            lambda s, r: setattr(s, 'current_boot', 'changed'),
        )
        for mutate in changes:
            system = System(); system.state = 'neutral_ready'
            call = system.call
            def changed(operation, arguments=()):
                result = call(operation, arguments)
                if operation == 'route-plan': mutate(system, result)
                return result
            with patch.object(system, 'call', changed), self.assertRaises(recovery.installer.ContractError):
                recovery.restore_installation(system)
            self.assertFalse(any(name == 'route-ensure' for name, _ in system.calls))

    def test_installation_requires_exact_final_evidence_and_idle_application(self):
        changes = (
            lambda s, r: r.update(result='neutral_ready'),
            lambda s, r: r['routes'].update(active='gpio20'),
            lambda s, r: r['routes'].pop('persisted'),
            lambda s, r: r['safety'].update(owner=True),
            lambda s, r: r['safety'].update(lease=True),
            lambda s, r: r['safety'].update(clock='unknown'),
            lambda s, r: r['safety'].update(operationalReady=False),
            lambda s, r: r['manager']['query']['state'].update(outputEnabled=True),
            lambda s, r: r['identities']['installedBinding'].update(sha256='c'*64),
            lambda s, r: s.config.update(transmit=True),
            lambda s, r: s.service_state.update(ActiveState='inactive'),
        )
        for mutate in changes:
            system = System(); system.state = 'neutral_ready'
            call = system.call
            def changed(operation, arguments=()):
                result = call(operation, arguments)
                if operation == 'inspect' and system.active: mutate(system, result)
                return result
            with patch.object(system, 'call', changed), self.assertRaises(recovery.installer.ContractError):
                recovery.restore_installation(system)
            self.assertIsNone(system.saved)

    def test_replaced_binding_does_not_reuse_terminal_reboot_checkpoint(self):
        system = System(); recovery.reconcile(system)
        system.saved['bindingSha256'] = 'e'*64
        system.state = 'neutral_ready'
        system.active = None
        self.assertEqual(recovery.reconcile(system), 'no-reboot-reconciliation')
        self.assertEqual(system.saved['bindingSha256'], 'e'*64, 'retain old evidence until success')
        recovery.restore_installation(system)
        self.assertEqual(system.active, 'gpio4')
        self.assertEqual(system.saved['bindingSha256'], 'a'*64)

    def test_normal_reboot_recovers_only_each_explicit_selected_route(self):
        for route in ('gpio4', 'gpio20'):
            with self.subTest(route=route):
                system = System(route)
                recovery.prepare(system)
                self.assertTrue(system.env)
                self.assertEqual(system.calls, [], 'ExecStartPre must never query the manager socket')
                self.assertEqual(recovery.reconcile(system), 'reconciled-idle')
                self.assertEqual(system.active, route)
                self.assertEqual(system.saved['phase'], 'complete')
                calls = copy.deepcopy(system.calls)
                self.assertEqual(recovery.reconcile(system), 'already-complete')
                self.assertEqual(system.calls, calls)
                self.assertFalse(system.config['transmit'])

    def test_neutral_reboot_and_completed_removal_do_not_select_a_route(self):
        for removed in (False, True):
            system = System(history=False)
            if removed:
                system.plan['rebootEvidence']['transactions']['transaction.json'] = {'phase': 'recovered-inhibited', 'target': 1}
                system.plan_hash = digest(system.plan)
            recovery.reconcile(system)
            self.assertIsNone(system.active)
            self.assertFalse(any(name.startswith('route-') for name, unused in system.calls))

    def test_blocked_history_reports_provider_refusal_without_planning(self):
        for state in ('recovery_required', 'conflict'):
            system = System()
            system.state = state
            with self.assertRaisesRegex(recovery.installer.ContractError,
                                        'provider refuses reboot activation: '+state):
                recovery.reconcile(system)
            self.assertEqual([name for name, unused in system.calls], ['inspect'])
            self.assertIsNone(system.saved)

    def test_saved_route_mismatch_stopped_masked_and_transmission_are_preserved(self):
        changes = (
            lambda s: s.config.update(route='gpio20'),
            lambda s: s.config.update(transmit=True),
            lambda s: s.service_state.update(ActiveState='inactive'),
            lambda s: s.service_state.update(LoadState='masked', UnitFileState='masked'),
            lambda s: s.record['runtime'].update(bindingSha256='c'*64),
            lambda s: setattr(s, 'plan_hash', '0'*64),
            lambda s: s.plan.update(version=2),
        )
        for mutate in changes:
            with self.subTest(mutate=mutate):
                system = System(); mutate(system)
                with self.assertRaises(recovery.installer.ContractError): recovery.reconcile(system)
                self.assertFalse(any(name.endswith('-ensure') for name, unused in system.calls))

    def test_each_worker_checkpoint_boundary_resumes_without_changing_route(self):
        for route in ('gpio4', 'gpio20'):
            for boundary in ('pending', 'activation-ensure', 'route-ensure', 'complete'):
                with self.subTest(route=route, boundary=boundary):
                    system = System(route); system.interrupt = boundary
                    with self.assertRaises(KeyboardInterrupt): recovery.reconcile(system)
                    recovery.prepare(system)
                    system.interrupt = None
                    recovery.reconcile(system)
                    self.assertEqual(system.active, route)
                    self.assertEqual(system.saved['phase'], 'complete')
                    self.assertFalse(system.config['transmit'])

    def test_checkpoint_never_adopts_new_boot_binding_route_or_failed_activation(self):
        changes = (
            lambda s: setattr(s, 'current_boot', '00000000-0000-0000-0000-000000000003'),
            lambda s: s.record['runtime'].update(bindingSha256='c'*64),
            lambda s: s.config.update(route='gpio20'),
            lambda s: setattr(s, 'state', 'recovery_required'),
        )
        for mutate in changes:
            with self.subTest(mutate=mutate):
                system = System(); system.interrupt = 'pending'
                with self.assertRaises(KeyboardInterrupt): recovery.reconcile(system)
                system.interrupt = None; system.calls.clear(); mutate(system)
                with self.assertRaises(recovery.installer.ContractError): recovery.reconcile(system)
                self.assertFalse(any(name.endswith('-ensure') for name, unused in system.calls))

    def test_exiting_daemon_only_defers_read_only_observation_to_auto_restart(self):
        command = [str(recovery.companion.BINARY), '--route-maintenance',
                   '--state-directory', str(recovery.companion.STATE)]
        for code, extra, substate, pid, deferred in (
                (2, [], 'auto-restart', 0, True), (2, [], 'running', 23, False),
                (2, [], 'auto-restart', 23, False), (2, [], 'failed', 0, False),
                (2, ['--configure-route', 'gpio4'], 'auto-restart', 0, False),
                (1, [], 'auto-restart', 0, False)):
            error = subprocess.CalledProcessError(code, command + extra)
            states = ['MainPID=23\nSubState=running'] + [f'MainPID={pid}\nSubState={substate}'] * 10
            with self.subTest(code=code, extra=extra, state=substate, pid=pid), patch.object(
                    subprocess, 'check_output', side_effect=states), patch.object(recovery.time, 'sleep'):
                self.assertEqual(recovery.startup_daemon_restarting(error), deferred)

    def test_post_start_rechecks_can_race_shutdown(self):
        command = [str(recovery.companion.BINARY), '--route-maintenance',
                   '--state-directory', str(recovery.companion.STATE)]
        for read in (0, 1):
            station = System()
            error = subprocess.CalledProcessError(2, command)
            with (patch.object(recovery, 'Linux', return_value=station),
                  patch.object(recovery.os, 'geteuid', return_value=0),
                  patch.object(recovery.sys, 'argv', ['runtime_reconcile.py', 'reconcile']),
                  patch.object(recovery, 'pre_rp1_board', return_value=False),
                  patch.object(station, 'backend', side_effect=['rp1-gpclk'] * read + [error]),
                  patch.object(subprocess, 'check_output', return_value='MainPID=0\nSubState=auto-restart'),
                  patch('sys.stdout', new_callable=io.StringIO) as output):
                recovery.main()
                self.assertIn('deferred', output.getvalue())
                self.assertFalse(station.calls)
                self.assertIsNone(station.saved)

    def test_return_to_pi4_skips_saved_rp1_route_before_provider_access(self):
        system = System()
        with patch.object(recovery, 'Linux', return_value=system), \
             patch.object(recovery.os, 'geteuid', return_value=0), \
             patch.object(recovery.sys, 'argv', ['runtime_reconcile.py', 'reconcile']), \
             patch.object(Path, 'read_bytes', return_value=b'raspberrypi,4-model-b\0brcm,bcm2711\0'), \
             patch.object(system, 'backend', side_effect=AssertionError('backend queried')), \
             patch.object(system, 'configuration', side_effect=AssertionError('route touched')), \
             patch('sys.stdout', new_callable=io.StringIO) as output:
            recovery.main()
            self.assertEqual(output.getvalue().strip(), 'not-applicable')
        self.assertFalse(system.calls)
        for raw in (b'brcm,bcm2712\0', b'brcm,bcm2711\0brcm,bcm2712\0', b'brcm,bcm2711', b''):
            with patch.object(Path, 'read_bytes', return_value=raw):
                self.assertFalse(recovery.pre_rp1_board())
        with patch.object(Path, 'read_bytes', side_effect=FileNotFoundError):
            self.assertFalse(recovery.pre_rp1_board())

    def test_alternate_backend_and_same_boot_neutral_do_not_select_route(self):
        system = System(); system.config['backend'] = 'si5351'
        self.assertEqual(recovery.reconcile(system), 'not-applicable')
        self.assertFalse(system.calls)
        system = System(); system.journal['plan']['bootId'] = system.boot()
        self.assertEqual(recovery.reconcile(system), 'no-reboot-reconciliation')
        self.assertFalse(any(name.endswith('-ensure') for name, unused in system.calls))

    def test_preparation_preserves_boot_policy_and_requires_no_socket(self):
        source = (Path(__file__).resolve().parents[2]/'src/config_handler.cpp').read_text()
        override = source.split('if (std::getenv("WSPRRYPI_ROUTE_RESTORE_IDLE") != nullptr ||', 1)[1].split('switch (config.enable_on_boot)', 1)[0]
        self.assertIn('WSPRRYPI_RP1_REBOOT_IDLE', override)
        self.assertIn('config.transmit = false', override)
        self.assertNotIn('config.enable_on_boot =', override)
        for old in (True, False):
            system = System(); system.config['transmit'] = old
            recovery.prepare(system)
            self.assertTrue(system.env)
            self.assertEqual(system.config['transmit'], old)
            self.assertFalse(system.calls)

    def test_initial_neutral_reinstall_bootstrap_is_bound_to_the_saved_route(self):
        for route in ('gpio4', 'gpio20'):
            for case in ('initial', 'changed', 'enabled', 'application', 'transaction', 'manager', 'binding',
                         'digest', 'other-boot', 'pending', 'post-reboot', 'missing', 'restoring'):
                with self.subTest(route=route, case=case), tempfile.TemporaryDirectory() as raw:
                    station = System(route)
                    plan = dict(station.plan, activationContext='initial', operation='neutral-activation',
                                application={'companion': station.configuration()})
                    if case == 'other-boot': plan['bootId'] = 'prior'
                    if case == 'post-reboot': plan['activationContext'] = 'post-reboot'
                    if case == 'missing': plan['application'] = None
                    if case == 'binding': plan['bindingSha256'] = 'c'*64
                    station.record['runtime']['activationPlanSha256'] = digest(plan)
                    station.journal = dict(plan=plan, planSha256=digest(plan), phase='complete-neutral')
                    if case == 'digest': plan['changed'] = True
                    if case == 'changed': station.config['route'] = 'gpio20' if route == 'gpio4' else 'gpio4'
                    if case == 'enabled': station.config['transmit'] = True
                    if case == 'pending': station.saved = {'phase': 'pending'}
                    journals = {'activation.json': station.journal}
                    if case in ('application', 'transaction', 'manager'): journals[case+'.json'] = {}
                    if case == 'restoring':
                        journals['application.json'] = dict(boot=station.boot(), phase='start-intent')
                    station.activation_journal = lambda name='activation.json': journals.get(name)
                    station.environment = recovery.Linux().environment
                    env = Path(raw)/'startup.env'
                    with patch.object(recovery, 'ENVIRONMENT', env), patch.object(
                            recovery, 'takeover_phase', return_value=None), patch.object(
                            recovery.companion, 'trusted', return_value=(b'', None)), patch.object(
                            recovery.installer, 'secure_record_parent'):
                        recovery.prepare_environment(station)
                    expected = (b'WSPRRYPI_UPGRADE_IDLE=1\n' if case == 'initial' else
                                b'WSPRRYPI_RP1_REBOOT_IDLE=1\n' if case in ('pending', 'other-boot') else b'')
                    self.assertEqual(env.read_bytes(), expected)
                    self.assertFalse(station.calls)

    def test_malformed_application_journal_preserves_idle_diagnostics(self):
        station = System()
        station.activation_journal = recovery.Linux().activation_journal
        for raw in (b'[1]', b'1', b'"start-intent"', b'null'):
            with self.subTest(raw=raw), patch.object(recovery, 'takeover_phase', return_value='package'), \
                    patch.object(recovery.companion, 'trusted', return_value=(raw, None)), \
                    contextlib.redirect_stderr(io.StringIO()) as diagnostics:
                station.env = False
                recovery.prepare(station)
                self.assertTrue(station.env)
                self.assertIn('starting application idle', diagnostics.getvalue())
                self.assertFalse(station.calls)

    def test_native_package_idle_until_current_route_start(self):
        station = System()
        station.environment = recovery.Linux().environment
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            env, intent = root/'startup.env', root/'intent'
            binary = root/'binary'
            binary.write_bytes(b'WSPRRYPI_RP1_PACKAGE_IDLE')
            intent.write_text(json.dumps({'state': '/root/plan', 'digest': 'b'*64}))
            with (patch.object(recovery, 'ENVIRONMENT', env),
                  patch.object(recovery, 'PACKAGE_INTENT', intent),
                  patch.object(recovery.companion, 'BINARY', binary),
                  patch.object(recovery.companion, 'trusted', side_effect=lambda path: (path.read_bytes(), path.stat())),
                  patch.object(recovery.installer, 'secure_record_parent'),
                  patch.object(recovery, 'takeover_phase') as phase,
                  patch.object(station, 'activation_journal') as journal):
                for stage in ('maintenance', 'package', 'selection'):
                    phase.return_value = stage
                    for record in (None, {'boot': station.boot(), 'phase': 'neutral-start-intent'},
                                   {'boot': 'old', 'phase': 'start-intent'}):
                        journal.return_value = record
                        recovery.prepare_environment(station)
                        self.assertEqual(env.read_bytes(), b'WSPRRYPI_RP1_REBOOT_IDLE=1\nWSPRRYPI_RP1_PACKAGE_IDLE=1\n')
                    token = 'b5ff1396-239a-47ca-a25d-edd634413770'
                    request = dict(boot=station.boot(), phase='start-intent', operation='switch', token=token)
                    held = b'WSPRRYPI_RP1_REBOOT_IDLE=1\nWSPRRYPI_RP1_PACKAGE_IDLE=1\n'
                    for change, supplied in (({}, token), ({}, ''), ({}, 'stale'), ({'operation': 'remove'}, token),
                                             ({'boot': 'old'}, token), ({'token': ''}, ''),
                                             ({'token': 'invalid'}, 'invalid')):
                        journal.return_value = dict(request, **change)
                        with self.subTest(stage=stage, change=change, supplied=supplied), patch.dict(
                                recovery.os.environ, WSPRRYPI_ROUTE_RESTORE_IDLE=supplied):
                            recovery.prepare_environment(station)
                            restoring = stage == 'selection' and not change and supplied == token
                            self.assertEqual(env.read_bytes(), b'' if restoring else held)
                journal.return_value = None
                # Completed transactions retain the previous package receipt.
                phase.return_value = 'complete'
                with patch.object(station, 'ownership', return_value=None):
                    recovery.prepare_environment(station)
                self.assertEqual(env.read_bytes(), b'')
                phase.return_value = 'package'
                binary.write_bytes(b'unsupported')
                with self.assertRaises(recovery.installer.ContractError):
                    recovery.prepare_environment(station)
                intent.write_text('{}')
                with self.assertRaises(recovery.installer.ContractError):
                    recovery.prepare_environment(station)
                intent.unlink()
                recovery.prepare_environment(station)
                self.assertEqual(env.read_bytes(), b'WSPRRYPI_RP1_REBOOT_IDLE=1\n')

    def test_reboot_rejects_unattributable_route_before_activation(self):
        for route, key, value in (('gpio4', 'target', True), ('gpio4', 'target', 1.0),
                                  ('gpio20', 'target', 2.0), ('gpio4', 'binding', 'c'*64),
                                  ('gpio4', 'boot', '00000000-0000-0000-0000-000000000003')):
            with self.subTest(route=route, key=key, value=value):
                station = System(route)
                station.plan['rebootEvidence']['transactions']['transaction.json'][key] = value
                station.plan_hash = digest(station.plan)
                with self.assertRaises(recovery.installer.ContractError):
                    recovery.reconcile(station)
                self.assertIsNone(station.saved)
                self.assertFalse(any(name.endswith('-ensure') for name, _ in station.calls))

    def test_invalid_target_cannot_match_an_empty_checkpoint(self):
        station = System()
        station.plan['rebootEvidence']['transactions']['transaction.json']['target'] = 3
        with self.assertRaises(recovery.installer.ContractError):
            recovery.selected_history(station.plan, None)

    def test_reboot_retry_rechecks_checkpoint_against_reviewed_history(self):
        for boundary in ('pending', 'activation-ensure'):
            for case in ('invent', 'drop', 'switch', 'changed-body'):
                with self.subTest(boundary=boundary, case=case):
                    station = System(history=case != 'invent')
                    station.interrupt = boundary
                    with self.assertRaises(KeyboardInterrupt):
                        recovery.reconcile(station)
                    station.interrupt = None
                    station.calls.clear()
                    if case == 'changed-body':
                        plan = station.plan if boundary == 'pending' else station.journal['plan']
                        plan['version'] = 2
                    else:
                        if case == 'switch':
                            station.config['route'] = 'gpio20'
                        station.saved['route'] = None if case == 'drop' else station.config['route']
                    before = copy.deepcopy(station.saved)
                    with self.assertRaises(recovery.installer.ContractError):
                        recovery.reconcile(station)
                    self.assertFalse(any(name.endswith('-ensure') for name, _ in station.calls))
                    self.assertEqual(station.saved, before)

    def test_reboot_activation_diagnostic_requires_prior_completed_route(self):
        for route in ('gpio4', 'gpio20'):
            for case in ('valid', 'wrong-boot', 'wrong-binding', 'changed-plan', 'pending',
                         'missing-manager', 'incomplete', 'output', 'stale', 'mismatch',
                         'changed-route', 'transmit', 'wrong-ready', 'wrong-target',
                         'controller-error', 'controller-flags', 'wrong-response', 'removal'):
                with self.subTest(route=route, case=case), tempfile.TemporaryDirectory() as raw:
                    station = System(route)
                    recovery.reconcile(station)
                    identity = dict(boot=station.boot(), binding=station.plan['bindingSha256'])
                    controller = dict(route=1 if route == 'gpio4' else 2, flags=6, error=0)
                    tx = dict(identity, phase='complete-inhibited', target=controller['route'],
                              observation=controller)
                    manager = dict(identity, complete=True, controller=controller, requestId='request',
                                   response=dict(status='complete-inhibited',
                                                 state=dict(outputEnabled=False, activeRoute=route)))
                    application = dict(identity, operation='switch', phase='restored', route=route, ready=dict(route=route),
                                       controller=controller, requestId='request')
                    journals = {'activation.json': station.journal, 'application.json': application,
                                'transaction.json': tx, 'manager.json': manager}
                    station.current_boot = '00000000-0000-0000-0000-000000000003'
                    if case == 'wrong-boot': tx['boot'] = station.boot()
                    if case == 'wrong-binding': manager['binding'] = 'e'*64
                    if case == 'changed-plan': station.journal['plan']['version'] = 2
                    if case == 'pending': station.saved['phase'] = 'pending'
                    if case == 'missing-manager': del journals['manager.json']
                    if case == 'incomplete': manager['complete'] = False
                    if case == 'output': manager['response']['state']['outputEnabled'] = True
                    if case == 'stale': application['requestId'] = 'older'
                    if case == 'mismatch': application['controller'] = {}
                    if case == 'changed-route': station.config['route'] = None
                    if case == 'transmit': station.config['transmit'] = True
                    if case == 'wrong-ready': application['ready']['route'] = None
                    if case == 'wrong-target': tx['target'] = True
                    if case == 'controller-error': controller['error'] = 1
                    if case == 'controller-flags': controller['flags'] = 0
                    if case == 'wrong-response': manager['response']['status'] = 'error'
                    if case == 'removal': application['operation'] = 'remove'
                    station.activation_journal = lambda name='activation.json': journals.get(name)
                    station.environment = recovery.Linux().environment
                    station.calls.clear()
                    env = Path(raw)/'startup.env'
                    with patch.object(recovery, 'ENVIRONMENT', env), patch.object(
                            recovery, 'takeover_phase', return_value=None), patch.object(
                            recovery.companion, 'trusted', return_value=(b'', None)), patch.object(
                            recovery.installer, 'secure_record_parent'):
                        recovery.prepare_environment(station)
                    expected = b'WSPRRYPI_RP1_REBOOT_IDLE=1\n'
                    if case == 'valid':
                        expected += b'WSPRRYPI_RP1_REBOOT_PENDING=activation\n'
                    self.assertEqual(env.read_bytes(), expected)
                    self.assertFalse(station.calls)

    def removed_station(self, route='gpio4'):
        station = System(route)
        boot, binding = station.boot(), 'a'*64
        origin = dict(session=7, generation=0, id=0, flags=0, error=0, route=0)
        controller = dict(origin, generation=2)
        plan = dict(version=1, activationContext='initial', operation='neutral-activation',
                    bootId=boot, bindingSha256=binding, artifactSetSha256='b'*64)
        station.record['runtime']['activationPlanSha256'] = digest(plan)
        station.journal = dict(plan=plan, planSha256=digest(plan), phase='complete-neutral', controller=origin)
        app = dict(boot=boot, binding=binding, phase='neutral-restored', route=route, operation='remove',
                   requestId='request', controller=None, ready=None, wasActive=True, administratorMasked=False)
        tx = dict(boot=boot, binding=binding, session=7, observation=controller,
                  phase='recovered-inhibited', target=1 if route == 'gpio4' else 2)
        state = dict(bootId=boot, bindingSha256=binding, controller=controller, outputEnabled=False,
                     application=dict(app, phase='captured'), pendingTransaction=copy.deepcopy(tx),
                     activeRoute=None, configuredRoute=None, applicationInhibited=True, applicationRestoration=True)
        manager = dict(boot=boot, binding=binding, requestId='request', actor='runtime-route-client',
                       complete=True, controller=controller,
                       response=dict(operation='recover', status=tx['phase'], state=state))
        records = {'application.json': app, 'transaction.json': tx, 'manager.json': manager}
        station.activation_journal = lambda name='activation.json': (
            station.journal if name == 'activation.json' else records.get(name))
        station.environment = lambda idle, **kw: setattr(station, 'env', (idle, kw))
        return station, records

    def test_only_captured_neutral_removal_holds_startup(self):
        for route in ('gpio4', 'gpio20'):
            for case in ('running', 'starting', 'stopped', 'masked', 'old-binary', 'interrupted',
                         'foreign', 'stale', 'target', 'enabled', 'loss', 'session', 'output', 'request',
                         'capture', 'restoring', 'controller', 'digest', 'changed-route'):
                with self.subTest(route=route, case=case):
                    station, records = self.removed_station(route)
                    app, tx, manager = records.values()
                    state = manager['response']['state']
                    if case in ('stopped', 'masked'):
                        app.update(wasActive=False, administratorMasked=case == 'masked',
                                   phase='neutral-stopped' if case == 'stopped' else 'neutral-administrator-masked')
                        state['application'] = dict(app, phase='captured')
                    if case == 'starting': app['phase'] = 'neutral-start-intent'
                    if case == 'interrupted': app['phase'] = 'captured'
                    if case == 'foreign': manager['binding'] = 'f'*64
                    if case == 'stale': app['boot'] = 'old'
                    if case == 'target': tx['target'] = True
                    if case == 'enabled': station.config['transmit'] = True
                    if case == 'loss': records.clear()
                    if case == 'session': station.journal['controller']['session'] = 5
                    if case == 'output': state['outputEnabled'] = True
                    if case == 'request': manager['requestId'] = 'different'
                    if case == 'capture': state['application']['wasActive'] = False
                    if case == 'restoring': app.update(operation='switch', phase='start-intent')
                    if case == 'controller': tx['observation']['flags'] = 6
                    if case == 'digest': station.journal['planSha256'] = '0'*64
                    if case == 'changed-route': station.config['route'] = 'gpio20' if route == 'gpio4' else 'gpio4'
                    binary = b'' if case == 'old-binary' else b'RP1 GPCLK route intentionally removed.'
                    with patch.object(recovery, 'takeover_phase', return_value='complete'), patch.object(
                            recovery.companion, 'trusted', return_value=(binary, None)):
                        recovery.prepare_environment(station)
                    if case in ('running', 'starting', 'stopped', 'masked', 'old-binary'):
                        self.assertEqual(station.env, (True, dict(reinstall=True,
                            reboot_pending='removed' if binary else None)))
                    else:
                        self.assertEqual(station.env, (False, {}))
                    self.assertFalse(station.calls)

    def test_later_removal_blocks_pending_route_replay(self):
        for phase in ('neutral-restored', 'captured', 'neutral-start-intent'):
            station, records = self.removed_station()
            origin = station.journal['controller']
            station.journal = System().journal
            station.interrupt = 'activation-ensure'
            with self.assertRaises(KeyboardInterrupt):
                recovery.reconcile(station)
            station.journal['controller'] = origin
            records['application.json']['phase'] = phase
            if phase == 'neutral-restored':
                self.assertEqual(recovery.reconcile(station), 'intentional-neutral')
                self.assertEqual(station.saved['phase'], 'complete')
            else:
                with self.assertRaisesRegex(recovery.installer.ContractError, 'removal incomplete'):
                    recovery.reconcile(station)
                self.assertEqual(station.saved['phase'], 'pending')
            self.assertFalse(any(name.startswith('route-') for name, args in station.calls))

    def test_removal_survives_linked_neutral_boots_only(self):
        for broken in (False, True):
            station, records = self.removed_station()
            for index in (3, 4, 5):
                prior = station.boot()
                station.current_boot = prior[:-1] + str(index)
                station.state = 'activation_required'
                station.plan.update(bootId=station.boot(), previousActivationSha256=digest(station.journal),
                    rebootEvidence=dict(bootId=prior, controller=station.journal['controller'],
                                        transactions=copy.deepcopy(records)))
                if broken and index == 4: station.plan['previousActivationSha256'] = 'f'*64
                station.plan_hash = digest(station.plan)
                recovery.reconcile(station)
                station.journal['controller'] = dict(session=index+7, generation=0, id=0, flags=0, error=0, route=0)
                records.update(dict.fromkeys(records))
                recovery.validate_checkpoint(station.saved)
                self.assertEqual(recovery.intentional_neutral(station, station.journal, None, station.saved,
                    station.record['runtime']), not broken or index == 3)
                self.assertFalse(any(name.startswith('route-') for name, args in station.calls))

    def test_reboot_neutral_restart_uses_query_only_until_route_restoration(self):
        for route in ('gpio4', 'gpio20'):
            for case in ('neutral', 'previous-boot', 'wrong-binding', 'changed-plan',
                         'wrong-checkpoint', 'completed', 'changed-route', 'enabled',
                         'no-history', 'transaction', 'application', 'wrong-artifacts',
                         'saved-enabled', 'stopped', 'masked', 'restart', 'restart-transaction',
                         'restoring', 'restored'):
                with self.subTest(route=route, case=case), tempfile.TemporaryDirectory() as raw:
                    station = System(route, history=case != 'no-history')
                    station.plan['application'] = dict(companion=station.configuration(),
                                                       wasActive=case != 'stopped',
                                                       administratorMasked=case == 'masked')
                    if case == 'saved-enabled':
                        station.plan['application']['companion']['transmit'] = True
                    station.plan_hash = digest(station.plan)
                    station.interrupt = 'activation-ensure'
                    with self.assertRaises(KeyboardInterrupt):
                        recovery.reconcile(station)
                    station.journal['phase'] = 'application-restore-intent'
                    journals = {'activation.json': station.journal}
                    if case == 'previous-boot': station.current_boot = 'another-boot'
                    if case == 'wrong-binding': station.record['runtime']['bindingSha256'] = 'c'*64
                    if case == 'wrong-artifacts': station.record['runtime']['artifactSetSha256'] = 'f'*64
                    if case == 'changed-plan': station.journal['plan']['version'] = 2
                    if case == 'wrong-checkpoint': station.saved['activationPlanSha256'] = 'e'*64
                    if case == 'completed': station.saved['phase'] = 'complete'
                    if case == 'changed-route': station.config['route'] = 'gpio20' if route == 'gpio4' else 'gpio4'
                    if case == 'enabled': station.config['transmit'] = True
                    if case in ('restart', 'restart-transaction'):
                        station.journal['phase'] = 'complete-neutral'
                    if case in ('transaction', 'restart-transaction'):
                        journals['transaction.json'] = {}
                    if case == 'application': journals['application.json'] = dict(boot=station.boot(), phase='start-intent')
                    if case in ('restoring', 'restored'):
                        station.journal['phase'] = 'complete-neutral'
                        journals['application.json'] = dict(boot=station.boot(),
                            phase='start-intent' if case == 'restoring' else 'restored')
                    station.activation_journal = lambda name='activation.json': journals.get(name)
                    station.environment = recovery.Linux().environment
                    station.calls.clear()
                    before = copy.deepcopy((journals, station.saved, station.config))
                    env = Path(raw)/'startup.env'
                    with patch.object(recovery, 'ENVIRONMENT', env), patch.object(
                            recovery, 'takeover_phase', return_value=None), patch.object(
                            recovery.companion, 'trusted', return_value=(b'', None)), patch.object(
                            recovery.installer, 'secure_record_parent'):
                        recovery.prepare_environment(station)
                    expected = (b'WSPRRYPI_UPGRADE_IDLE=1\nWSPRRYPI_RP1_REBOOT_PENDING=route\n'
                                if case in ('neutral', 'restart') else
                                b'' if case in ('restoring', 'restored') else b'WSPRRYPI_RP1_REBOOT_IDLE=1\n')
                    self.assertEqual(env.read_bytes(), expected)
                    self.assertFalse(station.calls)
                    self.assertEqual((journals, station.saved, station.config), before)

    def test_bootstrap_flag_does_not_hide_current_route_restoration_acknowledgement(self):
        system = System(); system.interrupt = 'activation-ensure'
        with self.assertRaises(KeyboardInterrupt): recovery.reconcile(system)
        with patch.object(system, 'activation_journal', side_effect=lambda name='activation.json':
                system.journal if name == 'activation.json' else {'boot': system.boot(), 'phase': 'start-intent'}):
            recovery.prepare(system)
        self.assertFalse(system.env)
        source = (Path(__file__).resolve().parents[2]/'src/scheduling_runtime.cpp').read_text()
        self.assertIn('restoration && std::getenv("WSPRRYPI_RP1_REBOOT_IDLE") == nullptr', source)
        self.assertIn('!acknowledge_rp1_restoration(restoration, config.transmit)', source)

    def test_two_reboots_each_require_new_boot_plan_and_route_request(self):
        for route in ('gpio4', 'gpio20'):
            system = System(route)
            recovery.reconcile(system)
            first = copy.deepcopy(system.saved)
            system.current_boot = '00000000-0000-0000-0000-000000000003'
            system.plan['bootId'] = system.current_boot
            system.plan_hash = digest(system.plan)
            system.state = 'activation_required'
            system.active = None
            recovery.prepare(system)
            self.assertTrue(system.env)
            recovery.reconcile(system)
            self.assertNotEqual(first['activationPlanSha256'], system.saved['activationPlanSha256'])
            self.assertNotEqual(first['bootId'], system.saved['bootId'])
            self.assertEqual(system.active, route)

    def test_startup_installer_upgrade_removal_and_interrupted_retry(self):
        import install_runtime_reconcile as installation
        for boundary in (None, 0, 1, 2):
            with self.subTest(boundary=boundary), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root/'source').write_bytes(b'first')
                targets = {str(root/('installed'+str(i))): ('source', 0o644) for i in range(3)}
                state = root/'state.json'
                def read(path): return path.read_bytes() if path.exists() else None
                replace = installation.os.replace
                calls = []
                def interrupted(source, target):
                    replace(source, target)
                    if str(target) in targets:
                        calls.append(str(target))
                        if len(calls)-1 == boundary: raise KeyboardInterrupt()
                with patch.object(installation, 'ROOT', root), patch.object(installation, 'STATE', state), \
                     patch.object(installation, 'FILES', targets), patch.object(installation, 'read', read), \
                     patch.object(installation.subprocess, 'run') as command:
                    with patch.object(installation.os, 'replace', interrupted):
                        if boundary is None: installation.apply()
                        else:
                            with self.assertRaises(KeyboardInterrupt): installation.apply()
                    installation.apply()
                    self.assertTrue(all(Path(p).read_bytes() == b'first' for p in targets))
                    (root/'source').write_bytes(b'upgrade')
                    installation.apply()
                    self.assertTrue(all(Path(p).read_bytes() == b'upgrade' for p in targets))
                    installation.apply(remove=True)
                    installation.apply(remove=True)
                    self.assertTrue(all(not Path(p).exists() for p in targets))
                    self.assertTrue(all(call.args[0] in (['/usr/bin/systemctl', 'daemon-reload'], ['/usr/bin/systemctl','is-failed','--quiet','wsprrypi-rp1-reconcile.service']) for call in command.call_args_list))
                    self.assertFalse(state.exists())

    def test_absent_startup_removal_creates_no_coordination_or_state(self):
        import install_runtime_reconcile as installation
        with tempfile.TemporaryDirectory() as raw:
            root=Path(raw);state=root/'absent/state.json';target=str(root/'absent/installed')
            read=lambda p:p.read_bytes() if p.exists() else None
            with patch.object(installation,'STATE',state),patch.object(installation,'FILES',{target:('source',0o644)}),patch.object(installation,'read',read),patch.object(installation.os,'geteuid',return_value=0),patch.object(installation.recovery.Linux,'lock') as lock,patch.object(installation.subprocess,'run') as command:
                installation.install(remove=True);installation.apply(remove=True)
                lock.assert_not_called();command.assert_not_called();self.assertFalse(state.parent.exists())

    def test_terminal_checkpoint_retirement_and_incomplete_refusal(self):
        import install_runtime_reconcile as installation
        for phase in ('complete','pending','malformed','unsafe-mode','unreadable'):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as directory:
                root=Path(directory);(root/'source').write_bytes(b'owned')
                state=root/'state.json';target=root/'installed';checkpoint=root/'checkpoint.json'
                value={'schema':recovery.SCHEMA,'bootId':'00000000-0000-0000-0000-000000000001',
                       'bindingSha256':'a'*64,'activationPlanSha256':'b'*64,'route':'gpio4','phase':'complete' if phase=='unsafe-mode' else phase}
                def read(p):
                    if phase=='unreadable' and p==checkpoint:raise ValueError('foreign checkpoint')
                    return p.read_bytes() if p.exists() else None
                with patch.object(installation,'ROOT',root),patch.object(installation,'STATE',state), \
                     patch.object(installation,'FILES',{str(target):('source',0o644)}), \
                     patch.object(installation,'read',read),patch.object(recovery,'CHECKPOINT',checkpoint), \
                     patch.object(installation.subprocess,'run'):
                    installation.apply();checkpoint.write_text(json.dumps(value));checkpoint.chmod(0o644 if phase=='unsafe-mode' else 0o600)
                    if phase=='complete':
                        installation.apply(remove=True)
                        self.assertFalse(checkpoint.exists());self.assertFalse(state.exists())
                        self.assertFalse(target.exists())
                    else:
                        before=state.read_bytes()
                        with self.assertRaises((ValueError,recovery.installer.ContractError)):
                            installation.apply(remove=True)
                        self.assertEqual(state.read_bytes(),before);self.assertTrue(target.exists())
                        self.assertEqual(json.loads(checkpoint.read_text()),value)

    def test_startup_inventory_can_grow_without_adopting_foreign_files(self):
        import install_runtime_reconcile as installation
        with tempfile.TemporaryDirectory() as raw:
            root=Path(raw);(root/'source').write_bytes(b'owned')
            state=root/'state.json';first=str(root/'first');added=str(root/'requirements')
            read=lambda p:p.read_bytes() if p.exists() else None
            with patch.object(installation,'ROOT',root),patch.object(installation,'STATE',state),patch.object(installation,'read',read),patch.object(installation.subprocess,'run'):
                with patch.object(installation,'FILES',{first:('source',0o644)}):installation.apply()
                original=state.read_bytes();Path(added).write_bytes(b'foreign')
                with patch.object(installation,'FILES',{first:('source',0o644),added:('source',0o644)}):
                    with self.assertRaisesRegex(ValueError,'differs from recorded ownership'):installation.apply()
                    self.assertEqual(state.read_bytes(),original);self.assertEqual(Path(added).read_bytes(),b'foreign')
                    Path(added).unlink();installation.apply()
                    self.assertEqual(Path(added).read_bytes(),b'owned')
                    installation.apply(remove=True)
                    self.assertFalse(Path(first).exists());self.assertFalse(Path(added).exists());self.assertFalse(state.exists())

    def test_provider_replacement_or_conflict_starts_diagnostics_idle_without_administration(self):
        for error in (FileNotFoundError('binding retired'), recovery.installer.ContractError('ownership differs')):
            system = System()
            with patch.object(system, 'ownership', side_effect=error):
                recovery.prepare(system)
                self.assertTrue(system.env)
                with self.assertRaises(type(error)): recovery.reconcile(system)
            self.assertFalse(system.calls)
        system = System()
        with patch.object(system, 'bootstrap_capable', side_effect=ValueError('old binary')):
            with self.assertRaises(ValueError): recovery.prepare(system)
        self.assertIsNone(system.env)

    def test_non_rp1_entry_points_ignore_all_provider_state(self):
        for backend in ('gpio', 'si5351'):
            system = System(); system.config['backend'] = backend; system.env = True
            system.config['transmit'] = True
            system.saved = {'phase': 'pending'}
            before = copy.deepcopy(system.config)
            with self.subTest(backend=backend), contextlib.ExitStack() as stack:
                for name in ('bootstrap_capable', 'ownership', 'checkpoint', 'installation_editing_state',
                             'activation_journal', 'configuration', 'lock', 'call'):
                    stack.enter_context(patch.object(system, name,
                        side_effect=AssertionError('non-RP1 called '+name)))
                recovery.prepare(system)
                self.assertFalse(system.env)
                self.assertEqual(recovery.reconcile(system), 'not-applicable')
                self.assertIn('does not require', recovery.restore_installation(system))
                self.assertEqual(system.config, before)
                self.assertEqual(system.saved, {'phase': 'pending'})
                with patch.object(recovery, 'Linux', return_value=system), \
                     patch.object(recovery.os, 'geteuid', return_value=0), \
                     patch.object(recovery.sys, 'argv', ['runtime_reconcile.py', 'reconcile']), \
                     patch.object(recovery.time, 'sleep', side_effect=AssertionError('non-RP1 wait')), \
                     patch('sys.stdout', new_callable=io.StringIO) as output:
                    recovery.main()
                    self.assertEqual(output.getvalue().strip(), 'not-applicable')

    def test_real_preparation_markers_are_required_only_for_rp1(self):
        service = '{ path=/usr/local/bin/wsprrypi ; argv[]=/usr/local/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state ; ignore_errors=no ; }'
        for backend in ('gpio', 'si5351', 'rp1-gpclk'):
            for binary in (b'old binary', b'WSPRRYPI_ROUTE_RESTORE_IDLE',
                           b'WSPRRYPI_RP1_REBOOT_IDLE',
                           b'WSPRRYPI_ROUTE_RESTORE_IDLE WSPRRYPI_RP1_REBOOT_IDLE'):
                with self.subTest(backend=backend, binary=binary), tempfile.TemporaryDirectory() as raw:
                    root = Path(raw); env = root/'startup.env'; env.write_bytes(b'WSPRRYPI_RP1_REBOOT_IDLE=1\n')
                    config = (Path(__file__).resolve().parents[2]/'config/wsprrypi.ini').read_bytes().replace(
                        b'Transmit Backend = gpio', b'Transmit Backend = '+backend.encode())
                    def trusted(path):
                        if path == recovery.companion.BINARY: return binary, None
                        return path.read_bytes(), path.stat()
                    system = recovery.Linux()
                    with patch.object(recovery.companion, 'state', return_value={'backend':backend,'route':'gpio4','transmit':False}), \
                         patch.object(recovery.companion, 'trusted', side_effect=trusted), \
                         patch.object(recovery.companion.subprocess, 'check_output', return_value=service), \
                         patch.object(recovery, 'ENVIRONMENT', env), \
                         patch.object(recovery.installer, 'secure_record_parent'), \
                         patch.object(system, 'ownership', side_effect=AssertionError('provider touched') if backend != 'rp1-gpclk' else None, return_value=None):
                        before = config
                        if backend == 'rp1-gpclk' and not all(marker in binary for marker in
                                (b'WSPRRYPI_ROUTE_RESTORE_IDLE', b'WSPRRYPI_RP1_REBOOT_IDLE')):
                            with self.assertRaises((ValueError, recovery.installer.ContractError)):
                                recovery.prepare(system)
                            self.assertEqual(env.read_bytes(), b'WSPRRYPI_RP1_REBOOT_IDLE=1\n')
                        else:
                            recovery.prepare(system)
                            self.assertEqual(env.read_bytes(), b'')
                        self.assertEqual(config, before)

    def test_preparation_refuses_unknown_or_untrusted_input_before_environment(self):
        system = System()
        for name, error in (('inspect_service_command', ValueError('unsupported command')),
                            ('backend', ValueError('unknown backend')),
                            ('backend', ValueError('duplicate route-state field')),
                            ('backend', OSError('untrusted config'))):
            with self.subTest(name=name, error=error), \
                 patch.object(system, name, side_effect=error), \
                 patch.object(system, 'ownership', side_effect=AssertionError('ownership read')):
                with self.assertRaises(type(error)):
                    recovery.prepare(system)
                self.assertIsNone(system.env)

    def test_preparation_preserves_unsafe_environment_and_its_target(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw); target = root/'operator-file'; target.write_bytes(b'preserve')
            env = root/'startup.env'; env.symlink_to(target)
            def trusted(path):
                if path == env:
                    raise ValueError('untrusted startup environment')
                return b'', None
            system = recovery.Linux()
            with patch.object(system, 'inspect_service_command'), \
                 patch.object(system, 'backend', return_value='gpio'), \
                 patch.object(recovery, 'ENVIRONMENT', env), \
                 patch.object(recovery.installer, 'secure_record_parent'), \
                 patch.object(recovery.companion, 'trusted', side_effect=trusted):
                with self.assertRaisesRegex(ValueError, 'untrusted startup environment'):
                    recovery.prepare(system)
            self.assertTrue(env.is_symlink())
            self.assertEqual(target.read_bytes(), b'preserve')

    def test_duplicate_or_malformed_checkpoint_is_rejected(self):
        with self.assertRaises(recovery.installer.ContractError): recovery.strict_json('{"a":1,"a":2}')
        for value in ({}, {'schema': recovery.SCHEMA}):
            with self.assertRaises(recovery.installer.ContractError): recovery.validate_checkpoint(value)


if __name__ == '__main__': unittest.main()
