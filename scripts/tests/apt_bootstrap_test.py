# SPDX-License-Identifier: MIT
"""Top-level fresh install ordering with no host package or hardware access."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apt_enrollment as apt


class Bootstrap(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.config = dict(web='enabled', rp1='auto', suite='trixie', arch='arm64',
                           files={str(apt.FIRST_TOOL): apt.FIRST_SHA})
        self.config.update(repo='https://candidate.invalid', channel='testing')
        self.archive = b'provider'
        self.index_digest = hashlib.sha256(self.archive).hexdigest()
        glob = Path.glob
        digest = apt.file_digest
        self.model = b'Raspberry Pi 5 Model B Rev 1.1'
        self.policy = 'eligible'
        self.missing = {'dkms', 'gcc-aarch64-linux-gnu'}
        self.events = []
        self.failure = None
        self.digest = apt.FIRST_SHA
        for job in (
            patch.multiple(apt, ROOT=root, PENDING=root/'pending', RESUME=root/'resume',
                           contents=Mock(side_effect=lambda p: json.dumps(self.config)),
                           verify_enrollment=Mock(), installed_application=Mock(return_value={}),
                           removed_services=Mock(return_value={}), application_ownership=Mock(),
                           platform=Mock(side_effect=lambda: (self.config['suite'], self.config['arch'])),
                           offline_image=Mock(return_value=False), require_active_driver_policy=Mock(),
                           verify_build_tree=Mock(), authenticate=Mock(wraps=apt.authenticate),
                           incoming_provider_policy=Mock(wraps=apt.incoming_provider_policy), verify_file=Mock(),
                           run=Mock(side_effect=self.output),
                           file_digest=Mock(side_effect=lambda p: self.digest if p == apt.FIRST_TOOL else digest(p))),
            patch.object(apt.shutil, 'which', return_value='/usr/bin/aarch64-linux-gnu-gcc'),
            patch.object(apt.os.path, 'lexists', return_value=False),
            patch.object(apt.os, 'uname', return_value=Mock(release='6.18.65+rpt-rpi-2712')),
            patch.object(Path, 'glob', lambda p, pat: glob(p, pat) if root in p.parents else []),
            patch.object(Path, 'read_bytes', lambda p: self.model),
            patch.object(apt.subprocess, 'run', side_effect=self.command),
            patch.dict(apt.os.environ, {}, clear=True),
        ):
            job.start()
            self.addCleanup(job.stop)

    def output(self, *args):
        if args[0] == 'dpkg-deb':
            return {'Package':apt.DRIVER, 'Version':'2.0.6-1', 'Architecture':'all'}[args[-1]]
        if args[:2] == ('apt-get', 'indextargets'):
            return (f"{self.config['repo']}/dists/{self.config['suite']}/testing/binary-{self.config['arch']}"
                    "/Packages /index yes")
        if args == ('/usr/lib/apt/apt-helper', 'cat-file', '/index'):
            return (f'Package: {apt.DRIVER}\nVersion: 2.0.6-1\nArchitecture: all\n'
                    f'SHA256: {self.index_digest}\n')
        self.assertEqual(args[-1], 'policy')
        return self.policy

    def command(self, args, **kwargs):
        if args[0] == 'dpkg-query':
            absent = args[-1] in self.missing
            return subprocess.CompletedProcess(args, int(absent), '' if absent else 'installed')
        self.assertTrue(kwargs['check'])
        if args[:2] == ['apt-get', 'download']:
            self.assertEqual(args[2:], [apt.DRIVER])
            (Path(kwargs['cwd'])/'rp1-gpclk-dkms_2.0.6-1_all.deb').write_bytes(self.archive)
            event = 'download'
        elif args[:2] == ['dpkg-deb', '-x']:
            self.assertEqual(apt.file_digest(args[2]), self.index_digest)
            return
        elif args[0] == 'dkms':
            self.assertEqual(args, ['dkms', 'status', '-m', apt.DRIVER])
            event = 'inventory'
        else:
            self.assertEqual(args[:4], ['apt-get', '-y', '--no-remove', 'install'])
            event = tuple(args[4:])
        self.events.append(event)
        if event == self.failure:
            raise subprocess.CalledProcessError(100, args)
        if isinstance(event, tuple):
            self.missing.difference_update(event)

    def test_full_missing(self):
        apt.fresh_install('full')
        self.assertEqual(self.events, ['download', ('dkms',), 'inventory', ('wsprrypi',)])
        apt.authenticate.assert_called_once()
        apt.shutil.which.assert_not_called()

    def test_mixed_v8_installs_cross_compiler_before_station(self):
        self.config['arch'] = 'armhf'
        apt.os.uname.return_value.release = '6.18.65+rpt-rpi-v8'
        headers = 'linux-headers-6.18.65+rpt-rpi-v8'
        self.missing.add(headers)
        apt.fresh_install('full')
        self.assertEqual(self.events, ['download', ('dkms', headers, 'gcc-aarch64-linux-gnu'),
                                       'inventory', ('wsprrypi',)])

    def test_mixed_compiler_failure_and_retry(self):
        self.config.update(arch='armhf', web='disabled')
        self.missing = {'gcc-aarch64-linux-gnu'}
        self.failure = ('gcc-aarch64-linux-gnu',)
        with self.assertRaisesRegex(ValueError, 'prerequisite'):
            apt.fresh_install('core')
        self.assertEqual(self.events, ['download', self.failure])
        self.failure = None
        apt.fresh_install('core')
        self.assertEqual(self.events[2:], ['download', ('gcc-aarch64-linux-gnu',), 'inventory', (apt.CORE,)])

    def test_mixed_broken_compiler_package(self):
        self.config['arch'] = 'armhf'
        self.missing.clear()
        apt.shutil.which.return_value = None
        with self.assertRaisesRegex(ValueError, 'aarch64-linux-gnu-gcc'):
            apt.fresh_install('full')
        apt.shutil.which.assert_called_once_with('aarch64-linux-gnu-gcc')
        self.assertEqual(self.events, ['download'])

    def test_headless_present_mixed(self):
        self.config.update(web='disabled', arch='armhf')
        self.model = b'Raspberry Pi Compute Module 5'
        self.missing.clear()
        apt.fresh_install('core')
        self.assertEqual(self.events, ['download', 'inventory', (apt.CORE,)])

    def test_missing_tools_and_exact_headers(self):
        self.missing = {'git', 'linux-headers-6.18.65+rpt-rpi-2712'}
        apt.fresh_install('full')
        self.assertEqual(self.events[1], ('git', 'linux-headers-6.18.65+rpt-rpi-2712'))

    def test_interruption_retry(self):
        self.failure = ('dkms',)
        with self.assertRaisesRegex(ValueError, 'DKMS'):
            apt.fresh_install('full')
        self.assertEqual(self.events, ['download', ('dkms',)])
        self.failure = None
        apt.fresh_install('full')
        self.assertEqual(self.events[2:], ['download', ('dkms',), 'inventory', ('wsprrypi',)])

    def test_deferred_and_retained_provider(self):
        self.policy = 'deferred'
        with self.assertRaisesRegex(ValueError, 'policy'):
            apt.fresh_install('full')
        self.policy = 'eligible'
        apt.os.path.lexists.side_effect = lambda p: str(p).endswith('/provider-installation.json')
        with self.assertRaisesRegex(ValueError, 'existing provider'):
            apt.fresh_install('full')
        self.assertEqual(self.events, ['download', 'download'])

    def test_broken_inventory(self):
        self.failure = 'inventory'
        with self.assertRaisesRegex(ValueError, 'inventory'):
            apt.fresh_install('full')
        self.assertEqual(self.events, ['download', ('dkms',), 'inventory'])

    def test_helper_binding(self):
        for files, digest in (({}, apt.FIRST_SHA), ({str(apt.FIRST_TOOL): 'bad'}, 'bad'),
                              ({str(apt.FIRST_TOOL): apt.FIRST_SHA}, 'bad')):
            self.config['files'] = files
            self.digest = digest
            self.events.clear()
            with self.assertRaisesRegex(ValueError, 'apt_first_install'):
                apt.fresh_install('full')
            self.assertEqual(self.events, ['download'])

    def test_bookworm_mixed_inactive_skips_compiler(self):
        self.config.update(suite='bookworm', arch='armhf')
        self.policy = 'inactive'
        apt.shutil.which.return_value = None
        apt.fresh_install('full')
        self.assertEqual(self.events, ['download', ('wsprrypi',)])
        apt.shutil.which.assert_not_called()

    def test_inactive(self):
        self.config['arch'] = 'armhf'
        self.config['files'] = {}
        self.policy = 'inactive'
        apt.fresh_install('full')
        self.config['rp1'] = 'disabled'
        apt.fresh_install('full')
        self.config['rp1'] = 'auto'
        self.model = b'Raspberry Pi 4 Model B'
        apt.fresh_install('full')
        self.assertEqual(self.events, ['download'] + [('wsprrypi',)]*3)

    def test_existing_or_wrong_profile(self):
        with self.assertRaisesRegex(ValueError, 'profile'):
            apt.fresh_install('core')
        apt.installed_application.return_value = {apt.CORE:'1'}
        with self.assertRaisesRegex(ValueError, 'fresh station'):
            apt.fresh_install('full')
        self.assertFalse(self.events)

    def test_concurrent_install_refused_after_prerequisites(self):
        apt.installed_application.side_effect = [{}, {apt.CORE:'1'}]
        with self.assertRaisesRegex(ValueError, 'fresh station'):
            apt.fresh_install('full')
        self.assertEqual(self.events, ['download', ('dkms',), 'inventory'])

    def test_unconfigured_after_success(self):
        with patch.object(apt, 'missing_provider_packages', return_value=['dkms']):
            with self.assertRaisesRegex(ValueError, 'unconfigured'):
                apt.fresh_install('full')
        self.assertEqual(self.events, ['download', ('dkms',)])

    def test_enrollment_only_records_helper_without_install(self):
        fingerprint = 'A'*40
        listing = 'pub:\nfpr:::::::::'+fingerprint+'\n' + 'sub:u::::::::::s\n'*2
        digest = hashlib.sha256(self.model).hexdigest()
        with patch.object(apt, 'FIRST_SHA', digest), patch.object(apt, 'lock'), \
             patch.object(apt, 'write') as write, patch.object(apt, 'install_archive_key'), \
             patch.object(Path, 'exists', lambda p: p == Path(apt.__file__).with_name(apt.FIRST_TOOL.name)), \
             patch.object(Path, 'read_text', return_value='a'*32), \
             patch.object(apt, 'run', side_effect=[listing, '']), \
             patch.object(apt.subprocess, 'check_output', return_value=b'key'), \
             patch.object(apt.subprocess, 'run') as execute:
            apt.enrollment('https://candidate.invalid', Path('key'), fingerprint,
                           archive=Path('archive'), digest='b'*64)
        files = {call.args[0]:call.args[1] for call in write.call_args_list}
        self.assertEqual(files[apt.FIRST_TOOL], self.model)
        self.assertEqual(json.loads(files[apt.CONFIG])['files'][str(apt.FIRST_TOOL)], digest)
        self.assertEqual([call.args[0][0] for call in execute.call_args_list], ['gpg', 'systemctl'])
        apt.authenticate.assert_not_called()

    def test_refuse_nested_or_untrusted(self):
        with patch.dict(apt.os.environ, DPKG_FRONTEND_LOCKED='1'):
            with self.assertRaisesRegex(ValueError, 'outside'):
                apt.fresh_install('full')
        self.assertFalse(self.events)
        self.archive = b'changed after indexing'
        with self.assertRaisesRegex(ValueError, 'authenticated package index'):
            apt.fresh_install('full')
        apt.incoming_provider_policy.assert_not_called()
        self.assertEqual(self.events, ['download'])


if __name__ == '__main__':
    unittest.main()
