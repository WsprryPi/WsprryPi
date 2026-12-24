#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Select a reviewed local snapshot only after validating its complete inventory."""
import argparse
import email.utils
import json
import os
from pathlib import Path
import re
import tempfile
import time

from candidate import release_tag, require, run, sha


def select(root, pointer, snapshot, expected, public, primary):
    require(re.fullmatch('[0-9a-f]{64}',snapshot), 'invalid snapshot')
    stage = root/'snapshots'/snapshot
    data = (stage/'inventory.json').read_bytes()
    require(sha(data) == expected, 'unreviewed inventory')
    inventory = json.loads(data)
    require(inventory['snapshot'] == snapshot and inventory['primary'] == primary, 'wrong snapshot identity')
    tag = release_tag(inventory)
    for item in inventory['packages']:
        name = Path(item['file']).name
        require(item['file'] == f'pool/{tag}/{name}' and name.endswith('.deb'), 'wrong pool path')
        data = (root/item['file']).read_bytes()
        require(len(data) == item['size'] and sha(data) == item['sha256'], 'incomplete pool')
    with tempfile.TemporaryDirectory() as home:
        gpg = ['gpg','--batch','--no-options','--homedir',home]
        run(*gpg,'--import',public)
        for suite in ('bookworm','trixie'):
            signed = stage/'dists'/suite/'InRelease'
            require(sha(signed.read_bytes()) == inventory['hashes'][suite+'/InRelease'], 'changed metadata')
            message = Path(home)/suite
            status = run(*gpg,'--status-fd=1','--output',message,'--decrypt',signed)
            valid = [s.split() for s in status.splitlines() if s.startswith('[GNUPG:] VALIDSIG ')]
            require(len(valid)==1 and valid[0][2]==inventory['signer'] and valid[0][-1]==primary,
                    'unexpected release signature')
            require(not any(flag in status for flag in ('EXPKEYSIG','REVKEYSIG','EXPSIG')), 'invalid signer')
            header, indexes = message.read_text().split('\nSHA256:\n')
            fields = dict(line.split(': ',1) for line in header.splitlines())
            require(fields['Suite']==suite and email.utils.parsedate_to_datetime(fields['Valid-Until']).timestamp()
                    > time.time(), 'expired or mismatched metadata')
            for line in indexes.splitlines():
                digest, size, path = line.split()
                require(inventory['hashes'][suite+'/'+path] == digest, 'wrong index')
                for f in (signed.parent/path, root/'dists'/suite/Path(path).parent/'by-hash/SHA256'/digest):
                    require(f.stat().st_size==int(size) and sha(f.read_bytes())==digest, 'incomplete index')
    with tempfile.NamedTemporaryFile(dir=pointer.parent, delete=False) as f:
        f.write((snapshot+'\n').encode())
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,pointer)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('root','pointer','snapshot','expected','public','primary'):
        parser.add_argument(name,type=Path if name in ('root','pointer','public') else str)
    select(**vars(parser.parse_args()))
