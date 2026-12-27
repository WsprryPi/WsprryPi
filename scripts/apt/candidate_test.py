# SPDX-License-Identifier: MIT
"""Exercise disposable release and failure cases with real dpkg and GnuPG."""
from pathlib import Path
from email.utils import parsedate_to_datetime
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from unittest.mock import patch
from candidate import component, validate, selected, package, release_tag, check_authority, build, sha, immutable
from select_snapshot import select


class Authority(unittest.TestCase):
    def test_node_channels(self):
        for version, shared, isolated in [('1', 'main', 'node'), ('1~rc', 'testing', 'node-testing'),
                                          ('1~dev', 'development', 'node-development')]:
            for name in ('wsprrypi', 'wsprrypi-core', 'wsprrypi-web', 'rp1-gpclk-dkms'):
                self.assertEqual(component(name, version), isolated)
                self.assertEqual(component(name, version, historical=True), shared)
            self.assertEqual(component('picotool', version), shared)

    def test_picotool_suite_is_independent_of_version(self):
        for version in ('2.3.1-1+wsprrypi13u1', '2.4.0-3+wsprrypi13u12'):
            self.assertTrue(selected('picotool', version, 'trixie'))
            self.assertFalse(selected('picotool', version, 'bookworm'))

    def test_independent_tool_versions(self):
        cell = [('wsprrypi', '1', 'wsprrypi-core (= 1), wsprrypi-web (= 1)', ''),
                ('wsprrypi-web', '1', 'wsprrypi-core (= 1)', ''),
                ('wsprrypi-archive-keyring', '1', '', ''),
                ('picotool', '2.2', '', ''), ('picotool', '2.4', '', '')]
        for relation in ('picotool', 'picotool, picotool-helper', 'picotool (>= 2.3)', 'picotool (>= 2.3), picotool (<< 3~)'):
            validate(cell + [('wsprrypi-core', '1', relation, '')])
        for relation in ('', 'picotool (>= )', 'picotool-helper'):
            with self.assertRaisesRegex(ValueError, 'malformed'):
                validate(cell + [('wsprrypi-core', '1', relation, '')])

    def test_ambiguous_station_suite(self):
        with self.assertRaisesRegex(ValueError, 'ambiguous suite'):
            selected('wsprrypi-core', '1+bookworm.1+trixie.1', 'bookworm')

    def test_optional_driver(self):
        path = Path('wsprrypi-core_1_arm64.deb')
        header = "Package: wsprrypi-core\nVersion: 1\nArchitecture: arm64\n"
        with patch('candidate.run', return_value=header+'Suggests: rp1-gpclk-dkms'):
            self.assertEqual(package(path)[0], 'wsprrypi-core')
        for field in ('Depends', 'Recommends', 'Pre-Depends'):
            with patch('candidate.run', return_value=header+field+': other,\n rp1-gpclk-dkms:any'):
                with self.assertRaisesRegex(ValueError, 'must not require RP1'):
                    package(path)

    def test_tag(self):
        for bad in (None, 2, '', 'latest', 'apt-latest', 'apt-1..2', 'apt-1.lock',
                    'apt-1/x', '../apt-1', 'apt-1%2fx', 'apt-1?x', 'apt-1#x',
                    'apt-1\n', 'apt-1 ', 'apt-1\\x', 'apt-1' + '0'*96):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'invalid release tag'):
                release_tag({'release_tag': bad})
        self.assertEqual(release_tag({'release_tag': 'apt-20261222.1'}), 'apt-20261222.1')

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

    def test_duplicate_tag(self):
        f = self.tmp/'approval.json'
        f.write_text('{"release_tag":"apt-99",' + json.dumps(self.review)[1:])
        with self.assertRaisesRegex(ValueError, 'duplicate approval field'):
            build(self.root/'inputs', self.tmp/'repository', f, self.review['primary'], self.review['signer'])

    def test_unreviewed_tag(self):
        del self.review['release_tag']
        with self.assertRaisesRegex(ValueError, 'invalid release tag'):
            self.attempt()
        self.assertFalse((self.tmp/'repository').exists())

    def test_tag_reuse(self):
        self.attempt()
        del self.review['packages'][next(k for k in self.review['packages'] if k.startswith('station-demo_'))]
        with self.assertRaisesRegex(ValueError, 'changed immutable'):
            self.attempt()

    def test_cross_release_identity(self):
        self.review['release_tag'] = 'apt-99'
        name = next(iter(self.review['packages']))
        prior = self.tmp/'repository/package-digests'/name
        immutable(prior, b'0'*64)
        with self.assertRaisesRegex(ValueError, 'changed package identity'):
            self.attempt()
        self.assertFalse((self.tmp/'repository/pool').exists())

    def test_paths(self):
        feed = self.client/'feed'
        for stage in ('old', 'provider', 'new', 'emergency'):
            snapshot = feed/'snapshots'/(self.client/stage).read_text().strip()
            inventory = json.loads((snapshot/'inventory.json').read_text())
            tag = 'apt-1-' + stage
            self.assertEqual(inventory['release_tag'], tag)
            for suite in ('bookworm', 'trixie'):
                signed = (snapshot/'dists'/suite/'InRelease').read_text()
                dates = [parsedate_to_datetime(line.split(': ', 1)[1]) for line in signed.splitlines()
                         if line.startswith(('Date: ', 'Valid-Until: '))]
                self.assertEqual((dates[1] - dates[0]).total_seconds(), 180 * 86400)
                for cpu in ('arm64', 'armhf'):
                    paths = [line.split(' ', 1)[1]
                             for index in (snapshot/'dists'/suite).glob(f'*/binary-{cpu}/Packages')
                             for line in index.read_text().splitlines() if line.startswith('Filename: ')]
                    rows = [r for r in inventory['packages'] if r['suite']==suite and r['cpu']==cpu]
                    self.assertTrue(paths)
                    self.assertCountEqual(paths, [r['file'] for r in rows])
                    for row in rows:
                        path = row['file']
                        self.assertEqual(path, f'pool/{tag}/{Path(path).name}')
                        self.assertEqual(sha((feed/path).read_bytes()), row['sha256'])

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

    def test_redirect_audit(self):
        from audit_guest import verify
        f = self.client/'feed/snapshots'/(self.client/'new').read_text().strip()/'inventory.json'
        inventory = json.loads(f.read_bytes())
        lines = ['trixie arm64 test', 'PASS-GUEST', 'candidate.invalid dists/trixie/InRelease valid',
                 'objects.invalid dists/trixie/InRelease valid']
        lines.extend('PASS-' + s for s in 'stable testing development install fresh upgrade rollback'.split())
        for path, digest in inventory['hashes'].items():
            if path.startswith('trixie/') and path.endswith('/binary-arm64/Packages'):
                lines.append(f'objects.invalid dists/{Path(path).parent}/by-hash/SHA256/{digest} valid')
        def download(name):
            row = next(r for r in inventory['packages'] if r['suite']=='trixie' and r['cpu']=='arm64'
                       and Path(r['file']).name.startswith(name+'_'))
            path = row['file']
            asset = path[5:].replace('~rc.', '.rc.')
            return [f'candidate.invalid {path} valid',
                    f'objects.invalid WsprryPi/apt/releases/download/{asset} valid',
                    f"PASS-bytes {name} {row['version']} {row['arch']} {row['sha256']}"]
        lines.extend(download('wsprrypi-core'))
        lines.extend(download('picotool'))
        log = self.tmp/'guest.log'
        args = log, f, sha(f.read_bytes()), 'trixie', 'arm64', 'core'
        log.write_text('\n'.join(lines)+'\n')
        verify(*args)
        good = log.read_text()
        log.write_text(''.join(line for line in good.splitlines(True) if '/node-testing/' not in line))
        with self.assertRaisesRegex(ValueError, 'missing index trixie/node-testing/binary-arm64/'):
            verify(*args)
        source, redirect, receipt = download('rp1-gpclk-dkms')
        log.write_text(good + '\n'.join([source, redirect, receipt]) + '\n')
        verify(*args)
        for incomplete in ([source, redirect], [redirect, receipt], [source, receipt],
                           [source, redirect, receipt[:-64] + '0'*64]):
            log.write_text(good + '\n'.join(incomplete) + '\n')
            with self.assertRaisesRegex(ValueError, 'missing packages|missing hop'):
                verify(*args)
        log.write_text(good.replace('.rc.', '~rc.'))
        with self.assertRaisesRegex(ValueError, 'missing hop'):
            verify(*args)
        log.write_text(good.replace('download/apt-1-new/', 'download/apt-1-old/'))
        with self.assertRaisesRegex(ValueError, 'missing hop'):
            verify(*args)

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
        path = next((root/'pool'/self.review['release_tag']).glob('wsprrypi-core*179752839*'))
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
