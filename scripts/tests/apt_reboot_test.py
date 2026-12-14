# SPDX-License-Identifier: MIT
"""Offline checks for station-specific reboot custody."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apt_enrollment as apt


class RebootTests(unittest.TestCase):
    def test_requires_kernel_lock_and_missing_module(self):
        switch = Path('/proc/sys/kernel/modules_disabled')
        for lock, missing, expected in ((b'0\n', True, False), (b'1\n', False, False),
                                        (b'1\n', True, True), (b'unknown', True, False)):
            with (self.subTest(lock=lock, missing=missing),
                  patch.object(Path, 'exists', lambda path: path == switch or not missing),
                  patch.object(Path, 'read_bytes', return_value=lock)):
                self.assertIs(apt.needs_module_reboot(), expected)

    def test_reports_to_terminal_and_journal_once(self):
        stream = os.fstat(2)
        for journal, calls in [('', 1), ('0:0', 1), (f'{stream.st_dev}:{stream.st_ino}', 0)]:
            with (self.subTest(journal=journal), patch.dict(os.environ, JOURNAL_STREAM=journal),
                  patch('builtins.print') as output, patch.object(apt.syslog, 'syslog') as log):
                apt.report_recovery('pending')
                output.assert_called_once_with('pending', file=sys.stderr)
                self.assertEqual(log.call_count, calls)

    def test_repeated_boot_and_same_boot_retry(self):
        system, tx = Mock(), {}
        with (patch.object(apt, 'write') as persist, patch.object(apt, 'append_marker'),
              patch.object(apt, 'report_recovery'), patch.object(apt, 'needs_module_reboot') as blocked):
            for boot, unavailable, expected in [('one', False, False), ('one', True, True),
                    ('one', False, True), ('two', True, True), ('two', False, True), ('three', False, False)]:
                system.boot.return_value = boot
                blocked.return_value = unavailable
                self.assertIs(apt.reboot_pending(system, tx), expected)
                if unavailable:
                    self.assertEqual(tx['moduleRebootBoot'], boot)
                if not expected and boot == 'one':
                    persist.assert_not_called()
            self.assertEqual(sum(call.args[0] == apt.RESUME_RECORD for call in persist.call_args_list), 2)

    def test_markers_preserve_foreign_entries_and_refuse_links(self):
        with tempfile.TemporaryDirectory() as root, patch.object(apt, 'safe_parent'):
            target = Path(root)/'marker'
            target.write_bytes(b'other')
            real_stat = os.fstat
            def owned(fd):
                fields = list(real_stat(fd))
                fields[4] = 0
                return os.stat_result(fields)
            with patch.object(os, 'fstat', owned):
                apt.append_marker(target, b'ignored', create_only=True)
                self.assertEqual(target.read_bytes(), b'other')
                for _ in range(3):
                    apt.append_marker(target, b'rp1-gpclk-dkms')
                link = Path(root)/'link'
                link.symlink_to(target)
                with self.assertRaises(OSError):
                    apt.append_marker(link, b'bad')
                self.assertEqual(target.read_bytes(), b'other\nrp1-gpclk-dkms\n')


if __name__ == '__main__':
    unittest.main()
