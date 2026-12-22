# SPDX-License-Identifier: MIT
"""No agent, network, signing material, or system clock changes required."""
import contextlib
from datetime import datetime, timedelta, timezone
import io
import subprocess
import unittest
from unittest.mock import patch

import check_expiry as monitor


class Expiry(unittest.TestCase):
    now = datetime(2027, 1, 1, tzinfo=timezone.utc)

    def setUp(self):
        self.rows = []
        for key, role in monitor.ROLES.items():
            kind, usage = ('pub', 'cSC') if role == 'primary' else ('sub', 's')
            self.rows.extend([f'{kind}:-:4096:1:ABC:1700000000:2100000000:::::{usage}:',
                              f'fpr:::::::::{key}:'])

    def change(self, index, field, value):
        parts = self.rows[index].split(':')
        parts[field] = str(value)
        self.rows[index] = ':'.join(parts)

    def check_status(self, expected, now=None):
        with contextlib.redirect_stdout(io.StringIO()) as report:
            self.assertEqual(monitor.assess(self.rows, now or self.now), expected)
        return report.getvalue()

    def test_each_deadline(self):
        for index, role in enumerate(monitor.ROLES.values()):
            with self.subTest(role=role):
                self.change(index*2, 6, int(self.now.timestamp()) + 180*86400)
                self.check_status(0, self.now - timedelta(seconds=1))
                self.assertIn('RENEW ' + role, self.check_status(1))
                self.check_status(1, self.now + timedelta(seconds=1))
                self.check_status(2, self.now + timedelta(days=180))
                self.change(index*2, 6, 2100000000)

    def test_invalid_outweighs_warning(self):
        self.change(0, 1, 'r')
        self.change(4, 6, int(self.now.timestamp()) + 60)
        report = self.check_status(2)
        self.assertIn('INVALID primary', report)
        self.assertIn('RENEW emergency', report)

    def test_inactive_signer(self):
        for field, value in [(1,'r'), (1,'e'), (1,'i'), (1,'d'), (11,'sD'), (11,'e'),
                             (5,2000000000), (6,''), (6,0)]:
            with self.subTest(field=field, value=value):
                before = self.rows[4]
                self.change(4, field, value)
                self.check_status(2)
                self.rows[4] = before

    def test_missing_reserve(self):
        self.rows = self.rows[:-2]
        self.assertRegex(self.check_status(2), r'INVALID emergency [A-F0-9]{40} missing')

    def test_unexpected_keys(self):
        for extra in [self.rows[:2], ['sec:'], ['ssb:'], ['sub:'],
                      [self.rows[2], 'fpr:::::::::OTHER:']]:
            with self.assertRaises(ValueError):
                monitor.assess(self.rows + extra, self.now)

    def test_signing_primary(self):
        self.change(0, 11, 'csSC')
        self.check_status(2)

    def test_real_export(self):
        self.rows = monitor.inspect_export(monitor.KEYRING.read_bytes())
        fingerprints = [row.split(':')[9] for row in self.rows if row.startswith('fpr:')]
        self.assertCountEqual(fingerprints, monitor.ROLES.keys())

    def test_changed_export(self):
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            monitor.inspect_export(monitor.KEYRING.read_bytes() + b'x')

    def test_no_false_success(self):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired('gpg', 30)):
            with patch.object(monitor, 'inspect_export', side_effect=error), \
                 contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(monitor.main(), 2)


if __name__ == '__main__':
    unittest.main()
