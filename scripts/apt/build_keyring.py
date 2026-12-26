#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the public bootstrap package without accessing a signing home."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from station_bootstrap import ARCHIVE_KEY, PUBLIC_SHA256, BOOTSTRAP_SHA256


def build(destination):
    public = Path(__file__).with_name(ARCHIVE_KEY.name).read_bytes()
    if hashlib.sha256(public).hexdigest() != PUBLIC_SHA256:
        raise ValueError('unexpected production keyring')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)/'root'
        target = root/ARCHIVE_KEY.relative_to('/')
        target.parent.mkdir(parents=True)
        target.write_bytes(public)
        control = root/'DEBIAN'
        control.mkdir()
        (control/'control').write_text(
            'Package: wsprrypi-archive-keyring\nVersion: 1\nArchitecture: all\n'
            'Section: misc\nPriority: optional\n'
            'Maintainer: WsprryPi Project <noreply@github.com>\n'
            'Description: OpenPGP public keys for the WsprryPi APT archive\n')
        # dpkg --verify uses this manifest. Bootstrap authentication uses SHA-256.
        checksum = hashlib.md5(public, usedforsecurity=False).hexdigest()
        (control/'md5sums').write_text(f'{checksum}  {target.relative_to(root)}\n')
        for path in [root, *root.rglob('*')]:
            path.chmod(0o755 if path.is_dir() else 0o644)
        deb = Path(tmp)/'wsprrypi-archive-keyring_1_all.deb'
        subprocess.run(['dpkg-deb', '--root-owner-group', '-Znone', '--build', root, deb],
                       env={'PATH': os.environ['PATH'], 'SOURCE_DATE_EPOCH': '1797941490'}, check=True)
        data = deb.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        print(digest, deb.name)
        if digest != BOOTSTRAP_SHA256:
            raise ValueError('unexpected bootstrap package digest')
        with (destination/deb.name).open('xb') as stream:
            stream.write(data)


if __name__ == '__main__':
    build(Path(sys.argv[1]))
