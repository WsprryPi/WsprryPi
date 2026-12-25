# SPDX-License-Identifier: MIT
"""Hardware-free RC installer policy, pinned bundle and APT orchestration."""
from argparse import Namespace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import apt_enrollment as e
import station_bootstrap as b


class Bootstrap(unittest.TestCase):
    def setUp(self):
        self.args = Namespace(no_web=False, no_rp1=False, repository_only=False)
        self.cell = ('trixie', 'arm64')
        self.files = set()
        self.config = dict(channel='testing', suite='trixie', arch='arm64',
                           repo=e.PRODUCTION_REPO, fingerprint=e.PRODUCTION_PRIMARY,
                           web='enabled', rp1='auto', insights_channel='development')
        self.installed = {}
        self.driver = None
        self.apt = Mock(wraps=e)
        for name in ('CONFIG', 'SOURCE', 'APT', 'DPKG', 'PENDING', 'DRIVER_DRAFT', 'RESUME',
                     'REBOOT_NOTICE', 'OLD_BINARY', 'DRIVER', 'DRIVER_RELEASE', 'PRODUCTION_REPO',
                     'PRODUCTION_PRIMARY', 'CHANNELS', 'CORE', 'WEB', 'PREDECESSOR', 'COMPANIONS',
                     'UNITS', 'RUNTIME', 'NAMES', 'BOOTSTRAP_SHA256'):
            setattr(self.apt, name, getattr(e, name))
        self.apt.platform.return_value = self.cell
        self.apt.contents.side_effect = lambda path: json.dumps(self.config).encode()
        self.apt.run.return_value = ''
        self.apt.installed_application.side_effect = lambda: self.installed
        self.apt.removed_services.return_value = {}
        self.apt.missing_provider_packages.return_value = []
        for name in ('verify_enrollment', 'application_ownership', 'check_fresh_station',
                     'check_joint_holds', 'enrollment', 'verify_script_station',
                     'verify_takeover_profile', 'verify_file', 'fresh_install'):
            setattr(self.apt, name, Mock())
        for name, replacement in [('os.path.lexists', self.files.__contains__),
                                  ('installed', lambda name: self.driver),
                                  ('run_apt', Mock()), ('preflight_index', Mock()),
                                  ('verify_candidates', Mock()), ('fetch', Mock())]:
            ctx = patch('station_bootstrap.'+name, replacement)
            ctx.start()
            self.addCleanup(ctx.stop)

    def inspect(self):
        return b.inspect_station(self.apt, self.args, self.cell)

    def invoke(self):
        b.bootstrap(self.apt, self.args, SCRIPTS)

    def test_fresh_profiles_and_optout(self):
        self.assertEqual(self.inspect()[:4], ('fresh','full','enabled','auto'))
        self.args.no_web = self.args.no_rp1 = True
        self.assertEqual(self.inspect()[:4], ('fresh','core','disabled','disabled'))

    def test_fresh_order(self):
        events = []
        self.apt.enrollment.side_effect = lambda *a,**kw: events.append(kw['channel'])
        b.run_apt.side_effect = lambda *a: events.append(a[-1])
        versions = dict.fromkeys((*e.APPLICATION,e.DRIVER,'picotool'), 'release')
        def fresh(profile):
            events.append(profile)
            self.installed = dict.fromkeys(e.APPLICATION, 'release')
            self.driver = 'release'
        self.apt.fresh_install.side_effect = fresh
        self.apt.run.side_effect = ['', 'Inst rp1-gpclk-dkms (release repo)\nInst picotool (release repo)']
        b.verify_candidates.return_value = versions
        with patch.object(e.PENDING.__class__, 'exists', return_value=False):
            self.invoke()
        self.assertEqual(events, ['testing','update','full'])

    def test_repository_only(self):
        self.args.repository_only = True
        self.invoke()
        self.apt.fresh_install.assert_not_called()
        b.verify_candidates.assert_not_called()
        self.assertEqual(b.run_apt.call_count, 1)
        self.files.add(e.OLD_BINARY)
        with self.assertRaisesRegex(ValueError, 'mandatory conversion'):
            self.invoke()
        self.assertEqual(self.apt.enrollment.call_count, 1)

    def test_existing_apt_noop(self):
        self.files.update((e.CONFIG,e.SOURCE))
        self.config.update(channel='stable')
        for names in ((e.CORE,), (e.CORE,e.WEB), e.APPLICATION):
            self.installed = dict.fromkeys(names, 'held.local1')
            self.invoke()
        self.apt.enrollment.assert_not_called()
        b.run_apt.assert_not_called()
        self.args.no_web = True
        with self.assertRaisesRegex(ValueError, 'Profile conflict'):
            self.inspect()

    def test_preserve_channel_and_retained_profile(self):
        self.files.update((e.CONFIG,e.SOURCE))
        self.apt.removed_services.return_value = {e.CORE: {}}
        self.assertEqual(self.inspect()[:2], ('restore','core'))
        self.config.update(channel='stable')
        with self.assertRaisesRegex(ValueError, 'requires testing'):
            self.invoke()
        self.args.repository_only = True
        self.invoke()
        self.apt.enrollment.assert_not_called()

    def test_partial_source_and_changed_subscription(self):
        self.files.add(e.CONFIG)
        self.config['files'] = {str(e.SOURCE): 'digest'}
        self.assertEqual(self.inspect()[0], 'fresh')
        self.apt.verify_enrollment.assert_called_once_with(dict(self.config, files={}))
        self.files.add(e.SOURCE)
        self.apt.contents.side_effect = [json.dumps(self.config), json.dumps(dict(self.config, channel='stable'))]
        with self.assertRaisesRegex(ValueError, 'enrollment changed'):
            self.invoke()
        self.apt.enrollment.assert_not_called()

    def test_prevent_mismatched_installed_dependency(self):
        b.verify_candidates.return_value = {e.DRIVER:'2.0.6-1', 'picotool':'2.3.1'}
        with self.assertRaisesRegex(ValueError, 'would retain'):
            self.invoke()
        self.apt.fresh_install.assert_not_called()

    def test_hold_refuses_before_enrollment(self):
        self.apt.check_joint_holds.side_effect = ValueError('held')
        with self.assertRaisesRegex(ValueError, 'held'):
            self.invoke()
        self.apt.enrollment.assert_not_called()

    def test_pending_foreign_and_driver(self):
        for path in (e.PENDING, e.RESUME, e.REBOOT_NOTICE, e.DRIVER_DRAFT, e.SOURCE, e.APT, e.DPKG):
            self.files.add(path)
            with self.assertRaises(ValueError):
                self.invoke()
            self.files.clear()
        self.driver = '1.1.5-1'
        with self.assertRaisesRegex(ValueError, 'original owner'):
            self.invoke()
        self.driver = None
        self.installed = {e.CORE: '1'}
        with self.assertRaisesRegex(ValueError, 'ownership'):
            self.invoke()
        self.apt.enrollment.assert_not_called()

    def test_bridge_and_dormant_web(self):
        self.files.update(e.PREDECESSOR)
        self.apt.file_digest.return_value = 'unknown'
        with self.assertRaisesRegex(ValueError, 'v4.0.0-rc.2.3'):
            self.invoke()
        self.apt.file_digest.return_value = b.BRIDGES[self.cell][0]
        for args, profile in (('--no-web','core'), ('','full')):
            self.apt.legacy_services.return_value = {e.UNITS[1]:dict(arguments=args), e.UNITS[2]:{}}
            self.assertEqual(self.inspect()[:4], ('convert',profile,'preserve','disabled'))
        self.files.add(e.RUNTIME/'runtime_reconcile.py')
        with self.assertRaisesRegex(ValueError, 'worker'):
            self.inspect()

    def test_companion_identity(self):
        self.files.update(e.PREDECESSOR)
        self.files.update((e.RUNTIME/'runtime_reconcile.py', e.RUNTIME/'route_application.py'))
        self.apt.legacy_services.return_value = {e.UNITS[1]:dict(arguments=''), e.UNITS[2]:{}}
        self.apt.file_digest.side_effect = lambda path: (b.BRIDGES[self.cell][0] if path == e.OLD_BINARY
            else e.file_digest(SCRIPTS/path.name) if path.parent == e.RUNTIME else 'unit')
        self.assertEqual(self.inspect()[0], 'convert')
        original = self.apt.file_digest.side_effect
        for name in ('route_application.py', 'runtime_reconcile.py', 'rp1_gpclk_dkms_install.py'):
            self.apt.file_digest.side_effect = lambda path: 'foreign' if path.name == name else original(path)
            with self.assertRaises(ValueError):
                self.invoke()
        self.apt.enrollment.assert_not_called()

    def test_stop_before_changes(self):
        b.preflight_index.side_effect = ValueError('stale feed')
        with self.assertRaisesRegex(ValueError, 'stale'):
            self.invoke()
        self.apt.enrollment.assert_not_called()
        b.run_apt.assert_not_called()

    def test_migration_dependency_boundary(self):
        self.apt.run.side_effect = ['Inst dkms (1)\nInst wsprrypi-core (1)', 'Inst rp1-gpclk-dkms (1)']
        with self.assertRaisesRegex(ValueError, 'isolate'):
            b.migrate(self.apt,'core',dict.fromkeys((e.CORE,e.DRIVER,'picotool'),'1'))
        b.run_apt.assert_not_called()


