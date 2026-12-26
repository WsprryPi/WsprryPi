# SPDX-License-Identifier: MIT
"""Test the hook retirement boundary without running any package command."""
from argparse import Namespace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import station_bootstrap as b


class Bootstrap(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.args = Namespace(no_web=False, repository_only=False)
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
        return {'dpkg-query':self.status, 'apt-mark':self.holds,
                'apt-cache':'Candidate: 4.0.0~rc.2.8-1'}[command]

    def legacy(self):
        files = {}
        for path in (b.SOURCE, b.TOOL, b.APT, b.DPKG):
            path.write_text(path.name)
            files[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        b.CONFIG.write_text(json.dumps(dict(files=files)))

    def test_profiles_and_no_automatic_upgrades(self):
        b.bootstrap(self.args)
        self.assertEqual(self.commands, [])
        self.status = ''
        for headless, target in ((False, 'wsprrypi'), (True, 'wsprrypi-core')):
            self.args.no_web = headless
            b.bootstrap(self.args)
            self.assertEqual(self.commands[-1][-2:], ['install', target+'=4.0.0~rc.2.8-1'])
            self.assertIn('--no-remove', self.commands[-1])

    def test_transition_uses_requested_candidate(self):
        self.legacy()
        for target in b.PACKAGES:
            self.status = target+' installed'
            with patch.object(b, 'output', wraps=self.output) as query:
                with patch.object(b.subprocess, 'check_call') as run:
                    run.side_effect = [None, subprocess.CalledProcessError(100, 'download')]
                    with self.assertRaises(subprocess.CalledProcessError):
                        b.bootstrap(self.args)
                    query.assert_any_call('apt-cache', 'policy', target)
                    self.assertEqual(run.call_args.args[0][-2:], [target+'=4.0.0~rc.2.8-1', '--download-only'])
            self.assertTrue(b.APT.exists() and b.DPKG.exists())

    def test_incomplete_or_held_station(self):
        self.legacy()
        for status in ('config-files', 'half-configured', 'unpacked', 'installed'):
            self.status = 'wsprrypi-core '+status
            self.holds = 'wsprrypi-core'
            with self.assertRaises(ValueError):
                b.bootstrap(self.args)
            self.assertTrue(b.APT.exists() and b.DPKG.exists())
        self.assertFalse(self.commands)

    def test_gate_before_removal(self):
        self.legacy()
        with patch.object(b.subprocess, 'call', return_value=1):
            with self.assertRaisesRegex(ValueError, 'hook-free'):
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

        with patch.object(b.subprocess, 'check_call', side_effect=fail):
            with self.assertRaises(subprocess.CalledProcessError):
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
