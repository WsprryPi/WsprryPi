#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Use only in the offline disposable container described in README.md."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
import re
import ssl
import threading
from urllib.parse import unquote
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

from candidate import run
import distribution as d
import metadata_expiry as monitor

INPUTS = Path('/inputs')
TAG = 'apt-20261224.1'


def pool_target(path):
    # Model incoming URL normalization for the two escapes emitted by APT.
    # Only tilde is unreserved. Keep plus encoded through the wildcard match.
    path = re.sub('%7[eE]', '~', path)
    path = path.replace('%2b', '%2B')
    match = re.fullmatch(r'/pool/([^/]+)/([^/]+)~rc\.([^/]+)\.deb', path)
    if match:
        return match.expand(r'/WsprryPi/apt/releases/download/\1/\2.rc.\3.deb')
    return '/WsprryPi/apt/releases/download/' + path.removeprefix('/pool/')


def copy_downloads(target):
    target.mkdir()
    for asset, name in d.github_names(d.pins(TAG)).items():
        shutil.copyfile(INPUTS/name, target/asset)


class Redirect(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory='/tmp/apt-test', **kwargs)

    def do_GET(self):
        # Route both production path templates entirely over loopback.
        path = self.path
        if path.startswith(('/pool/', '/dists/')):
            target = ('/apt' + path if path.startswith('/dists/') else
                      pool_target(path))
            self.send_response(302)
            self.send_header('Content-Length', '0')
            self.send_header('Location', 'https://127.0.0.1:' + str(self.server.server_port) + target)
            self.end_headers()
            return
        if path.startswith('/apt/dists/'):
            self.path = path.removeprefix('/apt')
        elif path.startswith('/WsprryPi/apt/releases/download/'):
            self.path = '/downloads/' + path.removeprefix('/WsprryPi/apt/releases/download/')
            self.server.assets.add(unquote(self.path))
        else:
            return self.send_error(404)
        super().do_GET()


