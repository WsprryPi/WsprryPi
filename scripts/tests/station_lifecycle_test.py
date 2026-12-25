# SPDX-License-Identifier: MIT
"""Local package ownership, reset inventory, and recovery contract tests."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apt_enrollment as apt
import station_factory_reset as reset


class ScopedEnrollment(unittest.TestCase):
    def test_index_must_match_station_channel_suite_arch_and_trust(self):
        config = dict(repo='https://candidate.invalid', suite='trixie', arch='arm64',
                      channel='testing', insights_channel='development')
        targets = {apt.CORE: dict(version='1', arch='arm64', sha='a'*64)}
        stanza = f"Package: {apt.CORE}\nVersion: 1\nArchitecture: arm64\nSHA256: {'a'*64}\n"
        uri = 'https://candidate.invalid/dists/trixie/testing/binary-arm64/Packages'
        with patch.object(apt, 'verify_enrollment'), patch.object(apt, 'run') as run:
            run.side_effect = [uri+' /index yes', stanza]
            apt.authenticate(targets, config)
            for component in ('development', 'insights-development', 'insights-testing'):
                index = uri.replace('/testing/', f'/{component}/')
                run.side_effect = [index+' /index yes', stanza]
                with self.assertRaises(ValueError):
                    apt.authenticate(targets, config)
            for index in (uri+' /index no', uri.replace('arm64', 'armhf')+' /index yes',
                          uri.replace('trixie', 'bookworm')+' /index yes',
                          uri.replace('candidate', 'other')+' /index yes'):
                run.side_effect = [index, stanza]
                with self.assertRaises(ValueError):
                    apt.authenticate(targets, config)
            run.side_effect = [uri+' /index yes', stanza.replace('a'*64, 'b'*64)]
            with self.assertRaises(ValueError):
                apt.authenticate(targets, config)


class PreRP1Takeover(unittest.TestCase):
    def test_packaged_log_fragment(self):
        log = apt.SCRIPT_LOG[0].name
        vendor = apt.VENDOR/log
        tx = dict(predecessor={str(apt.SCRIPT_LOG[0]): 'saved'}, services={}, targets={})
        with patch.object(apt, 'verify_file') as verify, patch.object(apt, 'run') as run, \
                patch.object(apt, 'unit_state', return_value=False), patch.object(subprocess, 'run'), \
                patch.object(Path, 'resolve', return_value=vendor) as resolve:
            for path in (str(vendor), '/lib/systemd/system/'+log):
                run.side_effect = [path, 'disabled']
                apt.adopt_services(tx)
                verify.assert_called_with(vendor)
            for path, resolved in (('/etc/systemd/system/'+log, vendor),
                                   ('/lib/systemd/system/'+log, Path('/other')/log)):
                run.side_effect = [path]
                resolve.return_value = resolved
                with self.assertRaisesRegex(ValueError, 'packaged logging'):
                    apt.adopt_services(tx)

    def setUp(self):
        self.model = self.enterContext(patch.object(Path, 'read_bytes', return_value=b'raspberrypi,4-model-b\0brcm,bcm2711\0'))
        self.policy = self.enterContext(patch.object(apt, 'inactive_provider', return_value=True))
        self.exists = self.enterContext(patch.object(os.path, 'lexists', side_effect=lambda p:p == apt.OLD_BINARY))
        self.enterContext(patch.object(Path, 'glob', return_value=[]))
        self.settings = dict(transmit=False, backend='gpio', route='gpio4')
        self.reader = self.enterContext(patch.object(apt.runpy, 'run_path', return_value={'state':lambda: self.settings}))
        config = dict(files={str(apt.STATE_READER):hashlib.sha256(b'reader').hexdigest()})
        self.data = self.enterContext(patch.object(apt, 'contents', side_effect=lambda p:
            json.dumps(config).encode() if p == apt.CONFIG else b'reader'))

    def test_inactive_only(self):
        self.assertEqual(apt.legacy_board_state('auto')['settings'], self.settings)
        self.policy.return_value = False
        with self.assertRaises(ValueError):
            apt.legacy_board_state('disabled')

    def test_incoming_helper_requires_first_protected_joint_transaction(self):
        config = dict(predecessor={'script': 'digest'}, rp1='disabled', channel='testing')
        targets = {apt.CORE: {}, apt.DRIVER: {}}
        with patch.object(apt, 'takeover_complete', return_value=False), patch.object(apt, 'run') as run:
            for subset in ({apt.CORE: {}}, {apt.DRIVER: {}}):
                self.assertIsNone(apt.incoming_inactive_preflight(config, subset, [], None))
            self.assertIsNone(apt.incoming_inactive_preflight(dict(config, rp1='auto'), targets, [], None))
            with self.assertRaisesRegex(ValueError, 'isolated first'):
                apt.incoming_inactive_preflight(config, targets, ['extra', 'core', 'driver'], None)
            run.return_value = apt.DRIVER
            with self.assertRaisesRegex(ValueError, 'existing provider'):
                apt.incoming_inactive_preflight(config, targets, ['core', 'driver'], None)

    def test_incoming_policy_only_for_inactive_opt_out(self):
        helper = Path('/private/package_preflight.py')
        with patch.object(apt, 'verify_file') as verify, patch.object(apt, 'run', return_value='inactive') as run:
            self.assertEqual(apt.legacy_board_state('disabled', helper)['settings'], self.settings)
            verify.assert_called_once_with(helper)
            run.assert_called_once_with('/usr/bin/python3', '-I', helper, 'policy')
            for policy in ('auto', 'enabled'):
                with self.assertRaises(ValueError):
                    apt.legacy_board_state(policy, helper)
            run.return_value = 'active'
            with self.assertRaises(ValueError):
                apt.legacy_board_state('disabled', helper)
            self.policy.assert_not_called()

    def test_after_unpack_verify_core_reader_before_use(self):
        self.exists.side_effect = None
        self.exists.return_value = False
        reader = Path('/usr/lib/wsprrypi/route_application.py')
        with patch.object(apt, 'run', return_value='sums'), patch.object(apt, 'verify_application_member') as verify:
            verify.side_effect = ValueError('changed')
            with self.assertRaises(ValueError):
                apt.legacy_board_state('auto')
            self.reader.assert_not_called()
            verify.side_effect = None
            apt.legacy_board_state('auto')
            verify.assert_called_with(reader, 'sums', apt.CORE)
            self.reader.assert_called_once_with(str(reader))

    def test_missing_pi5_worker_is_not_a_legacy_board(self):
        for raw in (b'', b'raspberrypi,5-model-b\0brcm,bcm2712\0', b'brcm,bcm2712\0brcm,bcm2711\0'):
            self.model.return_value = raw
            with self.assertRaises(ValueError):
                apt.legacy_board_state('disabled')
        self.reader.assert_not_called()

    def test_partial_install_and_changed_reader(self):
        self.exists.side_effect = None
        self.exists.return_value = True
        with self.assertRaises(ValueError):
            apt.legacy_board_state('auto')
        self.exists.return_value = False
        self.data.side_effect = lambda p: b'{"files":{}}'
        with self.assertRaises(ValueError):
            apt.legacy_board_state('auto')
        self.reader.assert_not_called()

    def test_reject_enabled_or_rp1(self):
        for backend,tx in [('gpio',True),('rp1-gpclk',False)]:
            self.settings.update(backend=backend,transmit=tx)
            with self.assertRaises(ValueError):
                apt.legacy_board_state('disabled')


class ObservationHandoff(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.drop = root/'override'
        self.record = root/'backend-activation.json'
        self.station = root/'station-install.json'
        self.station.write_text(json.dumps(dict(role='station', units={}, commit='a'*40)))
        self.release = root/'wsprry-history-releases'/('station-'+'a'*40)
        self.release.mkdir(parents=True)
        (self.release/'.complete').write_text('a'*40)
        live = root/'live'
        live.symlink_to(self.release)
        self.lock = root/'lock'
        self.lock.touch()
        self.args = '-J --state-directory /var/lib/wsprrypi/application-state --history-observation'
        command = '/usr/local/bin/wsprrypi '+self.args
        self.original = '[Service]\nExecStart=\nExecStart='+command+'\n'
        self.drop.write_text(self.original)
        self.record.write_text(json.dumps(dict(argv=command.split(), drop=self.original, preserve_base=True)))
        self.record.chmod(0o600)
        for target in (patch.multiple(apt, ACTIVATION=self.record, OBSERVATION=self.drop, HISTORY_LOCK=self.lock, HISTORY_RUNTIME=live),
                       patch.object(apt, 'safe_parent'), patch.object(apt, 'verify_file')):
            target.start()
            self.addCleanup(target.stop)
        # Only host ownership checks are stubbed. Exercise the atomic writes.
        self.owner = apt.observation_owner(self.args)
        self.tx = dict(services={apt.UNITS[1]:dict(observation=self.owner)}, predecessor={})

    def test_interrupted_receipt_replacement(self):
        save = apt.write
        def fail_receipt(path, data, mode):
            if path == self.record:
                raise OSError('interrupted')
            save(path, data, mode)
        with patch.object(apt, 'retire_predecessor'), patch.object(apt, 'observation_lock'):
            with patch.object(apt, 'write', side_effect=fail_receipt), self.assertRaises(OSError):
                apt.retire_station(self.tx)
            self.assertEqual(self.record.read_text(), self.owner['receipt'])
            apt.retire_station(self.tx)
            with patch.object(apt, 'write') as repeat:
                apt.retire_station(self.tx)
                repeat.assert_not_called()
        record = json.loads(self.record.read_text())
        self.assertEqual(record['argv'], ['/usr/bin/wsprrypi', *self.args.split()])
        self.assertEqual(record['drop'], self.original.replace('/usr/local/bin/', '/usr/bin/'))
        self.assertEqual(self.drop.read_text(), record['drop'])
        self.assertEqual(self.record.stat().st_mode & 0o777, 0o600)

    def test_foreign_edits_and_pending_owner_refused(self):
        with patch.object(apt, 'retire_predecessor') as retire, patch.object(apt, 'observation_lock'):
            for path in (self.drop, self.record, self.station):
                original = path.read_bytes()
                path.write_bytes(original+b' ')
                with self.assertRaises(ValueError):
                    apt.retire_station(self.tx)
                path.write_bytes(original)
            self.station.with_name('station-pending.json').touch()
            with self.assertRaises(ValueError):
                apt.retire_station(self.tx)
            retire.assert_not_called()

    def test_reboot_lock_and_concurrent_installer(self):
        self.lock.unlink()
        real_stat = os.fstat
        def owned(fd):
            fields = list(real_stat(fd))
            fields[4] = 0
            return os.stat_result(fields)
        with patch.object(apt.os, 'fstat', side_effect=owned), apt.observation_lock():
            self.assertTrue(self.lock.is_file())
            with self.assertRaises(BlockingIOError), apt.observation_lock():
                self.fail('concurrent owner admitted')

    def test_stale_insights_runtime(self):
        (self.release/'.complete').write_text('b'*40)
        with self.assertRaises(ValueError):
            apt.observation_owner(self.args)

    def test_decline_unowned_observation_before_custody(self):
        for args in (self.args+' --foreign', self.args.replace('--history-observation', '')):
            with self.assertRaises(ValueError):
                apt.observation_owner(args)
        self.drop.write_text(self.original+'# operator edit\n')
        with self.assertRaises(ValueError):
            apt.observation_owner(self.args)
        self.drop.unlink()
        with self.assertRaises(ValueError):
            apt.observation_owner(self.args)
        self.assertIsNone(apt.observation_owner('-J'))


class Handoff(unittest.TestCase):
    def test_provider_reinstall_after_core_removal(self):
        with patch.object(apt.subprocess, 'run') as query:
            result = query.return_value
            result.returncode, result.stderr = 0, ''
            result.stdout = 'unknown ok not-installed\n\n'
            apt.check_provider_transition('2.0.2-1')
            for result.stdout in ('install ok installed\n1.1.2-1\n', 'install ok installed\n\n',
                                  'unknown ok not-installed\n\ninstall ok installed\n1.1.2-1\n'):
                with self.assertRaises(ValueError):
                    apt.check_provider_transition('2.0.2-1')

    def test_takeover_names_are_closed(self):
        manifest = dict.fromkeys(map(str, apt.PREDECESSOR))
        self.assertEqual(apt.predecessor_files(manifest), apt.PREDECESSOR)
        del manifest[str(apt.PREDECESSOR[-1])]
        self.assertEqual(apt.predecessor_files(manifest), apt.PREDECESSOR[:-1])
        for name in ('/etc/shadow', '/usr/local/bin/../bin/wsprrypi'):
            with self.assertRaises(ValueError):
                apt.predecessor_files({**manifest, name:'x'})
        with self.assertRaises(ValueError):
            apt.verify_takeover_profile(dict.fromkeys(apt.APPLICATION),manifest)

    def test_headless_installer_keeps_dormant_web_unit_in_inventory(self):
        manifest = dict.fromkeys(map(str, apt.PREDECESSOR))
        guard = str(apt.OLD_UNITS/(apt.UNITS[2]+'.d')/'93-wsprrypi-package.conf')
        for enabled, active, dropin in [('disabled', False, guard), ('disabled', False, ''),
                                        ('enabled', False, guard), ('disabled', True, guard),
                                        ('disabled', False, guard + ' /etc/other.conf')]:
            with (self.subTest(enabled=enabled, active=active, dropin=dropin),
                patch.object(apt, 'service_arguments', return_value='-J --no-web') as command,
                patch.object(apt, 'run', side_effect=[enabled, dropin]),
                patch.object(apt, 'unit_state', return_value=active),
                patch.object(apt, 'verify_file'),
                patch.object(apt.os.path, 'lexists', return_value=False),
            ):
                if enabled == 'disabled' and not active and dropin in ('', guard):
                    apt.verify_takeover_profile({apt.CORE: {}}, manifest)
                else:
                    with self.assertRaises(ValueError):
                        apt.verify_takeover_profile({apt.CORE: {}}, manifest)
                command.assert_called_once_with(apt.UNITS[1], apt.OLD_BINARY)

    def test_retirement_requires_reviewed_dormant_logging_pair(self):
        manifest = dict.fromkeys(map(str, apt.PREDECESSOR))
        unit, binary = apt.SCRIPT_LOG
        manifest[str(unit)] = 'digest'
        with self.assertRaisesRegex(ValueError, 'logging unit'):
            apt.predecessor_files(manifest)
        manifest[str(binary)] = 'digest'
        self.assertIn(binary, apt.predecessor_files(manifest))
        state = f'FragmentPath={unit}\nActiveState=inactive\nUnitFileState=disabled\nDropInPaths='
        with patch.object(apt, 'run', return_value=state) as run, patch.object(os.path, 'lexists', return_value=False):
            apt.verify_dormant_logging(manifest)
            for changed in (state.replace('inactive', 'active'), state.replace('disabled', 'enabled'),
                            state + 'override.conf', state.replace(str(unit), '/other')):
                run.return_value = changed
                with self.assertRaisesRegex(ValueError, 'script logging'):
                    apt.verify_dormant_logging(manifest)

    def test_bound_runtime_blocks_core_removal_before_service_stop(self):
        with patch.object(os.path, 'lexists', return_value=True) as exists, \
             patch.object(apt, 'contents', return_value=b'{"runtime":{}}') as data:
            for preview in (True, False):
                with self.assertRaisesRegex(ValueError, 'retire the RP1'):
                    apt.remove_check(apt.CORE, preview=preview)
            exists.side_effect = lambda path: str(path).endswith('provider-installation.json')
            with self.assertRaisesRegex(ValueError, 'retire the RP1'):
                apt.require_retired_runtime()
            data.return_value = b'{"client":"WsprryPi/WsprryPi"}'
            apt.require_retired_runtime()

    def test_joint_receipt_covers_every_member(self):
        targets = {name:dict(version='4', arch='all') for name in apt.APPLICATION}
        targets[apt.DRIVER] = dict(version='2.0.1-1', arch='all')
        tx = dict(state='plan', targets=targets)
        self.assertEqual(apt.joint_marker(tx), dict(phase='held', driverState='plan', targets=targets))
        for changed in apt.APPLICATION:
            with patch.object(apt, 'run', side_effect=lambda *args:
                              'install ok installed 3 all' if args[-1] == changed else 'install ok installed 4 all'):
                with self.assertRaises(ValueError):
                    apt.verify_joint_packages(tx)

    def test_passive_driver_requires_positive_policy_and_current_image(self):
        driver = {apt.DRIVER: dict(version='2.0.1-1', arch='all')}
        for passive, current in [(False,True), (True,False), (True,True)]:
            with patch.object(apt,'inactive_provider',return_value=passive), \
                    patch.object(apt,'running_matches',return_value=True), \
                    patch.object(apt,'current_libraries',return_value=current):
                self.assertEqual(apt.identical_application(driver, ['wsprrypi']), passive and current)
        with patch.object(apt.os.path,'lexists',return_value=True), patch.object(apt,'run') as run:
            self.assertFalse(apt.inactive_provider())
            run.assert_not_called()

    def test_active_receipt_prevents_passive_joint_shortcut(self):
        targets = {apt.DRIVER: dict(version='2.0.1-1', arch='all')}
        for profile in ((), (apt.CORE,), (apt.CORE, apt.WEB, 'wsprrypi')):
            joint = {**targets, **{name: dict(arch='all' if name == 'wsprrypi' else 'arm64')
                                   for name in profile}}
            with self.subTest(profile=profile), patch.object(apt, 'verify_file'), patch.object(apt, 'run', return_value='inactive') as run:
                with patch.object(apt.os.path, 'lexists', return_value=True):
                    self.assertFalse(apt.station_set(joint))
                    run.assert_not_called()
                with patch.object(apt.os.path, 'lexists', side_effect=lambda path: str(path).endswith('package_preflight.py')):
                    self.assertTrue(apt.station_set(joint))
                    run.return_value = 'active'
                    self.assertFalse(apt.station_set(joint))

    def test_combined_driver_digest_is_required(self):
        targets = {apt.DRIVER:dict(version='2.0.1-1',arch='all',sha='a'*64),
                   apt.CORE:dict(version='4',arch='arm64',sha='b'*64)}
        receipt = {**targets,apt.DRIVER:{**targets[apt.DRIVER],'sha':'c'*64}}
        with patch.object(apt,'inactive_provider',return_value=True), \
                patch.object(apt,'split_receipt',return_value=receipt):
            self.assertFalse(apt.identical_application(targets,[]))

    def test_return_policy(self):
        local = '4.0.0~rc.2.2-1+bookworm.local6'
        with patch.object(subprocess,'run',return_value=subprocess.CompletedProcess([],0)) as compare:
            for bad in ('4.0.0-2+bookworm','4.0.0~rc.2.2-2+trixie', local, '--allow-downgrades',
                        '4.0.0~rc.2.7-1+bookworm.0','4.0.0~rc.2.7-1+bookworm.01',
                        '4.0.0~rc.2.7-1+bookworm.1.local2','4.0.0~rc.2.7-1+trixie.1',
                        '4.0.0-1+bookworm.1'):
                with self.assertRaises(ValueError):
                    apt.official_version(local,bad,'bookworm')
            compare.assert_not_called()
            apt.official_version(local,'4.0.0~rc.2.2-2+bookworm','bookworm')
            apt.official_version(local,'4.0.0~rc.2.7-1+bookworm.1','bookworm')
            compare.return_value.returncode = 1
            with self.assertRaises(ValueError):
                apt.official_version(local,'4.0.0~rc.2.2-1+bookworm','bookworm')

    def test_no_foreign_barrier_release(self):
        with patch.object(apt.os.path,'lexists',return_value=True), \
                patch.object(apt,'contents',return_value=b'{}'), patch.object(Path,'unlink') as unlink:
            with self.assertRaises(ValueError), apt.removal_barrier():
                self.fail('entered')
            unlink.assert_not_called()

    def test_retry_keeps_inhibition_even_if_idle_check_fails(self):
        marker = apt.json_bytes(dict(phase='removing', package=apt.CORE))
        with patch.object(apt.os.path,'lexists',return_value=True), \
                patch.object(apt,'contents',return_value=marker), \
                patch.object(apt,'removal_preflight'), patch.object(apt,'unit_state',return_value=True), \
                patch.object(apt,'confirm_maintenance_idle',side_effect=ValueError), \
                patch.object(Path,'unlink') as unlink:
            with self.assertRaises(ValueError), apt.removal_barrier(apt.CORE):
                self.fail('entered')
            with self.assertRaisesRegex(ValueError, 'finish package recovery'), apt.removal_barrier(apt.WEB):
                self.fail('entered')
            unlink.assert_not_called()

    def test_same_version_missing_package_is_not_reinstall(self):
        target = {apt.CORE:dict(version='4',arch='arm64')}
        with patch.object(apt,'split_receipt',return_value=target), \
                patch.object(apt,'run',side_effect=subprocess.CalledProcessError(1,'dpkg-query')):
            self.assertFalse(apt.identical_application(target,[]))


class StationRetirement(unittest.TestCase):
    def setUp(self):
        def mock(name, **kw):
            context = patch.object(apt, name, **kw)
            self.addCleanup(context.stop)
            return context.start()

        exists = patch.object(apt.os.path, 'lexists', return_value=False)
        self.addCleanup(exists.stop)
        self.exists = exists.start()
        mock('verify_enrollment')
        mock('contents', side_effect=lambda path: b'{}' if path == apt.CONFIG else
             apt.json_bytes(dict(phase='removing', package=None)))
        mock('run')
        mock('verify_application_member')
        self.system = mock('package_runtime')
        self.system.return_value = (None, self.system)
        self.system.configuration.return_value = {'transmit':False}
        self.removed = mock('removed_services', return_value={})
        mock('file_digest', return_value='hash')
        self.saved = mock('write')
        self.active = mock('unit_state', return_value=False)
        self.retired = mock('require_retired_runtime')
        process = mock('subprocess')
        self.invoke = process.run
        self.daemon = apt.UNITS[1]
        self.services = {self.daemon:dict(active=True,enabled=False)}

    def test_stop_before_retirement_and_preserve_original_policy(self):
        def effect(command, **kwargs):
            self.assertTrue(kwargs['check'])
            self.saved.assert_called_once()
            self.assertEqual(json.loads(self.saved.call_args.args[1])[apt.CORE]['services'], self.services)
        self.invoke.side_effect = effect
        apt.retire_station_runtime(apt.prepare_station_retirement(self.services))
        self.assertEqual([c.args[0][-1] for c in self.invoke.call_args_list],
                         [self.daemon, 'prepare-runtime-removal'])
        self.assertEqual(self.invoke.call_args_list[0].args[0], ['systemctl','stop',self.daemon])
        self.retired.assert_called_once()

    def test_inactive_retry_does_not_overwrite_or_start(self):
        self.services[self.daemon]['active'] = False
        self.removed.return_value = {apt.CORE:object()}
        apt.retire_station_runtime(apt.prepare_station_retirement(self.services))
        self.saved.assert_not_called()
        self.invoke.assert_called_once()
        self.assertEqual(self.invoke.call_args.args[0][-1], 'prepare-runtime-removal')

    def test_no_provider_call_if_stop_did_not_settle(self):
        self.active.return_value = True
        with self.assertRaisesRegex(ValueError, 'still active'):
            apt.retire_station_runtime(apt.prepare_station_retirement(self.services))
        self.invoke.assert_called_once()

    def test_refuse_restart_and_retain_policy(self):
        self.active.side_effect = [False, False, True]
        with self.assertRaisesRegex(ValueError, 'restarted'):
            apt.retire_station_runtime(apt.prepare_station_retirement(self.services))
        self.saved.assert_called_once()

    def test_provider_runs_after_barrier_with_lock_still_held(self):
        with patch.object(apt, 'installed_application', return_value={apt.CORE:'1'}), \
             patch.object(apt, 'run', side_effect=['','Remv '+apt.CORE, 'checksums']), \
             patch.object(apt, 'lock') as lock, patch.object(apt, 'removal_barrier') as barrier, \
             patch.object(apt, 'application_ownership'), \
             patch.object(apt, 'remove_check', return_value=self.services):
            def effect(command, **kwargs):
                if command[-1] == 'prepare-runtime-removal':
                    barrier.return_value.__exit__.assert_called_once()
                    lock.return_value.__exit__.assert_not_called()
                    raise ValueError('retirement refused')
            self.invoke.side_effect = effect
            with self.assertRaisesRegex(ValueError, 'retirement refused'):
                apt.remove_station(False, prepare_rp1=True)
            self.assertEqual(self.invoke.call_count, 2)
            self.saved.assert_called_once()

    def test_pending_handback_before_stop(self):
        self.exists.return_value = True
        with self.assertRaisesRegex(ValueError, 'finish station handback'):
            apt.prepare_station_retirement(self.services)
        self.saved.assert_not_called()
        self.invoke.assert_not_called()

    def test_hold_and_unexpected_plan_before_stop(self):
        with patch.object(apt, 'installed_application', return_value={apt.CORE:'1'}), \
             patch.object(apt, 'run') as run:
            run.return_value = apt.CORE
            with self.assertRaisesRegex(ValueError, 'holds'):
                apt.remove_station(False, prepare_rp1=True)
            run.side_effect = ['', 'Remv '+apt.CORE+'\nRemv unrelated']
            with self.assertRaisesRegex(ValueError, 'unexpected APT'):
                apt.remove_station(False, prepare_rp1=True)
        self.invoke.assert_not_called()

    def test_unsafe_requests_have_no_effects(self):
        with self.assertRaises(ValueError):
            apt.remove_station(True, prepare_rp1=True)
        with self.assertRaises(ValueError):
            apt.remove_check(apt.CORE, prepare_rp1=True)
        self.system.configuration.return_value = {'transmit':True}
        with self.assertRaisesRegex(ValueError, 'disable transmission'):
            apt.retire_station_runtime(apt.prepare_station_retirement(self.services))
        self.saved.assert_not_called()
        self.invoke.assert_not_called()


class Reset(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        state = root/'application-state'
        state.mkdir()
        generation = state/'generation-1'
        generation.mkdir()
        self.db = generation/'state.sqlite3'
        self.db.write_bytes(b'private')
        authority = state/'authority.json'
        authority.write_text(json.dumps(dict(identity='a'*32, role='pi', state='ready', schema='application-state/1')))
        receipt = root/'receipt'
        receipt.write_text(json.dumps({apt.CORE:dict(authority=hashlib.sha256(authority.read_bytes()).hexdigest())}))
        # Temporary test parent is user-owned, unlike the system directories.
        original = Path.lstat
        def test_stat(path):
            info = original(path)
            return os.stat_result((*info[:4], 0, *info[5:]))
        for item in (patch.object(Path, 'lstat', test_stat), patch.multiple(reset,HOME=root,APT=root,STATION=root,STATE=state,AUTHORITY=authority,
                                    HISTORY=root/'history',RECEIPT=receipt),
                     patch.object(reset,'directory'), patch.object(reset,'offline')):
            item.start()
            self.addCleanup(item.stop)

    def test_history_retirement_or_unknown_identity_preserves_data(self):
        reset.HISTORY.mkdir()
        pending = reset.HISTORY/'retirement.pending.fixture'
        pending.touch()
        with self.assertRaisesRegex(ValueError, 'history store'):
            reset.inventory()
        self.assertTrue(self.db.exists())
        self.assertTrue(pending.exists())

    def test_hardlink_and_symlink_refused(self):
        self.assertIn(self.db, reset.inventory())
        for create in (os.link,os.symlink):
            link = self.db.with_name('state.sqlite3-wal')
            create(self.db,link)
            with self.assertRaises(ValueError):
                reset.inventory()
            self.assertEqual(self.db.read_bytes(), b'private')
            link.unlink()

    def test_different_device_or_unfinished_journal_blocks_reset(self):
        output = reset.HOME/'.wsprrypi-output'
        output.mkdir(mode=0o700)
        record = output/'revocation-v1'
        record.write_text('local-output-revocation-v1 ' + 'b'*32 + ' 1\n')
        with self.assertRaisesRegex(ValueError, 'output ownership'):
            reset.inventory()
        record.write_text('local-output-revocation-v1 ' + 'a'*32 + ' 1\n')
        self.assertIn(record, reset.inventory())
        (output/'extra').touch()
        with self.assertRaisesRegex(ValueError, 'private directory'):
            reset.inventory()
        self.assertTrue(self.db.exists())

    def test_pairing_journal_may_be_absent_but_must_be_empty_if_present(self):
        pairing = reset.HOME/('.wsprrypi-pairing-'+'a'*32)
        catalog = reset.HOME/(pairing.name+'.ns-'+'c'*32)
        pairing.mkdir(mode=0o700)
        catalog.mkdir(mode=0o700)
        selector = dict(schema='pi-management-pair-history/1', self_id='a'*32, namespace_id='c'*32)
        for key, name in [('catalog', 'authority'), ('operations', 'operations'), ('peers', 'peers')]:
            data = name.encode()
            (catalog/(name+'.json')).write_bytes(data)
            selector[key+'_digest'] = hashlib.sha256(data).hexdigest()
        (pairing/'authority.json').write_text(json.dumps(selector))
        journal = catalog/'transactions'
        self.assertIn(catalog, reset.inventory())
        journal.symlink_to(catalog/'missing')
        with self.assertRaises(ValueError):
            reset.inventory()
        journal.unlink()
        journal.mkdir(mode=0o700)
        self.assertIn(journal, reset.inventory())
        (journal/'pending').touch()
        with self.assertRaises(ValueError):
            reset.inventory()
        self.assertTrue((journal/'pending').exists())

    def test_unverified_pairing_does_not_authorize_deletion(self):
        pairing = reset.HOME/('.wsprrypi-pairing-'+'a'*32)
        pairing.mkdir(mode=0o700)
        selector = pairing/'authority.json'
        selector.write_text(json.dumps(dict(schema='pi-management-pair-history/1',
                                            self_id='b'*32, namespace_id='c'*32)))
        with self.assertRaisesRegex(ValueError, 'pairing ownership'):
            reset.inventory()
        self.assertTrue(selector.exists())

    def test_unknown_file_preserves_everything(self):
        self.assertIn(self.db, reset.inventory())
        self.db.with_name('custom').touch()
        with self.assertRaises(ValueError):
            reset.inventory()
        self.assertEqual(self.db.read_bytes(), b'private')


if __name__ == '__main__':
    unittest.main()
