# SPDX-License-Identifier: MIT
"""Bounded read-only worker probes. No service commands or hardware access."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apt_enrollment as apt


class ServicePolicyTest(unittest.TestCase):
    def test_offline_mode_rejects_a_running_manager(self):
        with patch.dict(apt.os.environ, SYSTEMD_OFFLINE='1'), patch.object(Path, 'exists', return_value=True):
            with self.assertRaisesRegex(ValueError, 'running system manager'):
                apt.unit_state(apt.UNITS[0])

    def test_offline_mode_never_probes_builder_hardware_or_services(self):
        with patch.dict(apt.os.environ, SYSTEMD_OFFLINE='1'), \
                patch.object(Path, 'exists', return_value=False), \
                patch.object(Path, 'is_file', return_value=True), \
                patch.object(apt.os.path, 'lexists', return_value=False), \
                patch.object(apt, 'suite_arch', return_value=('bookworm', 'armhf')), \
                patch.object(apt.subprocess, 'run') as run:
            self.assertEqual(apt.platform(), ('bookworm', 'armhf'))
            self.assertFalse(apt.unit_state(apt.UNITS[0]))
            run.assert_not_called()

    def test_denial_is_distinct_from_a_broken_policy(self):
        with patch.object(apt.os, 'access', return_value=True), patch.object(apt.subprocess, 'run') as run:
            for code in (0, 100, 104, 101):
                run.return_value.returncode = code
                self.assertEqual(apt.service_permitted(apt.UNITS[1], 'stop'), code != 101)
            run.return_value.returncode = 102
            with self.assertRaisesRegex(ValueError, 'service policy'):
                apt.service_permitted(apt.UNITS[1], 'start')


class SplitPackageTest(unittest.TestCase):
    def test_matched_architecture_and_version(self):
        targets = {apt.CORE:dict(version='1',arch='arm64'), apt.WEB:dict(version='1',arch='all'),
                   'wsprrypi':dict(version='1',arch='all')}
        with patch.object(apt, 'run', return_value='arm64'):
            apt.validate_application_set(targets)
            for name in targets:
                for field, value in [('version','2'), ('arch','armhf')]:
                    with self.assertRaises(ValueError):
                        apt.validate_application_set({**targets, name:{**targets[name],field:value}})

    def test_initial_profile_and_foreign_observation(self):
        config = dict(web='disabled')
        with patch.object(apt.os.path, 'lexists', return_value=False) as exists:
            apt.check_fresh_station(config, {apt.CORE})
            with self.assertRaises(ValueError):
                apt.check_fresh_station(config, {apt.CORE, apt.WEB})
            exists.side_effect = lambda p: str(p).endswith('60-history-observation.conf')
            with self.assertRaisesRegex(ValueError, 'ownership'):
                apt.check_fresh_station(config, {apt.CORE})


class ReinstallTest(unittest.TestCase):
    def test_archive_and_live_image_must_both_match(self):
        item = dict(version='4.0', arch='arm64', sha='a' * 64)
        targets = {'wsprrypi': item}
        active = [apt.UNITS[1]]
        with (patch.object(Path, 'exists', return_value=True),
              patch.object(apt, 'contents', return_value=apt.json_bytes(item)),
              patch.object(apt, 'run', side_effect=lambda *cmd:
                           '123' if cmd[0] == 'systemctl' else 'install ok installed 4.0 arm64'),
              patch.object(apt, 'file_digest', return_value='current') as digest):
            self.assertTrue(apt.identical_application(targets, active))
            self.assertFalse(apt.identical_application({'wsprrypi': dict(item, sha='b'*64)}, active))
            self.assertFalse(apt.identical_application(dict(targets, driver=item), active))
            digest.side_effect = lambda path: 'old' if path == Path('/proc/123/exe') else 'current'
            self.assertFalse(apt.identical_application(targets, active))
            digest.side_effect = FileNotFoundError
            self.assertFalse(apt.identical_application(targets, active))


    def test_split_reinstall_requires_all_receipts_and_live_dependencies(self):
        core = dict(version='4.0', arch='armhf', sha='a'*64)
        web = dict(version='4.0', arch='all', sha='b'*64)
        targets = {apt.CORE:core, apt.WEB:web, 'wsprrypi':dict(web, sha='c'*64)}
        def status(*cmd):
            return 'install ok installed 4.0 ' + targets[cmd[-1]]['arch']
        with (patch.object(apt, 'split_receipt', return_value=targets),
              patch.object(apt, 'run', side_effect=status),
              patch.object(apt, 'running_matches', return_value=True),
              patch.object(apt, 'current_libraries', return_value=True) as libs):
            self.assertTrue(apt.identical_application(targets, apt.UNITS))
            self.assertTrue(apt.identical_application({apt.CORE:core}, apt.UNITS[:2]))
            for key in targets:
                changed = {**targets, key:dict(targets[key], sha='d'*64)}
                self.assertFalse(apt.identical_application(changed, apt.UNITS))
            libs.return_value = False
            self.assertFalse(apt.identical_application(targets, apt.UNITS))

    def test_replaced_library_requires_restart(self):
        maps = ('100-200 r-xp 0000 08:01 2 /usr/bin/wsprrypi (deleted)\n'
                '300-400 r-xp 0000 08:01 3 /lib/example.so\n')
        with (patch.object(apt, 'run', return_value='42'),
              patch.object(Path, 'read_text', return_value=maps),
              patch.object(apt.os, 'stat', return_value=Mock(st_dev=apt.os.makedev(8, 1), st_ino=3)) as info):
            self.assertTrue(apt.current_libraries(apt.UNITS[1]))
            info.return_value.st_ino = 4
            self.assertFalse(apt.current_libraries(apt.UNITS[1]))
            info.side_effect = FileNotFoundError
            self.assertFalse(apt.current_libraries(apt.UNITS[1]))


class PackageIntentTest(unittest.TestCase):
    def setUp(self):
        self.system = Mock()
        self.system.service_pid.return_value = 312
        self.system.boot.return_value = 'same'
        self.system.service.return_value = dict(ActiveState='active', UnitFileState='disabled')
        self.view = dict(schema='advanced-settings/1', role='pi', editing='ready')
        self.source = dict(schema='scheduling-intent/1', station='a'*32, process='b'*32,
                           generation='4', configuration='4', settings='4', recurrence='4',
                           backend='gpio', route='gpio4', transmit=True, effective=True, suppressedFrom=None)
        self.idle = dict(self.source, generation='5', process='c'*32, suppressedFrom='4',
                         configuration='5', settings='5', recurrence='5', transmit=False, effective=False)
        for name, mock in [('service_pid',self.system.service_pid), ('service_state',self.system.service), ('boot',self.system.boot)]:
            change = patch.object(apt, name, mock)
            change.start()
            self.addCleanup(change.stop)
        observation = patch.object(apt.subprocess, 'check_output',
            side_effect=lambda cmd, **kw: json.dumps(self.view if cmd[1:] == ['--settings', 'read'] else self.system.scheduling_intent()).encode())
        observation.start()
        self.addCleanup(observation.stop)

    def capture(self):
        tx = {}
        self.system.scheduling_intent.return_value = self.source
        apt.capture_package_schedule(tx)
        self.system.scheduling_intent.return_value = self.idle
        return tx

    def grant(self, tx):
        return apt.package_grant(tx['station'])

    def test_no_scheduler_during_setup_or_recovery(self):
        for state in ('setup_required', 'output_recovery', 'configuration_recovery', 'storage_recovery'):
            self.view['editing'] = state
            self.assertEqual(self.capture(), {})
        self.system.scheduling_intent.assert_not_called()
        for state in ('starting', 'stopping', None):
            self.view['editing'] = state
            with self.assertRaisesRegex(ValueError, 'not ready'):
                self.capture()

    def test_only_effective_station_can_resume(self):
        for backend, route in [('gpio','gpio4'), ('si5351',None), ('rp1-gpclk','gpio20')]:
            self.source.update(backend=backend, route=route)
            self.idle.update(backend=backend, route=route)
            tx = self.capture()
            self.assertIs(tx['packageSchedule'], True)
            idle, grant = self.grant(tx)
            self.assertEqual(grant['pid'], 312)
            self.assertEqual(grant['process'], idle['process'])
        self.source.update(effective=False, transmit=False)
        self.assertEqual(self.capture(), {})

    def test_fail_closed_on_changed_authority_or_newer_stop(self):
        tx = self.capture()
        for change in (dict(generation='6'), dict(suppressedFrom=None), dict(process='b'*32),
                       dict(station='d'*32), dict(route='gpio20'), dict(backend='si5351'),
                       dict(configuration=True), dict(transmit=0), dict(extra=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.system.scheduling_intent.return_value = dict(self.idle, **change)
                self.grant(tx)
        self.system.scheduling_intent.side_effect = [self.idle, dict(self.idle, settings='6')]
        with self.assertRaises(ValueError):
            self.grant(tx)
        self.system.scheduling_intent.side_effect = None
        self.system.scheduling_intent.return_value = self.idle
        self.system.boot.return_value = 'different'
        with self.assertRaises(ValueError):
            self.grant(tx)
        self.system.boot.return_value = 'same'
        self.system.service.return_value = dict(ActiveState='active', UnitFileState='masked')
        with self.assertRaises(ValueError):
            self.grant(tx)

    def test_interrupted_submission_is_not_replayed(self):
        with patch.object(apt, 'submit_schedule') as submit:
            apt.finish_package_schedule(dict(resumeSchedule={}))
            submit.assert_not_called()


class RetryTest(unittest.TestCase):
    def setUp(self):
        self.now = 0
        clock = patch.object(apt.time, 'monotonic', lambda: self.now)
        sleep = patch.object(apt.time, 'sleep', self.advance)
        for change in (clock, sleep):
            change.start()
            self.addCleanup(change.stop)

    def advance(self, seconds):
        self.now += seconds

    def test_maintenance_deadline(self):
        def delay(argv, *, timeout, **kwargs):
            self.advance(timeout)
            raise subprocess.TimeoutExpired(argv, timeout)
        with patch.object(apt, 'verify_file'), patch.object(apt.subprocess, 'check_output', side_effect=delay):
            with self.assertRaises(subprocess.TimeoutExpired):
                apt.confirm_maintenance_idle(wait=True)
            self.assertEqual(self.now, 10)


if __name__ == '__main__':
    unittest.main()
