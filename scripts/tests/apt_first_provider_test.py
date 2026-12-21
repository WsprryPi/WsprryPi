# SPDX-License-Identifier: MIT
"""Hardware-free tests of fresh-station admission and post-install binding."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apt_enrollment as apt


class FirstProvider(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.core = self.root/'candidate.deb'
        self.core.write_bytes(b'core')
        self.config = dict(suite='trixie', arch='arm64', rp1='auto', files={str(apt.FIRST_TOOL):apt.FIRST_SHA})
        self.tx = dict(newStation=True, targets={
            apt.CORE:dict(sha=apt.file_digest(self.core)),
            apt.DRIVER:dict(version='2.0.3-1',sha='a'*64)})
        self.policy = 'eligible'
        self.model = b'Raspberry Pi 5 Model B'
        self.installed = False
        exists = apt.os.path.lexists
        original = Path.read_bytes
        for job in (patch.object(apt,'ROOT',self.root),
                    patch.object(apt.os.path, 'lexists', side_effect=lambda p: self.installed
                                 if str(p) == '/usr/libexec/rp1-gpclk-dkms/package_preflight.py' else exists(p)),
                    patch.object(apt,'offline_image',return_value=False),
                    patch.object(apt,'require_active_driver_policy'),
                    patch.object(apt,'inactive_provider',return_value=False),
                    patch.object(apt,'incoming_provider_policy'),
                    patch.object(apt,'run',side_effect=lambda *args:self.policy),
                    patch.object(apt,'verify_file'),
                    patch.object(Path,'read_bytes',lambda p:self.model if str(p)=='/proc/device-tree/model' else original(p)),
                    patch.object(apt,'contents',return_value=b'{"planSha256":"reviewed"}')):
            job.start()
            self.addCleanup(job.stop)

    def prepare(self):
        real = apt.file_digest
        with patch.object(apt,'file_digest',side_effect=lambda p:apt.FIRST_SHA if p==apt.FIRST_TOOL else real(p)), \
             patch.object(apt.subprocess,'run') as run:
            apt.prepare_first_provider(self.tx,self.config,[str(self.core)])
            return run.call_args_list

    def test_same_archive_and_plan_at_both_boundaries(self):
        calls=self.prepare()
        self.assertEqual(len(calls),3)
        admit=calls[-1].args[0]
        self.assertEqual(admit[-4],'admit')
        self.assertEqual(admit[-2:],['reviewed','a'*64])
        with patch.object(apt,'file_digest',return_value=apt.FIRST_SHA),patch.object(apt.subprocess,'run') as run:
            apt.first_provider_command('accept',self.tx,self.config)
            self.assertEqual(run.call_args.args[0][-3:],admit[-3:])

    def test_retirement_must_finish_before_new_admission(self):
        with patch.object(Path,'glob',return_value=iter([self.root/'rp1-apt-retirement.json'])):
            with self.assertRaisesRegex(ValueError, 'complete RP1 retirement'):
                self.prepare()
        self.assertNotIn('firstProvider', self.tx)

    def test_preexisting_or_missing_dependency(self):
        self.installed = True
        with self.assertRaisesRegex(ValueError, 'existing provider'):
            self.prepare()
        del self.tx['targets'][apt.DRIVER]
        with self.assertRaises(ValueError):self.prepare()

    def test_deferred_policy_does_not_activate(self):
        self.policy = 'deferred'
        with self.assertRaisesRegex(ValueError, 'policy'):
            self.prepare()
        self.assertNotIn('firstProvider', self.tx)

    def test_recheck_tool_after_unpack(self):
        self.prepare()
        with patch.object(apt, 'file_digest', return_value='changed'), patch.object(apt.subprocess, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'unverified'):
                apt.first_provider_command('accept', self.tx, self.config)
            run.assert_not_called()

    def test_changed_core(self):
        self.core.write_bytes(b'other')
        with self.assertRaises(ValueError):self.prepare()
        self.assertFalse(list(self.root.glob('first-*')))

    def test_wrong_tool_and_path(self):
        self.config['files'].clear()
        with self.assertRaises(ValueError):self.prepare()
        self.config['files'][str(apt.FIRST_TOOL)]=apt.FIRST_SHA
        self.prepare()
        self.tx['firstProvider']['directory']='../other'
        with self.assertRaises(ValueError):apt.first_provider_command('accept',self.tx,self.config)

    def test_retained_station_rechecks_removal_authority(self):
        del self.tx['newStation']
        self.tx['returningStation'] = True
        with patch.object(apt, 'removed_services', return_value={apt.CORE:{}}):
            self.assertEqual(self.prepare()[-1].args[0][-4], 'admit')
            self.assertNotIn('newStation', self.tx)
        with patch.object(apt, 'removed_services', return_value={}):
            with self.assertRaisesRegex(ValueError, 'unverified'):
                apt.first_provider_command('accept', self.tx, self.config)
            self.assertFalse(self.prepare())

    def test_reinstall_restores_only_current_neutral_intent(self):
        tx = dict(returningStation=True, firstProvider={})
        policy = {apt.UNITS[1]:dict(active=True)}
        coordinator, system = Mock(), Mock()
        system.backend.return_value = 'rp1-gpclk'
        system.boot.return_value = 'boot'
        system.ownership.return_value = {'runtime':{}}
        system.installation_editing_state.return_value = 'ready'
        journal = dict(phase='complete-neutral', plan={'bootId':'old'})
        system.activation_journal.return_value = journal
        with patch.object(apt, 'unit_state', return_value=True) as active, \
             patch.object(apt, 'package_runtime', return_value=(coordinator, system)):
            apt.restore_returning_route(tx, policy)
            journal['plan']['bootId'] = 'boot'
            coordinator.initial_route_pending.return_value = False
            apt.restore_returning_route(tx, policy)
            coordinator.initial_route_pending.return_value = True
            apt.restore_returning_route({}, policy)
            apt.restore_returning_route(tx, {apt.UNITS[1]:dict(active=False)})
            active.return_value = False
            apt.restore_returning_route(tx, policy)
            active.return_value = True
            system.backend.return_value = 'si5351'
            apt.restore_returning_route(tx, policy)
            system.backend.return_value = 'rp1-gpclk'
            system.installation_editing_state.return_value = 'setup_required'
            apt.restore_returning_route(tx, policy)
            coordinator.restore_installation.assert_not_called()
            system.installation_editing_state.return_value = 'ready'
            apt.restore_returning_route(tx, policy)
            coordinator.restore_installation.assert_called_once_with(system)

    def test_inactive_or_existing_stations(self):
        self.model=b'Raspberry Pi 4 Model B'
        self.assertFalse(self.prepare())
        self.model=b'Raspberry Pi Compute Module 5'
        self.policy = 'inactive'
        self.config.update(arch='armhf',suite='bookworm')
        self.assertFalse(self.prepare())
        self.config.update(arch='arm64',rp1='disabled')
        self.assertFalse(self.prepare())
        self.config.update(rp1='auto')
        self.tx.pop('newStation')
        self.assertFalse(self.prepare())


if __name__=='__main__':
    unittest.main()