class Bundle(unittest.TestCase):
    def test_pins(self):
        script = (SCRIPTS/'install.sh').read_text()
        digest = hashlib.sha256((SCRIPTS/'station_bootstrap.py').read_bytes()).hexdigest()
        self.assertIn('digest='+digest, script)
        for name, sha in b.PINS.items():
            self.assertEqual(e.file_digest(SCRIPTS/name), sha)
        self.assertEqual(len(b.reviewed(SCRIPTS)), 13)

    def test_reject_download_before_execution(self):
        with tempfile.TemporaryDirectory() as d, patch.object(subprocess, 'check_output', return_value=b'wrong'):
            path = Path(d)/'helper'
            with self.assertRaisesRegex(ValueError, 'digest'):
                b.fetch(path,'https://example.invalid','0'*64)
            self.assertFalse(path.exists())

    def test_reject_wrong_revision(self):
        apt = Mock(wraps=e)
        apt.CORE, apt.DRIVER = e.CORE, e.DRIVER
        apt.run.return_value = 'Candidate: 4.0.0~rc.2.7-1+trixie.3'
        with self.assertRaisesRegex(ValueError, 'Expected'):
            b.verify_candidates(apt,dict(suite='trixie',arch='armhf'),'core',SCRIPTS)
        apt.authenticate.assert_not_called()


if __name__ == '__main__':
    unittest.main()