class Distribution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d.require(Path('/.dockerenv').exists() and os.environ.get('GNUPGHOME') == '/keys' and
                  run('stat', '-f', '-c', '%T', '/keys') == 'tmpfs' and
                  not list(Path('/keys').iterdir()) and
                  all(p.parent.name == 'lo' or not int(p.read_text(), 16) & 1
                      for p in Path('/sys/class/net').glob('*/flags')), 'use offline disposable keys only')
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.stage = cls.root/'preview'
        cls.now = int(time.time())
        cls.digest = d.prepare(INPUTS, TAG, cls.stage, cls.now)
        cls.metadata = d.verify(cls.stage, cls.digest, cls.now)
        gpg = ['gpg', '--batch', '--pinentry-mode', 'loopback', '--passphrase', '']
        subprocess.run(gpg+['--quick-gen-key', 'Test <test@example.invalid>', 'ed25519', 'cert', '1y'], check=True)
        def fingerprints():
            return [r.split(':')[9] for r in run('gpg', '--with-colons', '-k').splitlines()
                    if r.startswith('fpr:')]
        subprocess.run(gpg+['--quick-add-key', fingerprints()[0], 'ed25519', 'sign', '1y'], check=True)
        cls.primary, cls.signer = fingerprints()
        cls.key = subprocess.check_output(gpg+['--export', cls.primary])
        cls.signatures = cls.sign(cls.metadata, cls.root)

    @classmethod
    def sign(cls, metadata, root):
        signatures = {}
        for suite in d.SUITES:
            base = 'dists/'+suite+'/'
            path = root/suite
            path.write_bytes(subprocess.check_output(['gpg', '--batch', '--local-user', cls.signer+'!',
                '--digest-algo', 'SHA256', '--clearsign'], input=metadata[base+'Release']))
            signatures[base+'InRelease'] = path
        return signatures

    def check_selection(self, stage, suite, abi, arch, n):
        repo = stage/'pages'
        key = stage.parent/'test.gpg'
        work = stage/f'{suite}-{arch}'
        lists = work/'lists'
        lists.mkdir(parents=True)
        status = work/'status'
        old = f'2.4-1+wsprrypi{abi}u1'
        status.write_text('' if not n else
            f'Package: picotool\nStatus: install ok installed\nArchitecture: {arch}\n'
            f'Version: {old}\nDescription: installed tool\n\n')
        source = work/'source.list'
        apt = ['apt-get', '-o', f'APT::Architecture={arch}', '-o', f'Dir::State::status={status}',
               '-o', f'Dir::State::lists={lists}', '-o', 'Dir::Etc::sourceparts=-',
               '-o', f'Dir::Etc::sourcelist={source}', '-o', 'APT::Update::Error-Mode=any']
        policy = ['apt-cache', *apt[1:]]
        trio = ['wsprrypi', 'wsprrypi-web', 'wsprrypi-core']
        driver = 'rp1-gpclk-dkms'
        # Use the same cache for both views. A private refresh cannot enroll another client.
        def select(components):
            source.write_text(f'deb [signed-by={key}] file:{repo} {suite} {components}\n')
            run(*apt, 'update')

        select('main testing development node node-testing node-development')
        self.assertIn('~rc.3', run(*policy, 'madison', *trio))
        select('main node')
        self.assertFalse(run(*policy, 'madison', *trio))
        if n:
            self.assertIn('3.2-1', run(*policy, 'madison', driver))
        select('main testing node node-testing')
        current = source.read_text()
        for legacy in ('main', 'main testing', 'main testing development'):
            source.write_text(f'deb [signed-by={key}] file:{repo} {suite} {legacy}\n')
            self.assertFalse(run(*policy, 'madison', *trio, driver))
            self.assertIn('picotool', run(*policy, 'madison', 'picotool'))
        source.write_text(current)
        request = ['wsprrypi', 'picotool'] if n else ['wsprrypi']
        result = subprocess.run(apt+['-s','--no-remove','install',*request], text=True, capture_output=True)
        if n == 4:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('picotool', result.stdout+result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f'Inst picotool [{old}] (2.5' if n else 'Inst picotool (2.4', result.stdout)
            self.assertNotIn('Inst rp1-gpclk-dkms', result.stdout)

    def test_independent_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = root/'inputs'
            inputs.mkdir()
            shutil.copyfile(INPUTS/d.BOOT, inputs/d.BOOT)
            # Build inert trios. The frozen station binaries still require RP1.
            def add(name, version, arch, depends=''):
                control = root/'empty/DEBIAN/control'
                control.parent.mkdir(parents=True, exist_ok=True)
                control.write_text(f'Package: {name}\nVersion: {version}\nArchitecture: {arch}\n'
                                   'Maintainer: Test <test@example.invalid>\nDescription: fixture\n'
                                   + (f'Depends: {depends}\n' if depends else ''))
                subprocess.run(['dpkg-deb', '--build', '--root-owner-group', root/'empty', inputs],
                               check=True, stdout=subprocess.DEVNULL)

            for suite, abi in [('bookworm', 12), ('trixie', 13)]:
                v = '4.0~rc.3-1+' + suite + '.1'
                add('wsprrypi', v, 'all', f'wsprrypi-core (= {v}), wsprrypi-web (= {v})')
                add('wsprrypi-web', v, 'all', f'wsprrypi-core (= {v})')
                for arch in d.CPUS:
                    add('wsprrypi-core', v, arch, 'picotool (>= 2.3), picotool (<< 3~)')
                    add('picotool', f'2.4-1+wsprrypi{abi}u1', arch)
            review = root/'approval.json'
            station = None
            for n in range(5):
                if n == 1:
                    add('rp1-gpclk-dkms', '3.1-1', 'all')
                if n == 2:
                    add('rp1-gpclk-dkms', '3.2-1', 'all')
                if n in (3, 4):
                    upstream = '2.5' if n == 3 else '3.0'
                    for abi in (12, 13):
                        for arch in d.CPUS:
                            add('picotool', f'{upstream}-1+wsprrypi{abi}u1', arch)
                tag = f'apt-9.{n}'
                stage = root/tag
                inventory = {f.name: d.sha(f.read_bytes()) for f in inputs.iterdir()}
                unchanged = {k:v for k,v in inventory.items() if k.startswith('wsprrypi')}
                if station is None:
                    station = unchanged
                self.assertEqual(station, unchanged)
                signer = next(k for k,v in d.ROLES.items() if v == 'routine')
                review.write_text(d.json.dumps(dict(release_tag=tag, authorized=True,
                    primary=d.PRODUCTION_PRIMARY, signer=signer, packages=inventory)))
                approval = review, d.sha(review.read_bytes())
                digest = d.prepare(inputs, tag, stage, self.now, approval)
                metadata = d.verify(stage, digest, self.now, role='routine')
                with self.assertRaisesRegex(ValueError, 'signer'):
                    d.verify(stage, digest, self.now, role='emergency')
                # Use APT's policy, including a retained compatible version below
                # an incompatible preferred candidate. Only inert test packages.
                if n in (0, 3, 4):
                    repo = stage/'pages'
                    key = root/'test.gpg'
                    key.write_bytes(self.key)
                    previous = d.assemble(metadata, self.sign(metadata, stage), repo, None,
                                          self.key, self.primary, self.signer)
                    root.chmod(0o755)
                    stage.chmod(0o755)
                    for suite, abi in [('bookworm', 12), ('trixie', 13)]:
                        for arch in d.CPUS:
                            with self.subTest(stage=n, suite=suite, arch=arch):
                                self.check_selection(stage, suite, abi, arch, n)
                if n == 3:
                    renewed = root/'renew'
                    later = self.now + 86400
                    updated = d.prepare(inputs, tag, renewed, later, approval)
                    self.assertNotEqual(updated, digest)
                    downloads = root/'copies'
                    downloads.mkdir()
                    for asset, name in d.github_names(inventory).items():
                        shutil.copyfile(inputs/name, downloads/asset)
                    refreshed = d.verify(renewed, updated, later, downloads=downloads, role='routine')
                    for name in metadata:
                        self.assertEqual(metadata[name] != refreshed[name], name.endswith('/Release'))
                    d.assemble(refreshed, self.sign(refreshed, renewed), renewed/'pages', (repo, previous),
                               self.key, self.primary, self.signer)
            changed = d.json.loads(review.read_bytes())
            for overrides in ({'authorized': False}, {'signer': d.PRODUCTION_PRIMARY},
                              {'primary': self.primary}, {'release_tag': 'apt-999'},
                              {'packages': {**inventory, d.BOOT: '0'*64}}):
                review.write_text(d.json.dumps({**changed, **overrides}))
                with self.assertRaises(ValueError):
                    d.prepare(inputs, tag, root/'refused', self.now, (review, d.sha(review.read_bytes())))
                self.assertFalse((root/'refused').exists())
            # An empty working directory cannot erase published identities.
            add('rp1-gpclk-dkms', '2.0.6-1', 'all')
            prior = inputs/'rp1-gpclk-dkms_2.0.6-1_all.deb'
            fresh = root/'fresh'
            fresh.mkdir()
            review.write_text(d.json.dumps({**changed, 'packages': {**inventory, prior.name: d.sha(prior.read_bytes())}}))
            with self.assertRaisesRegex(ValueError, 'published'):
                d.prepare(inputs, tag, fresh/'bad', self.now, (review, d.sha(review.read_bytes())))
            prior.unlink()
            changed['release_tag'] = 'apt-9.0'
            review.write_text(d.json.dumps(changed))
            with self.assertRaisesRegex(ValueError, 'changed immutable'):
                d.prepare(inputs, 'apt-9.0', root/'conflict', self.now, (review, d.sha(review.read_bytes())))
            self.assertFalse((root/'conflict').exists())
            with self.assertRaisesRegex(ValueError, 'immutable'):
                d.prepare(inputs, TAG, root/'reuse', self.now, approval)
            with self.assertRaisesRegex(ValueError, 'approval'):
                d.prepare(inputs, 'apt-99', root/'unknown', self.now)
            review.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'unreviewed'):
                d.prepare(inputs, tag, root/'modified', self.now, approval)

    def test_metadata_lifetime(self):
        for suite in d.SUITES:
            release = self.metadata[f'dists/{suite}/Release']
            expected = d.email.utils.formatdate(self.now + 180 * 86400, usegmt=True)
            self.assertEqual(monitor.assess(release, suite, self.now), (None, expected))
        d.verify(self.stage, self.digest, self.now + 180 * 86400 - 1)

    def test_previous_deadline(self):
        stage = self.root/'previous-weekly'
        shutil.copytree(self.stage, stage)
        weekly = d.indexes(stage/'assets', TAG, self.now, d.pins(TAG), lifetime=7 * 86400)
        for name, content in weekly.items():
            (stage/'unsigned'/name).write_bytes(content)
        manifest = d.review(TAG, self.now, weekly, d.pins(TAG), None)
        (stage/'review.json').write_bytes(manifest)
        deadline = self.now + 7 * 86400
        self.assertEqual(d.verify(stage, d.sha(manifest), deadline - 1), weekly)
        with self.assertRaisesRegex(ValueError, 'expired snapshot'):
            d.verify(stage, d.sha(manifest), deadline)

    def test_pins(self):
        with self.assertRaises(ValueError):
            d.prepare(INPUTS, '../bad', self.root/'bad', self.now)
        with self.assertRaises(FileExistsError):
            d.prepare(INPUTS, TAG, self.stage, self.now)
        with self.assertRaises(ValueError):
            d.verify(self.stage, '0'*64, self.now)
        for when in (self.now-1, self.now+d.LIFETIME):
            with self.assertRaisesRegex(ValueError, 'future or expired'):
                d.verify(self.stage, self.digest, when)

    def test_release_binding(self):
        review = d.json.loads((self.stage/'review.json').read_bytes())
        self.assertEqual(review['source'], 'b81628d891708693c45840319c8995cccbd53ac4')
        self.assertIn('rp1-gpclk-dkms_2.0.6-1_all.deb', review['assets'])
        old = d.pins('apt-20261222.1')
        self.assertIn('rp1-gpclk-dkms_2.0.4-1_all.deb', old)
        self.assertEqual(len(set(old) & set(review['assets'])), 5)
        with self.assertRaisesRegex(ValueError, 'incomplete or extra assets'):
            d.prepare(INPUTS, 'apt-20261222.1', self.root/'wrong-tag', self.now)
        mixed = self.root/'mixed'
        shutil.copytree(INPUTS, mixed)
        core = next(mixed.glob('wsprrypi-core_*.deb'))
        core.write_bytes(b'altered')
        with self.assertRaisesRegex(ValueError, 'wrong asset'):
            d.prepare(mixed, TAG, self.root/'altered', self.now)
        core.rename(mixed/core.name.replace('.7_arm', '.3_arm'))
        with self.assertRaisesRegex(ValueError, 'incomplete or extra assets'):
            d.prepare(mixed, TAG, self.root/'wrong-version', self.now)

    def test_assets(self):
        copy = self.root/'downloads'
        shutil.copytree(INPUTS, copy)
        d.check_assets(copy, d.pins(TAG))
        extra = copy/'extra'
        extra.write_bytes(b'private')
        with self.assertRaises(ValueError):
            d.check_assets(copy, d.pins(TAG))
        extra.unlink()
        key = copy/d.BOOT
        key.unlink()
        with self.assertRaises(ValueError):
            d.check_assets(copy, d.pins(TAG))
        key.symlink_to(INPUTS/d.BOOT)
        with self.assertRaises(ValueError):
            d.check_assets(copy, d.pins(TAG))
        key.unlink()
        key.write_bytes(b'wrong key')
        with self.assertRaisesRegex(ValueError, 'wrong asset'):
            d.check_assets(copy, d.pins(TAG))

    def test_release_names(self):
        names = d.github_names(d.pins(TAG))
        self.assertEqual(len(names), 14)
        self.assertEqual(sum(a != n for a, n in names.items()), 8)
        with self.assertRaisesRegex(ValueError, 'collision'):
            d.github_names(['x_1~rc.1_all.deb', 'x_1.rc.1_all.deb'])
        for unsupported in ('x_1~~dev.1_all.deb', 'x_1~rc.1~rc.2_all.deb'):
            with self.assertRaisesRegex(ValueError, 'unsupported'):
                d.github_names([unsupported])
        for marker in ('~', '%7E', '%7e'):
            for plus in ('+', '%2B', '%2b'):
                path = f'/pool/{TAG}/wsprrypi_4.0.0{marker}rc.2.7-1{plus}trixie.7_all.deb'
                self.assertEqual(unquote(pool_target(path)),
                                 f'/WsprryPi/apt/releases/download/{TAG}/wsprrypi_4.0.0.rc.2.7-1+trixie.7_all.deb')
        for name in d.pins(TAG):
            self.assertEqual(pool_target(f'/pool/{TAG}/{name}'),
                             f'/WsprryPi/apt/releases/download/{TAG}/' + name.replace('~', '.'))

    def test_release_downloads(self):
        copies = self.root/'github'
        copy_downloads(copies)
        d.check_assets(copies, d.pins(TAG), github=True)
        with self.assertRaises(ValueError):
            d.check_assets(copies, d.pins(TAG))
        with self.assertRaises(ValueError):
            d.check_assets(INPUTS, d.pins(TAG), github=True)
        rc = next(copies.glob('*.rc.*'))
        alias = copies/rc.name.replace('.rc.', '~rc.')
        shutil.copyfile(rc, alias)
        with self.assertRaises(ValueError):
            d.check_assets(copies, d.pins(TAG), github=True)
        alias.unlink()
        rc.write_bytes(b'wrong package')
        with self.assertRaisesRegex(ValueError, 'wrong asset'):
            d.check_assets(copies, d.pins(TAG), github=True)

    def test_production_refusal(self):
        stage = self.root/'rehearsal'
        downloads = self.root/'independent'
        shutil.copytree(self.stage, stage)
        copy_downloads(downloads)
        output = self.root/'public'
        for name, path in self.signatures.items():
            d.write(stage/'signed'/name, path.read_bytes())
        command = ['python3', '-B', 'scripts/apt/distribution.py', 'assemble', stage, self.digest]
        for source, flags, reason in [
                (downloads, [], b'--first'),
                (stage/'assets', ['--first'], b'need separate downloads'),
                (downloads, ['--previous', stage], b'previous tree and digest'),
                (downloads, ['--first'], b'No public key')]:
            result = subprocess.run(command+[source, output, *flags], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(reason, result.stderr)
            self.assertFalse(output.exists())

    def test_unsigned(self):
        copy = self.root/'changed'
        shutil.copytree(self.stage, copy)
        (copy/'unsigned/dists/trixie/Release').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'changed metadata'):
            d.verify(copy, self.digest, self.now)

    def test_signature(self):
        release = self.metadata['dists/trixie/Release']
        signed = (self.root/'trixie').read_bytes()
        for data, message, key, primary, signer in [
                (signed+b'junk', release, self.key, self.primary, self.signer),
                (signed, release, self.key, self.primary, self.primary),
                (signed, release, self.key, '0'*40, self.signer),
                (signed, self.metadata['dists/bookworm/Release'], self.key, self.primary, self.signer),
                (signed, release, d.KEYRING.read_bytes(), d.PRODUCTION_PRIMARY, self.signer)]:
            with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                d.verify_signature(data, message, key, primary, signer)

    def test_pages(self):
        previous = self.root/'prior'
        old = 'dists/bookworm/main/binary-armhf/by-hash/SHA256/'+d.sha(b'old')
        d.write(previous/old, b'old')
        d.write(previous/'review.json', b'private')
        history = previous, d.tree_digest({old: b'old', 'review.json': b'private'})
        pages = self.root/'docs'
        d.assemble(self.metadata, self.signatures, pages, history, self.key, self.primary, self.signer)
        self.assertEqual(set(d.files(pages)), {old, '.nojekyll', *self.signatures} |
                         {k for k in self.metadata if not k.endswith('/Release')})
        (previous/old).write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'unreviewed previous'):
            d.assemble(self.metadata, self.signatures, self.root/'failed', history,
                       self.key, self.primary, self.signer)
        damaged = previous, d.tree_digest({old: b'changed', 'review.json': b'private'})
        with self.assertRaisesRegex(ValueError, 'damaged historical'):
            d.assemble(self.metadata, self.signatures, self.root/'failed', damaged,
                       self.key, self.primary, self.signer)
        self.assertFalse((self.root/'failed').exists())
        # Isolated APT clients use the disposable public key, never production trust.
        repo = Path('/tmp/apt-test')
        shutil.copytree(pages, repo)
        (repo/'downloads').mkdir()
        copy_downloads(repo/'downloads'/TAG)
        d.write(repo/'test.gpg', self.key)
        cert = repo/'cert'
        key = self.root/'tls-key'
        subprocess.run(['openssl', 'req', '-newkey', 'rsa:2048', '-x509', '-nodes', '-days', '1',
                        '-keyout', key, '-out', cert, '-subj', '/CN=localhost',
                        '-addext', 'subjectAltName=IP:127.0.0.1'], check=True, stderr=subprocess.PIPE)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        with ThreadingHTTPServer(('127.0.0.1', 0), Redirect) as server:
            server.socket = context.wrap_socket(server.socket, server_side=True)
            server.assets = set()
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                subprocess.run(['bash', 'scripts/apt/distribution_client.sh', str(repo), TAG,
                                str(server.server_port)], check=True)
            finally:
                server.shutdown()
                worker.join()
            self.assertEqual(server.assets, {f'/downloads/{TAG}/{name}' for name in d.github_names(d.pins(TAG))})


if __name__ == '__main__':
    unittest.main()
