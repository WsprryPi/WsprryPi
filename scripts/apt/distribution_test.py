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

import distribution as d
import metadata_expiry as monitor

INPUTS = Path('/inputs')
TAG = 'apt-20261224.test'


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
    for asset, name in d.github_names(d.pins()).items():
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
                  d.run('stat', '-f', '-c', '%T', '/keys') == 'tmpfs' and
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
            return [r.split(':')[9] for r in d.run('gpg', '--with-colons', '-k').splitlines()
                    if r.startswith('fpr:')]
        subprocess.run(gpg+['--quick-add-key', fingerprints()[0], 'ed25519', 'sign', '1y'], check=True)
        cls.primary, cls.signer = fingerprints()
        cls.key = subprocess.check_output(gpg+['--export', cls.primary])
        cls.signatures = {}
        for suite in d.SUITES:
            base = 'dists/'+suite+'/'
            path = cls.root/suite
            path.write_bytes(subprocess.check_output(gpg+['--local-user', cls.signer+'!',
                             '--digest-algo', 'SHA256', '--clearsign'], input=cls.metadata[base+'Release']))
            cls.signatures[base+'InRelease'] = path

    def test_metadata_lifetime(self):
        for suite in d.SUITES:
            release = self.metadata[f'dists/{suite}/Release']
            expected = d.email.utils.formatdate(self.now + 180 * 86400, usegmt=True)
            self.assertEqual(monitor.assess(release, suite, self.now), (None, expected))
        d.verify(self.stage, self.digest, self.now + 180 * 86400 - 1)

    def test_previous_deadline(self):
        stage = self.root/'previous-weekly'
        shutil.copytree(self.stage, stage)
        weekly = d.indexes(stage/'assets', TAG, self.now, lifetime=7 * 86400)
        for name, content in weekly.items():
            (stage/'unsigned'/name).write_bytes(content)
        manifest = d.review(TAG, self.now, weekly)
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
        d.check_assets(copy)
        extra = copy/'extra'
        extra.write_bytes(b'private')
        with self.assertRaises(ValueError):
            d.check_assets(copy)
        extra.unlink()
        key = copy/d.BOOT
        key.unlink()
        with self.assertRaises(ValueError):
            d.check_assets(copy)
        key.symlink_to(INPUTS/d.BOOT)
        with self.assertRaises(ValueError):
            d.check_assets(copy)
        key.unlink()
        key.write_bytes(b'wrong key')
        with self.assertRaisesRegex(ValueError, 'wrong asset'):
            d.check_assets(copy)

    def test_release_names(self):
        names = d.github_names(d.pins())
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
        for name in d.pins():
            self.assertEqual(pool_target(f'/pool/{TAG}/{name}'),
                             f'/WsprryPi/apt/releases/download/{TAG}/' + name.replace('~', '.'))

    def test_release_downloads(self):
        copies = self.root/'github'
        copy_downloads(copies)
        d.check_assets(copies, github=True)
        with self.assertRaises(ValueError):
            d.check_assets(copies)
        with self.assertRaises(ValueError):
            d.check_assets(INPUTS, github=True)
        rc = next(copies.glob('*.rc.*'))
        alias = copies/rc.name.replace('.rc.', '~rc.')
        shutil.copyfile(rc, alias)
        with self.assertRaises(ValueError):
            d.check_assets(copies, github=True)
        alias.unlink()
        rc.write_bytes(b'wrong package')
        with self.assertRaisesRegex(ValueError, 'wrong asset'):
            d.check_assets(copies, github=True)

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
            self.assertEqual(server.assets, {f'/downloads/{TAG}/{name}' for name in d.github_names(d.pins())})


if __name__ == '__main__':
    unittest.main()
