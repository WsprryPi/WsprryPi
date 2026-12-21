# SPDX-License-Identifier: MIT
"""Exercise disposable release and failure cases with real dpkg and GnuPG."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from candidate import check_authority, build, sha, immutable
from select_snapshot import select


class Authority(unittest.TestCase):
    def test_rotation(self):
        rows = ['pub:u::::1:90000000:::::c:', 'fpr:::::::::P:',
                'sub:u::::1:30000000:::::s:', 'fpr:::::::::S:']
        with self.assertRaisesRegex(ValueError, 'two certified'):
            check_authority(rows, 'P', 'S', 2)
        for reserve in ('sub:r::::1:90000000:::::s:', 'sub:u::::1:2:::::s:', 'sub:u::::1:90000000:::::e:'):
            with self.assertRaisesRegex(ValueError, 'two certified'):
                check_authority(rows + [reserve, 'fpr:::::::::R:'], 'P', 'S', 2)
        rows += ['sub:u::::1:90000000:::::s:', 'fpr:::::::::R:']
        boundary = 30000000 - 180 * 86400
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            check_authority(rows, 'P', 'S', boundary - 1)
        with self.assertWarns(RuntimeWarning):
            check_authority(rows, 'P', 'S', boundary)
        with self.assertRaises(ValueError):
            check_authority(rows, 'P', 'S', 30000000)
        for state in ('r', 'd', 'e', 'i'):
            with self.assertRaises(ValueError):
                check_authority([r.replace('sub:u:', 'sub:'+state+':') for r in rows], 'P', 'S', 2)


@unittest.skipUnless(os.getenv('WSPRRYPI_TEST_ARCHIVE'), 'requires isolated release fixture')
class Archive(unittest.TestCase):
    def setUp(self):
        self.root = Path(os.environ['WSPRRYPI_TEST_ARCHIVE'])
        self.client = self.root/'vm/input'
        self.review = json.loads((self.root/'new.json').read_text())
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def attempt(self):
        f = self.tmp/'approval.json'
        f.write_text(json.dumps(self.review))
        build(self.root/'inputs', self.tmp/'repository', f, self.review['primary'], self.review['signer'])

    def test_withheld(self):
        self.review['authorized'] = False
        with self.assertRaisesRegex(ValueError,'not approved'):
            self.attempt()

    def test_suspension(self):
        self.review['suspended'] = True
        with self.assertRaisesRegex(ValueError, 'invalid review'):
            self.attempt()
        self.assertFalse((self.tmp/'repository').exists())

    def test_missing_dependency(self):
        packages = self.review['packages']
        del packages[next(k for k in packages if k.startswith('picotool_'))]
        with self.assertRaisesRegex(ValueError, 'missing dependencies'):
            self.attempt()
        self.assertFalse((self.tmp/'repository/snapshots').exists())

    def test_modified(self):
        self.review['packages'][next(iter(self.review['packages']))] = '0'*64
        with self.assertRaisesRegex(ValueError,'unapproved bytes'):
            self.attempt()

    def test_partial(self):
        packages = self.review['packages']
        del packages[next(k for k in packages if k.startswith('wsprrypi-web_'))]
        with self.assertRaisesRegex(ValueError,'partial station'):
            self.attempt()
        self.assertFalse((self.tmp/'repository/snapshots').exists())

    def test_immutable(self):
        f = self.tmp/'artifact'
        immutable(f,b'first')
        with self.assertRaisesRegex(ValueError,'changed immutable'):
            immutable(f,b'second')
        self.assertEqual(f.read_bytes(),b'first')

    def test_interruption(self):
        root = self.tmp/'repo'
        shutil.copytree(self.client/'feed', root)
        ptr = self.tmp/'current'
        def switch(name):
            snapshot = (self.client/name).read_text().strip()
            inventory = root/'snapshots'/snapshot/'inventory.json'
            select(root,ptr,snapshot,sha(inventory.read_bytes()),self.client/'test.gpg',self.review['primary'])
            self.assertEqual(ptr.read_text().strip(),snapshot)
        switch('old')
        old = ptr.read_bytes()
        path = next((root/'pool').glob('wsprrypi-core*179752839*'))
        saved = path.read_bytes()
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            switch('new')
        self.assertEqual(ptr.read_bytes(),old)
        path.write_bytes(saved)
        switch('new')
        current = ptr.read_bytes()
        previous = (root/'snapshots'/old.decode().strip()/'dists/bookworm/InRelease')
        signed = previous.read_bytes()
        previous.write_bytes(signed + b'junk')
        with self.assertRaisesRegex(ValueError, 'changed metadata'):
            switch('old')
        self.assertEqual(ptr.read_bytes(), current)
        previous.write_bytes(signed)
        switch('old')

    def test_order(self):
        versions = ['1~~dev.2','1~~dev.10','1~alpha.1','1~beta.1','1~rc.2','1~rc.10',
                    '1-1','1-1+trixie.local1','1-2']
        for a,b in zip(versions,versions[1:]):
            subprocess.run(['dpkg','--compare-versions',a,'lt',b],check=True)


if __name__ == '__main__':
    unittest.main()
