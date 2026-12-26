# SPDX-License-Identifier: MIT
"""Local package ownership, reset inventory, and recovery contract tests."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import station_factory_reset as reset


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
        self.listener = root/'listeners.json'
        self.listener.write_text(json.dumps(dict(schema='listener-bootstrap/1', role='pi', device_id='a'*32)))
        # Temporary test parent is user-owned, unlike the system directories.
        original = Path.lstat
        def test_stat(path):
            info = original(path)
            return os.stat_result((*info[:4], 0, *info[5:]))
        for item in (patch.object(Path, 'lstat', test_stat), patch.multiple(reset,HOME=root,APT=root,STATION=root,STATE=state,AUTHORITY=authority,
                                    HISTORY=root/'history'),
                     patch.object(reset,'directory'), patch.object(reset,'offline')):
            item.start()
            self.addCleanup(item.stop)

    def test_mismatched_listener_blocks_reset(self):
        self.listener.write_text(self.listener.read_text().replace('a'*32, 'b'*32))
        with self.assertRaisesRegex(ValueError, 'different station authority'):
            reset.inventory()
        self.assertEqual(self.db.read_bytes(), b'private')

    def test_generation_board_marker(self):
        marker = self.db.with_name('confirmed-pi-serial')
        marker.touch(mode=0o600)
        for invalid in (b'f'*16, b'0'*16, b'unrelated'):
            marker.write_bytes(invalid)
            with self.assertRaisesRegex(ValueError, 'board identity'):
                reset.inventory()
        marker.write_bytes(b'00000000aabbccdd')
        self.assertIn(marker, reset.inventory())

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
