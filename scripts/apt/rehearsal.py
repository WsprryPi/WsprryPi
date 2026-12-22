#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Isolated trust rehearsal. Requires a fresh ephemeral GnuPG home."""
from pathlib import Path
import json
import os
import subprocess
import sys

from candidate import build, require, run, sha
from test_packages import package


def gpg(*args, data=None):
    return subprocess.check_output(['gpg','--batch','--pinentry-mode','loopback','--passphrase','',*args],
                                   input=data)


def identities():
    return [x.split(':')[9] for x in run('gpg','--with-colons','-k').splitlines() if x.startswith('fpr:')]


def expired_metadata(root, emergency):
    # Negative fixture only. Do not change any existing snapshot.
    for suite in ('bookworm', 'trixie'):
        dist = root/'feed/snapshots'/(root/'new').read_text().strip()/'dists'/suite
        release = (dist/'InRelease').read_bytes().split(b'\n\n', 1)[1].split(b'-----BEGIN PGP SIGNATURE')[0]
        dates = {b'Date': b'Sat, 01 Jan 2022 00:00:00 UTC',
                 b'Valid-Until': b'Sun, 02 Jan 2022 00:00:00 UTC'}
        lines = [line.split(b':')[0] + b': ' + dates[line.split(b':')[0]] + b'\n'
                 if line.split(b':')[0] in dates else line for line in release.splitlines(True)]
        (root/('expired-'+suite)).write_bytes(gpg('--local-user', emergency+'!', '--clearsign', data=b''.join(lines)))


def snapshots(out, primary, routine, emergency):
    inputs = out/'inputs'
    root = out/'vm/input'
    review = json.loads((out/'new.json').read_text())
    require(review['primary'] == primary and review['signer'] == routine, 'wrong test authority')
    require(identities() == [primary,routine,emergency], 'expected two test signers')
    require(gpg('--export',primary) == (out/'test.gpg').read_bytes(), 'unexpected public material')
    expired_metadata(root, emergency)
    # Back up only this disposable key to a second ephemeral home and prove recovery.
    recovery = Path('/keys/restore')
    recovery.mkdir(mode=0o700)
    gpg('--homedir', recovery,'--import', data=gpg('--export-secret-keys',primary))
    require(gpg('--homedir',recovery,'--export',primary)==gpg('--export',primary),'recovery failed')
    gpg('--homedir', recovery,'--quick-add-key',primary,'ed25519','sign','2y')
    # Use the restored authority for offline certification and retirement.
    new_public = gpg('--homedir',recovery,'--export',primary)
    successor = [x.split(':')[9] for x in run('gpg','--homedir',recovery,'--with-colons','-k').splitlines()
                 if x.startswith('fpr:')][-1]
    require(successor not in (primary,routine,emergency), 'successor missing')
    gpg('--import',data=gpg('--homedir',recovery,'--export-secret-keys',primary))

    def publish(name, signer, version, public):
        key = out/(name+'.gpg')
        key.write_bytes(public)
        package(inputs,'wsprrypi-archive-keyring',version,key)
        f = inputs/f'wsprrypi-archive-keyring_{version}_all.deb'
        review['packages'][f.name] = sha(f.read_bytes())
        review['signer'] = signer
        review['release_tag'] = 'apt-2-' + name
        approval = out/(name+'.json')
        approval.write_text(json.dumps(review, sort_keys=True))
        snapshot = build(inputs,root/'feed',approval,primary,signer)
        (root/name).write_text(snapshot+'\n')

    publish('overlap',routine,'1~test2',new_public)
    publish('switch',successor,'1~test2',new_public)
    gpg('--homedir',recovery,'--command-fd','0','--yes','--edit-key',primary,
        data=b'key 1\nrevkey\ny\n2\nTest retirement\n\ny\nsave\n')
    retired = gpg('--homedir',recovery,'--export',primary)
    rows = run('gpg','--homedir',recovery,'--with-colons','-k').splitlines()
    require([r.split(':')[4] for r in rows if r.startswith('sub:r:')] == [routine[-16:]], 'retirement failed')
    # Some clients still accept signatures made before revocation. Remove
    # the subkey from distributed trust as well as revoking it offline.
    retired = gpg('--homedir',recovery,'--export-filter','drop-subkey=fpr = '+routine,'--export',primary)
    publish('retired',successor,'1~test4',retired)
    publish('rescue',emergency,'1~test4',retired)
    (root/'successor').write_text(successor+'\n')


if __name__ == '__main__':
    require(os.environ.get('GNUPGHOME')=='/keys' and os.path.ismount('/keys') and
            Path('/.dockerenv').exists(), 'use only an isolated test container')
    out = Path(sys.argv[1])
    snapshots(out,*(out/'roles').read_text().splitlines())
