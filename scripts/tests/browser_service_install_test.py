# SPDX-License-Identifier: MIT
"""Station unit isolation and lifecycle boundaries."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class BrowserServiceInstall(unittest.TestCase):
    def test_units_preserve_privilege_and_restore_lifecycle_boundaries(self):
        browser = (ROOT / 'systemd/browser.service').read_text()
        backend = (ROOT / 'systemd/generic.service').read_text()
        for required in ('User=www-data', 'Group=www-data', 'StateDirectory=wsprrypi-web',
                         'NoNewPrivileges=true', 'PrivateDevices=true', 'InaccessiblePaths=-/var/lib/wsprrypi',
                         'Wants=wsprrypi.service', 'After=wsprrypi.service'):
            self.assertIn(required, browser)
        for dependency in ('Requires=', 'PartOf=', 'BindsTo='):
            self.assertNotIn(dependency, browser)
        self.assertIn('User=root', backend)
        self.assertIn('Group=www-data', backend)
        self.assertIn('RuntimeDirectoryMode=0750', backend)
        self.assertIn('RuntimeDirectory=wsprrypi', backend)
        maintenance = (ROOT / 'systemd/maintenance.service').read_text()
        self.assertIn('Before=wsprrypi.service', maintenance)
        self.assertIn('User=root', maintenance)
        self.assertIn('StateDirectoryMode=0700', maintenance)
        self.assertNotIn('Requires=wsprrypi', maintenance)

if __name__ == '__main__':
    unittest.main()
