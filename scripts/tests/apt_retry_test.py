# SPDX-License-Identifier: MIT
"""Bounded read-only worker probes. No service commands or hardware access."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtime_reconcile as recovery
import apt_enrollment as apt


class ProviderTest(unittest.TestCase):
    def test_driver_plan_rejects_pre_import_packages_before_helper(self):
        with patch.object(apt, 'verify_file'), patch.object(apt.subprocess, 'run') as run:
            for version in ('1.1.2-1', '0.0.1-1', '02.0.0-1'):
                with self.assertRaises(ValueError):
                    apt.prepare_driver_plan(Path('/fixture'), version)
            run.assert_not_called()
            apt.prepare_driver_plan(Path('/fixture'), '2.0.0-1')
            self.assertIn('release:v2.0.0', run.call_args.args[0])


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


class RetryTest(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.system = recovery.Linux()
        clock = patch.object(recovery.time, 'monotonic', lambda: self.now)
        sleep = patch.object(recovery.time, 'sleep', self.advance)
        for change in (clock, sleep):
            change.start()
            self.addCleanup(change.stop)

    def advance(self, seconds):
        self.now += seconds

    @staticmethod
    def state(value):
        return subprocess.CompletedProcess([], 0, json.dumps(
            dict(schema='advanced-settings/1', role='pi', editing=value)))

    def test_transient_then_ready(self):
        probes = [subprocess.CompletedProcess([], 3), subprocess.TimeoutExpired('read', 5),
                  self.state('starting'), self.state('ready')]
        with patch.object(recovery.subprocess, 'run', side_effect=probes) as run:
            self.assertEqual(self.system.installation_editing_state(), 'ready')
            self.assertEqual(run.call_count, 4)
            for call in run.call_args_list:
                self.assertEqual(call.args[0][1:], ['--settings','read'])

    def test_startup_timeout_and_new_check(self):
        with patch.object(recovery.subprocess, 'run', return_value=self.state('starting')) as run:
            with self.assertRaises(recovery.installer.ContractError):
                self.system.installation_editing_state()
            self.assertEqual(self.now, 10)
            self.assertEqual(run.call_count, 40)
            run.return_value = self.state('ready')
            self.assertEqual(self.system.installation_editing_state(), 'ready')

    def test_permanent_failure_is_immediate(self):
        with patch.object(recovery.subprocess, 'run', return_value=subprocess.CompletedProcess([], 2)) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                self.system.installation_editing_state()
            self.assertEqual(run.call_count, 1)
            self.assertEqual(self.now, 0)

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
