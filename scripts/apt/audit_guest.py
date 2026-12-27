#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check a fresh guest's serial log against a pinned, independently reviewed inventory."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def verify(log, manifest, digest, suite, cpu, profile):
    data = manifest.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('unexpected inventory')
    inventory = json.loads(data)
    output = log.read_text(errors='replace')
    if ('FAILED-line' in output or output.count('PASS-GUEST') != 1 or
            f'{suite} {cpu} ' not in output):
        raise ValueError('wrong guest or incomplete run')
    for stage in ('stable', 'testing', 'development', 'install', 'fresh', 'upgrade', 'rollback'):
        if 'PASS-' + stage not in output:
            raise ValueError('missing ' + stage)
    requests = set(re.findall(r'(candidate|objects)\.invalid (\S+) valid\s', output))
    for host in ('candidate', 'objects'):
        if (host, f'dists/{suite}/InRelease') not in requests:
            raise ValueError('missing Release hop')
    # After the initial redirect, APT can request by-hash directly on the object host.
    for component in ('main', 'testing', 'development', 'node', 'node-testing', 'node-development', 'insights-testing', 'insights-development'):
        prefix = f'{suite}/{component}/binary-{cpu}/'
        # APT skips zero-length indexes, including an unused node channel.
        if inventory['hashes'][prefix+'Packages'] == hashlib.sha256(b'').hexdigest():
            continue
        allowed = {('objects', f'dists/{prefix}by-hash/SHA256/{inventory["hashes"][prefix+name]}')
                   for name in ('Packages', 'Packages.gz')}
        if requests.isdisjoint(allowed):
            raise ValueError('missing index ' + prefix)
    expected = {'wsprrypi-core', 'picotool'}
    if any(Path(path).name.startswith('rp1-gpclk-dkms_') for _, path in requests):
        expected.add('rp1-gpclk-dkms')
    if profile == 'full':
        expected.update(('wsprrypi', 'wsprrypi-web'))
    entries = {row['file']: row for row in inventory['packages']
               if row['suite'] == suite and row['cpu'] == cpu}
    for name, version, arch, checksum in re.findall(r'PASS-bytes (\S+) (\S+) (\S+) ([a-f0-9]{64})', output):
        path = f'pool/{inventory["release_tag"]}/{name}_{version}_{arch}.deb'
        asset = 'WsprryPi/apt/releases/download/' + path.removeprefix('pool/').replace('~rc.', '.rc.', 1)
        if (name not in expected or entries.get(path, {}).get("sha256") != checksum or
                ('candidate', path) not in requests or ('objects', asset) not in requests):
            raise ValueError('unexpected package or missing hop ' + path)
        expected.remove(name)
    if expected:
        raise ValueError('missing packages ' + str(expected))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('digest')
    parser.add_argument('suite', choices=('bookworm', 'trixie'))
    parser.add_argument('cpu', choices=('armhf', 'arm64'))
    parser.add_argument('profile', choices=('core', 'full'))
    verify(**vars(parser.parse_args()))
