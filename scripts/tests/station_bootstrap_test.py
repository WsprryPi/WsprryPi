# SPDX-License-Identifier: MIT
"""Test the hook retirement boundary without running any package command."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import station_bootstrap as b


class Bootstrap(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.args = Namespace(full=False, core_only=False, channel=None, repository_only=False)
        self.status = 'wsprrypi-core installed'
        self.holds = 'rp1-gpclk-dkms'
        self.commands = []
        for context in (patch.multiple(b, ROOT=root, INFO=root, CONFIG=root/'enrollment.json',
                                       SOURCE=root/'source', TOOL=root/'tool', RETIRED=(),
                                       APT=root/'apt', DPKG=root/'dpkg'),
                        patch.object(b, 'trusted', Path.read_bytes), patch.object(b, 'enroll'),
                        patch.object(b, 'output', self.output),
                        patch.object(b.subprocess, 'call', return_value=0),
                        patch.object(b.subprocess, 'check_call', side_effect=self.commands.append)):
            context.start()
            self.addCleanup(context.stop)

    def output(self, command, *args):
        if command == 'apt-cache':
            return 'Candidate: 4.0.0~rc.2.8-1'
        self.assertEqual(command, 'dpkg-query')
        return '\n'.join(f"{p} {'hold' if p == self.holds else 'install'} ok {status}"
                         for p, status in (line.split() for line in self.status.splitlines()))

    def legacy(self):
        files = {}
        for path in (b.SOURCE, b.TOOL, b.APT, b.DPKG):
            path.write_text(path.name)
            files[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        b.CONFIG.write_text(json.dumps({'files': files}))

    def test_profiles_and_no_automatic_upgrades(self):
        b.bootstrap(self.args)
        self.assertEqual(self.commands, [])
        self.status = ''
        for headless, target in ((False, 'wsprrypi'), (True, 'wsprrypi-core')):
            self.args.core_only = headless
            b.bootstrap(self.args)
            self.assertEqual(self.commands[-1][-2:], ['install', target+'=4.0.0~rc.2.8-1'])
            self.assertIn('--no-remove', self.commands[-1])

    def test_managed_profile_conflict_never_changes_packages(self):
        self.args.full = True
        with self.assertRaisesRegex(ValueError, 'change the installed'):
            b.bootstrap(self.args)
        self.status += '\nwsprrypi-web installed'
        self.args.full, self.args.core_only = False, True
        with self.assertRaisesRegex(ValueError, 'change the installed'):
            b.bootstrap(self.args)
        b.enroll.assert_not_called()
        self.assertFalse(self.commands)

    def test_repository_only_never_runs_station_transaction(self):
        self.args.repository_only, self.args.channel = True, 'development'
        with patch.object(b, 'output', side_effect=AssertionError):
            b.bootstrap(self.args)
        b.enroll.assert_called_once_with('development')
        self.assertFalse(self.commands)

    def test_cli_selects_only_station_packages(self):
        self.status = ''
        for option, target in (('--full', 'wsprrypi'), ('--no-web', 'wsprrypi-core'),
                               ('--core-only', 'wsprrypi-core')):
            with patch.object(sys, 'argv', ['bootstrap', option, '--no-rp1', '--channel', 'stable']), \
                    patch.object(b.os, 'geteuid', return_value=0), patch.dict(b.os.environ, {}, clear=True):
                b.main()
            b.enroll.assert_called_with('stable')
            self.assertEqual(self.commands[-1][-1], target+'=4.0.0~rc.2.8-1')
            self.assertFalse(any('rp1' in str(command) for command in self.commands))

    def test_transition_uses_requested_candidate(self):
        self.legacy()
        for target in b.PACKAGES:
            self.status = '\n'.join(p+' installed' for p in b.PACKAGES[:b.PACKAGES.index(target)+1])
            with patch.object(b, 'output', wraps=self.output) as query, \
                    patch.object(b.subprocess, 'check_call') as run:
                run.side_effect = [None, subprocess.CalledProcessError(100, 'download')]
                with self.assertRaises(subprocess.CalledProcessError):
                    b.bootstrap(self.args)
                query.assert_any_call('apt-cache', 'policy', target)
                self.assertEqual(run.call_args.args[0][-2:], [target+'=4.0.0~rc.2.8-1', '--download-only'])
            self.assertTrue(b.APT.exists() and b.DPKG.exists())

    def test_broken_profiles_do_not_report_success(self):
        for self.status in ('wsprrypi-web installed', 'wsprrypi installed',
                            'wsprrypi-core installed\nwsprrypi installed'):
            with self.assertRaisesRegex(ValueError, 'incomplete station'):
                b.bootstrap(self.args)
        b.enroll.assert_not_called()
        self.assertFalse(self.commands)

    def test_incomplete_or_held_station(self):
        self.legacy()
        for status, reason in (('config-files', 'residual'), ('half-configured', 'recovery'),
                               ('unpacked', 'recovery'), ('installed', 'holds')):
            self.status = 'wsprrypi-core '+status
            self.holds = 'wsprrypi-core' if status == 'installed' else ''
            with self.assertRaisesRegex(ValueError, reason):
                b.bootstrap(self.args)
            self.assertTrue(b.APT.exists() and b.DPKG.exists())
        self.assertFalse(self.commands)

    def test_dpkg_selection_and_error_flags(self):
        for status, reason in (('install reinstreq installed', 'recovery'),
                               ('deinstall ok installed', 'pending station removal'),
                               ('hold ok not-installed', 'holds')):
            with patch.object(b, 'output', return_value='wsprrypi-core '+status), \
                    self.assertRaisesRegex(ValueError, reason):
                b.bootstrap(self.args)
        self.holds = 'wsprrypi-core'
        b.bootstrap(self.args)
        b.enroll.assert_not_called()
        self.assertFalse(self.commands)

    def test_change_during_download_preserves_hooks(self):
        self.legacy()
        for reason in ('holds', 'packages changed', 'hooks changed'):
            self.holds, self.status = '', 'wsprrypi-core installed'

            def change(command, reason=reason):
                if '--download-only' in command:
                    if reason == 'holds':
                        self.holds = 'wsprrypi-core'
                    elif reason == 'packages changed':
                        self.status = ''
                    else:
                        b.DPKG.unlink()

            with patch.object(b.subprocess, 'check_call', side_effect=change) as run, \
                    self.assertRaisesRegex(ValueError, reason):
                b.bootstrap(self.args)
            self.assertEqual(run.call_count, 2)
            self.assertTrue(b.APT.exists() and b.TOOL.exists())
            self.assertEqual(b.DPKG.exists(), reason != 'hooks changed')

    def test_gate_before_removal(self):
        self.legacy()
        with patch.object(b.subprocess, 'call', return_value=1), \
                self.assertRaisesRegex(ValueError, 'hook-free'):
            b.bootstrap(self.args)
        (b.ROOT/'transaction.json').touch()
        with self.assertRaisesRegex(ValueError, 'previous package'):
            b.bootstrap(self.args)
        self.assertTrue(b.APT.exists() and b.DPKG.exists())

    def test_failure_and_retry(self):
        self.legacy()
        def fail(command):
            if 'install' in command and '--download-only' not in command:
                self.assertTrue(b.TOOL.exists())
                self.assertFalse(b.APT.exists() or b.DPKG.exists())
                raise subprocess.CalledProcessError(100, command)

        with patch.object(b.subprocess, 'check_call', side_effect=fail), \
                self.assertRaises(subprocess.CalledProcessError):
            b.bootstrap(self.args)
        self.assertTrue(b.TOOL.exists() and b.CONFIG.exists())
        b.bootstrap(self.args)
        self.assertFalse(b.TOOL.exists() or b.CONFIG.exists())
        self.assertTrue(b.SOURCE.exists())

    def test_residual_caller_retains_helper(self):
        self.legacy()
        script = b.INFO/'wsprrypi-web.postrm'
        script.write_text(str(b.TOOL))
        with self.assertRaisesRegex(ValueError, 'still required'):
            b.bootstrap(self.args)
        self.assertTrue(b.TOOL.exists() and b.CONFIG.exists())
        script.unlink()
        b.bootstrap(self.args)
        self.assertFalse(b.TOOL.exists() or b.CONFIG.exists())

    def test_bundle_digest(self):
        digest = hashlib.sha256((SCRIPTS/'station_bootstrap.py').read_bytes()).hexdigest()
        self.assertIn('digest='+digest, (SCRIPTS/'install.sh').read_text())


if __name__ == '__main__':
    unittest.main()
