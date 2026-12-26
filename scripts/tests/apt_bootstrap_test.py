# SPDX-License-Identifier: MIT
"""Isolated checks of the optional-driver boundary."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apt_enrollment as apt


class Bootstrap(unittest.TestCase):
    def test_independent_driver_upgrade(self):
        with tempfile.NamedTemporaryFile() as archive, \
             patch.object(apt, 'run', return_value='rp1-gpclk-dkms') as inspect, \
             patch.object(apt, 'lock', side_effect=AssertionError('station transaction')):
            apt.before([archive.name+'\n'])
            inspect.assert_called_once_with('dpkg-deb', '-f', Path(archive.name), 'Package')

    def test_station_install(self):
        for profile, package in [('full', 'wsprrypi'), ('core', apt.CORE)]:
            with patch.object(apt, 'contents', return_value='{}'), \
                 patch.object(apt, 'verify_enrollment') as verify, \
                 patch.object(apt, 'check_bootstrap_station') as admission, \
                 patch.object(apt.subprocess, 'run') as run:
                apt.fresh_install(profile)
                verify.assert_called_once_with({})
                admission.assert_called_once_with({}, profile)
                run.assert_called_once_with(['apt-get','-y','--no-remove','install',package], check=True)


if __name__ == '__main__':
    unittest.main()
