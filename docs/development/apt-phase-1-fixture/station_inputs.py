#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check offline, read-only inputs before starting a populated ARM64 guest."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

MANIFEST = 'rp1-gpclk-dkms-installation-manifest-v1.json'
BASE = '8a724016587a3ecccf038ee26067c01c15c8473f'
NEXT = '17012b0f530ae19b316456257f9fa881c066bab5'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def archive(directory, metadata, version, commit, digest, manifest_digest):
    data = (metadata / MANIFEST).read_bytes()
    check(hashlib.sha256(data).hexdigest() == manifest_digest, 'wrong manifest')
    record = json.loads(data)
    name = f'rp1-gpclk-dkms_{version}_all.deb'
    check(record['sourceCommit'] == commit and record['debianVersion'] == version
          and record['repository'] == 'WsprryPi/RP1-GPCLK-DKMS'
          and record['package'] == dict(name='rp1-gpclk-dkms', filename=name.replace("~", "."), sha256=digest),
          'archive binding differs')
    check(hashlib.sha256((directory / name).read_bytes()).hexdigest() == digest, 'wrong archive')
    return record


def source(directory, commit):
    def git(*args):
        return subprocess.check_output(['git', '--no-replace-objects', '--no-optional-locks',
                                        '-c', f'safe.directory={directory}', '-C', str(directory),
                                        *args], text=True).strip()
    actual = git('rev-parse', 'HEAD')
    dirty = git('status', '--porcelain', '--ignored')
    check(actual == commit and not dirty, f'{directory} differs: {actual} {dirty}')


def check_source(root, repeat):
    source(root / 'release', BASE)
    source(root / 'provider', NEXT if repeat else BASE)


def verify(root, repeat):
    archive(root / 'candidate', root / 'candidate', '2.0.0-1', BASE,
            '348b9fbce0425630fcd17b104d3328577653fecb313e8de0314beb0000b541ad',
            'd636afaaa0ca37cf68574e44c544673730624b9e1b95eeddf1b75e62d04c930a')
    archive(root / 'baseline', root / 'previous', '2.0.0~0-1', BASE,
            '83569b9c4ce605f61cf9a55028c727600456107d6489d2e8d6baad60ef3294c2',
            '5bf1c2673e4d84365fd6c767d22ffa93edeecfbfda56d33a8f9f611efd9c05c5')
    if repeat:
        directory = root / 'successor'
        record = archive(directory, directory, '2.0.1-1', NEXT,
                         '0ada001ab1de24a6147e816c0eda36d6fd7eeaccf1b118fb7745d4cdf9596496',
                         '0f0740e6c44045bed7465178f2f75f88b0846ca2f0af2ecbb530e469fdeef169')
        release = json.loads((directory / 'fixture.json').read_bytes())
        tag = record['releaseTag']
        check((directory / 'refs.txt').read_text() == f'{NEXT} refs/tags/{tag}^{{}}\n',
              'wrong offline tag')
        names = [record['package']['filename'], MANIFEST, 'SHA256SUMS']
        hashes = {name: hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in names}
        check((directory / 'SHA256SUMS').read_text() == ''.join(
            f'{hashes[name]}  {name}\n' for name in names[:-1]), 'wrong offline checksums')
        prefix = f"https://github.com/{record['repository']}/releases/download/{tag}/"
        assets = [dict(name=name, state='uploaded', browser_download_url=prefix + name,
                       digest='sha256:' + hashes[name]) for name in names]
        check(release == dict(tag_name=tag, draft=False, prerelease=False, assets=assets,
                              published_at='2026-12-13T00:00:00Z', name='TEST ONLY'),
              'invalid offline successor')
    print('Station inputs verified', BASE, NEXT if repeat else '')


if __name__ == '__main__':
    if sys.argv[1:] == ['--guest']:
        check_source(Path('/'), Path('/fixture/mirror').is_dir())
    else:
        verify(Path('/'), sys.argv[1].startswith(('driver', 'provider', 'combined')))
