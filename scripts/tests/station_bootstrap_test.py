# SPDX-License-Identifier: MIT
"""Test the hook retirement boundary without running any package command."""
import hashlib
import io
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
        self.args = Namespace(no_rp1=False, full=False, core_only=False, channel=None, repository_only=False)
        self.status = 'wsprrypi-core installed'
        self.holds = 'rp1-gpclk-dkms'
        self.commands = []
        self.kernel = '6.12.1+rpt-rpi-2712'
        (root/'lib/modules'/self.kernel).mkdir(parents=True)
        self.platform = ('trixie', 'arm64')
        self.provider = 'eligible'
        self.version = '3.0.0-1'
        for context in (patch.object(b, 'platform_info', side_effect=lambda: self.platform),
                        patch.object(b.os, 'uname', return_value=Namespace(release=self.kernel)),
                        patch.multiple(b, SYSTEM=root, DEVICE_TREE=root, ROOT=root, INFO=root, CONFIG=root/'enrollment.json',
                                       SOURCE=root/'source', TOOL=root/'tool', RETIRED=(),
                                       APT=root/'apt', DPKG=root/'dpkg'),
                        patch.object(b, 'trusted', Path.read_bytes), patch.object(b, 'enroll', return_value=None),
                        patch.object(b, 'output', self.output),
                        patch.object(b.subprocess, 'call', return_value=0),
                        patch.object(b.subprocess, 'check_call', side_effect=self.commands.append)):
            context.start()
            self.addCleanup(context.stop)

    def output(self, command, *args):
        if command == 'apt-get':
            self.assertIn('--simulate', args)
            return getattr(self, 'plan', '')
        if command == '/usr/bin/python3':
            return self.provider
        if command == 'apt-cache' and args[-1] == b.DRIVER:
            return 'Candidate: '+self.version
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

    def test_node_components_preserve_subscriptions(self):
        for channel, base in b.CHANNELS.items():
            original = base + ' insights-testing'
            expected = original + {'stable': ' node', 'testing': ' node node-testing',
                                   'development': ' node node-testing node-development'}[channel]
            self.assertEqual(b.node_source(original, None), expected)
            self.assertEqual(b.node_source(expected, channel), expected)
        for invalid in ('main node-testing', 'main node node-testing', 'main testing node',
                        'main development', 'main testing testing', 'main node node'):
            with self.assertRaises(ValueError):
                b.node_source(invalid, None)
        with self.assertRaisesRegex(ValueError, 'Existing channel differs'):
            b.node_source('main testing insights-development', 'development')

    def test_legacy_source_changes_only_after_success(self):
        self.legacy()
        original = b.SOURCE.read_text()
        b.enroll.return_value = original, 'reviewed'
        other = b.ROOT/'other.list'
        other.write_text('unrelated')
        def fail(cmd):
            staged = Path(cmd[2].split('=', 1)[1])
            self.assertEqual((staged/b.SOURCE.name).read_text(), 'reviewed')
            self.assertEqual((staged/other.name).read_text(), 'unrelated')
            self.assertEqual(b.SOURCE.read_text(), original)
            if 'install' in cmd and '--download-only' not in cmd:
                raise subprocess.CalledProcessError(100, cmd)
        with patch.object(b.subprocess, 'check_call', side_effect=fail), self.assertRaises(subprocess.CalledProcessError):
            b.bootstrap(self.args)
        self.assertEqual(b.SOURCE.read_text(), original)
        self.assertTrue(b.CONFIG.exists() and b.TOOL.exists())
        self.assertFalse(list(b.ROOT.glob('.wsprrypi-*')))
        self.pi5()
        with patch.object(sys, 'stderr', io.StringIO()) as err:
            b.bootstrap(self.args)
        self.assert_guide(err.getvalue())
        self.assertEqual(b.SOURCE.read_text(), 'reviewed')
        self.assertFalse(b.CONFIG.exists() or b.TOOL.exists())
        self.assertEqual(other.read_text(), 'unrelated')

    def test_existing_repository_only_cannot_opt_in(self):
        self.legacy()
        self.args.repository_only = True
        b.enroll.return_value = b.SOURCE.read_text(), 'reviewed'
        b.bootstrap(self.args)
        self.assertEqual(b.SOURCE.read_text(), b.SOURCE.name)
        self.assertFalse(self.commands)
        self.assertTrue(b.APT.exists() and b.DPKG.exists())

    def test_profiles_and_no_automatic_upgrades(self):
        b.bootstrap(self.args)
        self.assertEqual(self.commands, [])
        self.status = ''
        for headless, target in ((False, 'wsprrypi'), (True, 'wsprrypi-core')):
            self.args.core_only = headless
            b.bootstrap(self.args)
            self.assertEqual(self.commands[-1][-2:], ['install', target+'=4.0.0~rc.2.8-1'])
            self.assertIn('--no-remove', self.commands[-1])

    def test_time_daemon_plan(self):
        self.status = ''
        swap = 'Remv systemd-timesyncd [252]\nInst chrony (4.3 Debian)'
        for plan in ('Remv systemd-timesyncd', swap.replace('systemd-timesyncd', 'ntpsec'),
                     swap + '\nRemv unrelated', swap.replace('Remv', 'Purg'),
                     swap.replace('chrony', 'chrony-extra')):
            self.plan = plan
            with self.assertRaises(ValueError):
                b.bootstrap(self.args)
            self.assertFalse(any('install' in cmd for cmd in self.commands))
        self.plan = swap
        for headless in (True, False):
            self.args.core_only = headless
            b.bootstrap(self.args)
            command = self.commands[-1]
            self.assertNotIn('--no-remove', command)
            self.assertTrue(any('DPkg::Pre-Install-Pkgs::=' in arg for arg in command))
            self.assertIn('--no-purge', command)
            hook = next(arg for arg in command if arg.startswith('DPkg::Pre-Install-Pkgs::='))
            guard = hook.split('=', 1)[1].split()[0]
            self.assertIn(f'DPkg::Tools::Options::{guard}::Version=2', command)
            self.assertNotEqual(guard, '/usr/bin/python3')
            self.assertFalse(b.os.path.lexists(guard))

    def test_locked_transaction_rechecks_removals(self):
        header = 'VERSION 2\nAPT::Architecture=arm64\n\n'
        remove = 'systemd-timesyncd 252 > - **REMOVE**\n'
        install = 'chrony - < 4.3 /tmp/chrony.deb\n'
        valid = header + remove + install
        b.check_transaction(io.StringIO(valid + 'chrony 4.3 = 4.3 **CONFIGURE**\n'))
        for changed in (header + remove, header + install, valid + 'other 1 > - **REMOVE**\n',
                        valid.replace('timesyncd', 'other'), valid.replace('VERSION 2', 'VERSION 1'),
                        valid.replace(' - <', ' 4.2 <'), valid + install,
                        valid.replace('252 > -', '- > -'), valid.replace(' - <', ' - >'),
                        valid + 'malformed\n'):
            with self.assertRaises(ValueError):
                b.check_transaction(io.StringIO(changed))

    def test_legacy_refusal_preserves_hooks(self):
        self.legacy()
        self.plan = 'Remv systemd-timesyncd [252]\nRemv unrelated [1]\nInst chrony (4.3 Debian)'
        with self.assertRaisesRegex(ValueError, 'Only replacement'):
            b.bootstrap(self.args)
        self.assertTrue(all(p.exists() for p in (b.APT, b.DPKG, b.TOOL, b.CONFIG)))
        self.assertFalse(any('install' in cmd for cmd in self.commands))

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

    def pi5(self, model=b'Raspberry Pi 5 Model B Rev 1.0', ids=b'raspberrypi,5-model-b\0brcm,bcm2712\0'):
        (b.DEVICE_TREE/'model').write_bytes(model+b'\0')
        (b.DEVICE_TREE/'compatible').write_bytes(ids)

    def test_advisory_identity_and_order(self):
        self.status = ''
        for model, ids in (
            (b'Raspberry Pi 5', b'raspberrypi,5-model-b\0brcm,bcm2712\0'),
            (b'Raspberry Pi Compute Module 5 Lite Rev 1.1', b'raspberrypi,5-compute-module\0brcm,bcm2712d0\0'),
        ):
            self.pi5(model, ids)
            with patch.object(sys, 'stderr', io.StringIO()) as err, patch.object(sys, 'stdout', io.StringIO()) as out:
                def check(cmd):
                    if 'install' in cmd:
                        self.assertEqual(err.getvalue().count('Details follow installation.'), 1)
                        self.assertNotIn('Radio output', err.getvalue())
                        raise subprocess.CalledProcessError(100, cmd)
                with patch.object(b.subprocess, 'check_call', side_effect=check), self.assertRaisesRegex(ValueError, 'RP1 setup failed'):
                    b.bootstrap(self.args)
                self.assertEqual(out.getvalue(), '')
                self.assertIn('The RP1 driver is optional for an external Si5351 system.', err.getvalue())
                self.assertNotIn('https://', err.getvalue())
                self.assertNotIn('Radio output', err.getvalue())
                board = 'Compute Module 5' if b'Compute' in model else 'Raspberry Pi 5'
                with patch.object(sys, 'stderr', io.StringIO()) as success:
                    b.bootstrap(self.args)
                self.assert_guide(success.getvalue(), board)

    def assert_guide(self, text, board='Raspberry Pi 5'):
        self.assertEqual(text.count('Details follow installation.'), 1)
        self.assertEqual(text.count(f'{board} detected - Radio output'), 1)
        self.assertLess(text.index('Details follow installation.'), text.index('Radio output'))
        self.assertEqual(text.count('https://pidocs.wsprrypi.net/devel/Advanced_Operations/rp1_gpclk.html'), 1)
        prose = ' '.join(text.split())
        self.assertIn('driver is optional and can stay installed and idle', prose)
        self.assertNotIn('install the driver later', prose)
        guide = text[text.index('==='):].splitlines()
        # Leave room for the prompt, including a wrapped URL on a narrow terminal.
        self.assertLessEqual(sum((len(line) // 48) + 1 for line in guide), 23)
        for line in text.splitlines():
            self.assertLessEqual(len(line), 79 if line.startswith(('https://', 'The RP1 driver is optional')) else 47)

    def test_rp1_install_order_and_headers(self):
        self.pi5()
        self.status = ''
        for name in ('6.12.2+rpt-rpi-2712', '6.12.2+rpt-rpi-v8', '6.12.2+rpt-rpi-v7', 'custom'):
            (b.SYSTEM/'lib/modules'/name).mkdir()
        # An unrelated WSPR receiver is not a legacy WsprryPi station.
        (b.SYSTEM/'var/log/wsprdaemon').mkdir(parents=True)
        for core in (False, True):
            self.commands.clear()
            self.args.core_only = core
            with patch.object(sys, 'stderr', io.StringIO()) as err:
                b.bootstrap(self.args)
            update, prerequisites, driver, station = self.commands
            self.assertEqual(update[-1], 'update')
            self.assertEqual([x for x in prerequisites if x.startswith('linux-headers-')], [
                'linux-headers-'+self.kernel, 'linux-headers-6.12.2+rpt-rpi-2712',
                'linux-headers-6.12.2+rpt-rpi-v8', 'linux-headers-rpi-2712', 'linux-headers-rpi-v8'])
            for tool in ('make','gcc-aarch64-linux-gnu','device-tree-compiler','dkms'):
                self.assertIn(tool, prerequisites)
            for cmd in (prerequisites, driver):
                self.assertIn('--no-remove', cmd)
            self.assertEqual(driver[-1], 'rp1-gpclk-dkms=3.0.0-1')
            self.assertTrue(station[-1].startswith(('wsprrypi-core' if core else 'wsprrypi')+'='))
            self.assertIn('RP1 installed. Restart', err.getvalue())

    def test_skip_existing_and_unsupported(self):
        self.pi5()
        for status, platform, marker in (
            ('rp1-gpclk-dkms installed', ('trixie','arm64'), None),
            ('wsprrypi-core config-files', ('trixie','arm64'), None),
            ('', ('bookworm','armhf'), None),
            ('', ('trixie','arm64'), 'usr/local/etc/wspr.ini'),
            ('', ('trixie','arm64'), 'usr/local/bin/wsprrypi'),
            ('', ('trixie','arm64'), 'var/lib/wsprrypi'),
            ('', ('trixie','arm64'), 'etc/rp1-gpclk-dkms/disable-dkms')):
            self.commands.clear()
            self.status, self.platform = status, platform
            if marker:
                path = b.SYSTEM/marker
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            with patch.object(sys, 'stderr', io.StringIO()) as err:
                b.bootstrap(self.args)
            self.assertEqual(len(self.commands), 2)
            self.assertNotIn('RP1 installed.', err.getvalue())
            if marker:
                path.unlink()

    def test_platform_and_retry_boundaries(self):
        self.pi5()
        self.status = ''
        self.platform = ('trixie','armhf')
        original = self.output
        def multiarch(cmd, *args):
            if cmd == 'dpkg' and args == ('--print-foreign-architectures',):
                return 'arm64'
            return original(cmd, *args)
        with patch.object(b, 'output', side_effect=multiarch), patch.object(sys, 'stderr', io.StringIO()):
            b.bootstrap(self.args)
        self.assertIn('linux-headers-rpi-2712:arm64', self.commands[1])
        self.commands.clear()
        self.platform = ('bookworm','arm64')
        with patch.dict(b.os.environ, SYSTEMD_OFFLINE='1'), patch.object(sys, 'stderr', io.StringIO()):
            b.bootstrap(self.args)
        self.assertEqual(len(self.commands), 2)
        self.commands.clear()
        with patch.object(b.os, 'uname', return_value=Namespace(release='custom')), patch.object(sys, 'stderr', io.StringIO()):
            b.bootstrap(self.args)
        self.assertEqual(len(self.commands), 2)
        self.commands.clear()
        def changed(cmd):
            self.commands.append(cmd)
            if 'dkms' in cmd:
                self.status = 'rp1-gpclk-dkms installed'
        with patch.object(b.subprocess, 'check_call', side_effect=changed), patch.object(sys, 'stderr', io.StringIO()):
            with self.assertRaisesRegex(ValueError, 'driver changed'):
                b.bootstrap(self.args)
            self.assertEqual(len(self.commands), 2)
            self.commands.clear()
            b.bootstrap(self.args)
            self.assertEqual(len(self.commands), 2)
            self.assertIn('wsprrypi=4.0.0~rc.2.8-1', self.commands[-1])

    def test_rp1_plan_cannot_change_station_or_remove_packages(self):
        self.pi5()
        self.status = ''
        for self.plan in ('Inst wsprrypi-web','Conf wsprrypi-core:arm64','Inst rp1-gpclk-dkms','Remv unrelated'):
            self.commands.clear()
            with self.assertRaises(ValueError), patch.object(sys, 'stderr', io.StringIO()):
                b.bootstrap(self.args)
            self.assertEqual(len(self.commands), 1)

    def test_no_rp1_rejects_indirect_install(self):
        self.status = ''
        self.args.no_rp1 = True
        self.plan = 'Inst rp1-gpclk-dkms:arm64 (3.0.0-1)'
        with self.assertRaisesRegex(ValueError, 'independent RP1'):
            b.bootstrap(self.args)
        self.assertEqual(len(self.commands), 1)

    def test_missing_running_kernel_and_failed_verification(self):
        self.pi5()
        self.status = ''
        with patch.object(sys, 'stderr', io.StringIO()) as err:
            with patch.object(b.os, 'uname', return_value=Namespace(release='6.12.99+rpt-rpi-2712')):
                with self.assertRaisesRegex(ValueError, 'kernel files are missing'):
                    b.bootstrap(self.args)
            self.assertEqual(len(self.commands), 1)
            def reject_modules(command, *args):
                if command == '/usr/bin/python3' and args[-1] == 'installed':
                    raise subprocess.CalledProcessError(1, args)
                return self.output(command, *args)
            with patch.object(b, 'output', side_effect=reject_modules), self.assertRaisesRegex(ValueError, 'RP1 setup failed'):
                b.bootstrap(self.args)
            self.assertNotIn('Radio output', err.getvalue())
            self.assertEqual(self.commands[-1][-1], 'rp1-gpclk-dkms=3.0.0-1')

    def test_driver_failure_stops_before_station(self):
        self.pi5()
        self.status = ''
        for self.version, self.provider in [('(none)','eligible'), ('2.0.6-1','eligible'), ('3.0.0-1','inactive')]:
            self.commands.clear()
            with patch.object(sys, 'stderr', io.StringIO()) as err, self.assertRaisesRegex(ValueError, 'RP1 setup failed'):
                b.bootstrap(self.args)
            self.assertNotIn('Radio output', err.getvalue())
            self.assertFalse(any(cmd[-1].startswith('wsprrypi=') for cmd in self.commands))

    def test_unwritable_advisory_stream(self):
        self.pi5()
        self.status = ''
        with patch.object(sys, 'stderr') as err:
            err.write.side_effect = BrokenPipeError()
            b.bootstrap(self.args)
            self.assertEqual(err.write.call_count, 2)
            self.assertIn('install', self.commands[-1])

    def test_no_guide_on_late_source_failure(self):
        self.legacy()
        self.pi5()
        b.enroll.return_value = b.SOURCE.read_text(), 'reviewed'
        with patch.object(Path, 'replace', side_effect=OSError('source update failed')), patch.object(sys, 'stderr', io.StringIO()) as err:
            with self.assertRaisesRegex(OSError, 'source update failed'):
                b.bootstrap(self.args)
            self.assertIn('Details follow installation.', err.getvalue())
            self.assertNotIn('Radio output', err.getvalue())

    def test_no_advice_for_ambiguous_or_ineligible_hosts(self):
        with patch.object(sys, 'stderr', io.StringIO()) as err:
            self.assertIsNone(b.rp1_board())  # No device tree
            for ids in (b'', b'raspberrypi,4-model-b\0brcm,bcm2711\0', b'raspberrypi,500\0brcm,bcm2712\0',
                        b'raspberrypi,5-model-b\0brcm,bcm2712', b'raspberrypi,5-model-b\0brcm,bcm2712\0brcm,bcm2711\0'):
                self.pi5(ids=ids)
                self.assertIsNone(b.rp1_board())
            self.pi5(model=b'Raspberry Pi 500')
            self.assertIsNone(b.rp1_board())
            self.pi5()
            with patch.object(Path, 'read_bytes', side_effect=PermissionError):
                self.assertIsNone(b.rp1_board())
            with patch.object(sys, 'stdout', io.StringIO()):
                b.bootstrap(self.args)  # Already managed
                self.args.repository_only = True
                b.bootstrap(self.args)
            self.assertEqual(err.getvalue(), '')

    def test_cli_selects_only_station_packages(self):
        self.pi5()
        self.status = ''
        for option, target in (('--full', 'wsprrypi'), ('--no-web', 'wsprrypi-core'),
                               ('--core-only', 'wsprrypi-core')):
            with patch.object(sys, 'argv', ['bootstrap', option, '--no-rp1', '--channel', 'stable']), \
                    patch.object(b.os, 'geteuid', return_value=0), patch.dict(b.os.environ, {}, clear=True):
                with patch.object(sys, 'stderr', io.StringIO()) as err:
                    b.main()
                self.assert_guide(err.getvalue())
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

    def test_managed_driver_blocks_before_enrollment_and_after_download(self):
        self.legacy()
        receipt = '/var/lib/rp1-gpclk-dkms/provider-installation.json'
        exists = b.os.path.lexists
        for after in (False, True):
            self.commands.clear()
            def present(path):
                if str(path) == receipt:
                    return not after or any('--download-only' in cmd for cmd in self.commands)
                return exists(path)
            self.pi5()
            with patch.object(sys, 'stderr', io.StringIO()) as err, patch.object(b.os.path, 'lexists', present), self.assertRaisesRegex(ValueError, 'Managed RP1'):
                b.bootstrap(self.args)
            self.assertEqual(err.getvalue(), '')
            if not after:
                b.enroll.assert_not_called()
                self.assertFalse(self.commands)
            else:
                self.assertEqual(len(self.commands), 2)
            self.assertTrue(all(p.exists() for p in (b.APT, b.DPKG, b.TOOL, b.CONFIG)))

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
