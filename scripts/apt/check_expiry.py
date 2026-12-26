#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read only the pinned public archive export. Exit 1 for renewal, 2 for failure."""
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from station_bootstrap import ARCHIVE_KEY, PRODUCTION_PRIMARY, PUBLIC_SHA256

KEYRING = Path(__file__).with_name(ARCHIVE_KEY.name)
ROLES = {
    PRODUCTION_PRIMARY: 'primary',
    '02F24037ECC775EC99755A4CEB6D6A4B63063E32': 'routine',
    'B79AACD948BD04B07DAFCA571A068FAD97F3FD53': 'emergency',
}
NOTICE = timedelta(days=180)


def inspect_export(data):
    if hashlib.sha256(data).hexdigest() != PUBLIC_SHA256:
        raise ValueError('archive public keyring digest mismatch')
    with tempfile.TemporaryDirectory() as home:
        result = subprocess.run(
            ['gpg', '--no-options', '--homedir', home, '--batch', '--no-autostart',
             '--with-colons', '--with-subkey-fingerprint', '--show-keys'],
            input=data, stdout=subprocess.PIPE, check=True, timeout=30)
    return result.stdout.decode().splitlines()


def assess(rows, now):
    keys = {}
    for i, row in enumerate(rows):
        fields = row.split(':')
        kind = fields[0]
        if kind in ('sec', 'ssb'):
            raise ValueError('unexpected secret key')
        if kind not in ('pub', 'sub'):
            continue
        if len(fields) < 12 or i + 1 == len(rows) or not rows[i+1].startswith('fpr:'):
            raise ValueError('missing key details')
        identity = rows[i+1].split(':')
        if len(identity) < 10:
            raise ValueError('incomplete fingerprint')
        fingerprint = identity[9]
        if fingerprint not in ROLES or fingerprint in keys:
            raise ValueError('unrecognized or duplicate archive key')
        keys[fingerprint] = fields

    status = 0
    for fingerprint, role in ROLES.items():
        fields = keys.get(fingerprint)
        label = f'{role} {fingerprint}'
        if fields is None:
            print(f'INVALID {label} missing')
            status = 2
            continue
        kind, usage = ('pub', 'c') if role == 'primary' else ('sub', 's')
        if not fields[5].isdigit() or not fields[6].isdigit() or int(fields[6]) == 0:
            print(f'INVALID {label} missing or invalid lifetime')
            status = 2
            continue
        created = datetime.fromtimestamp(int(fields[5]), timezone.utc)
        expires = datetime.fromtimestamp(int(fields[6]), timezone.utc)
        deadline = expires - NOTICE
        if (fields[0] != kind or fields[1] not in ('-', 'q', 'n', 'm', 'f', 'u', 'o') or
                usage not in fields[11] or 'D' in fields[11] or (role == 'primary' and 's' in fields[11]) or
                not created <= now < expires):
            state = 'INVALID'
            status = 2
        elif now >= deadline:
            state = 'RENEW'
            status = max(status, 1)
        else:
            state = 'OK'
        print(f'{state} {label} expires {expires.isoformat()} renew by {deadline.isoformat()}')
    return status


def main():
    try:
        return assess(inspect_export(KEYRING.read_bytes()), datetime.now(timezone.utc))
    except (OSError, ValueError, OverflowError, subprocess.SubprocessError) as error:
        print(f'Archive key check failed: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
