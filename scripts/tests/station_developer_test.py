#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Unprivileged local version and hold-ownership regressions."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apt_enrollment as apt
import build_station_debs as build


class Developer(unittest.TestCase):
    def test_shared_ci_sequence(self):
        for _ in range(2):
            with tempfile.TemporaryDirectory() as work:
                root = Path(work)
                self.assertEqual(build.allocate(root, '1-1', 'bookworm', 100), '1-1+bookworm.local100')
                for stale in (99, 100):
                    with self.assertRaises(ValueError):
                        build.allocate(root, '1-1', 'bookworm', stale)

    def test_locked_counter_and_clock_rollback(self):
        with tempfile.TemporaryDirectory() as work, patch.object(build.time, 'time_ns', return_value=99):
            root = Path(work)
            with ThreadPoolExecutor(8) as pool:
                versions = list(pool.map(lambda _: build.allocate(root, '1-1', 'trixie'), range(32)))
            self.assertEqual(set(versions), {f'1-1+trixie.local{i}' for i in range(99, 131)})
            build.time.time_ns.return_value = 1
            self.assertEqual(build.allocate(root, '1-1', 'trixie'), '1-1+trixie.local131')

    def test_unsafe_or_damaged_counter(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            counter = root/'.sequence'
            other = root/'other'
            other.write_text('42')
            counter.symlink_to(other)
            with self.assertRaises(ValueError):
                build.allocate(root, '1-1', 'trixie')
            self.assertEqual(other.read_text(), '42')
            counter.unlink()
            counter.touch()
            with self.assertRaises(ValueError):
                build.allocate(root, '1-1', 'trixie')

    def test_local_order(self):
        base = subprocess.check_output(['dpkg-parsechangelog', '-SVersion'], cwd=build.ROOT, text=True).strip()
        upstream, revision = base.rsplit('-', 1)
        for suite in ('bookworm', 'trixie'):
            with tempfile.TemporaryDirectory() as work:
                versions = [base, build.allocate(Path(work), base, suite),
                            build.allocate(Path(work), base, suite), upstream+'-'+str(int(revision)+1)]
                for left, right in zip(versions, versions[1:]):
                    subprocess.run(['dpkg', '--compare-versions', left, 'lt', right], check=True)

    def test_no_install_on_profile_suite_or_hold_conflict(self):
        with patch.object(apt, 'developer_state', return_value={'suite':'trixie'}), \
                patch.object(apt, 'installed_application', return_value={apt.CORE:'1-1'}), \
                patch.object(apt.os.path, 'lexists', return_value=False), \
                patch.object(apt, 'run', return_value=apt.CORE), patch.object(apt.subprocess, 'run') as run:
            for profile, suite in [('full','trixie'), ('core','bookworm'), ('core','trixie')]:
                with self.assertRaises(ValueError):
                    apt.developer_action('developer-install', profile, '1-1+'+suite+'.local2')
            run.assert_not_called()

    def test_hold_record_cannot_release_foreign_packages(self):
        with patch.object(apt, 'lock'), patch.object(apt, 'developer_state'), \
                patch.object(apt, 'installed_application', return_value={apt.CORE:'1'}), \
                patch.object(apt, 'split_receipt', return_value={apt.CORE:{'version':'1'}}), \
                patch.object(apt, 'run', return_value=apt.DRIVER), patch.object(apt, 'hold_identity', return_value=[1]), \
                patch.object(apt, 'contents', return_value=json.dumps(dict(installed={apt.CORE:'1'}, identity=[1], owned=[apt.DRIVER]))), \
                patch.object(apt.subprocess, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'ownership changed'):
                apt.change_developer_holds('core', '1', release=True)
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
