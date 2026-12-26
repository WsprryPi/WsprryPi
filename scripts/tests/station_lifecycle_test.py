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
    def test_driver_is_outside_station_transactions(self):
        self.assertNotIn("rp1-gpclk-dkms", apt.NAMES)
        with patch.object(apt, "candidates", return_value={}), patch.object(apt, "lock") as lock:
            apt.before(["driver.deb"])
            lock.assert_not_called()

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
