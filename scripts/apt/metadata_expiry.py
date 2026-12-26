#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check both live signed APT releases without any signing credentials."""
import email.utils
import subprocess
import sys
import time

from distribution import KEYRING, LIFETIME, ROLES, SUITES, require, sha, verified_signer
from station_bootstrap import PRODUCTION_PRIMARY, PRODUCTION_REPO, PUBLIC_SHA256

DAY = 86400


def fetch(suite):
    return subprocess.check_output([
        'curl', '--disable', '--fail', '--silent', '--show-error', '--location',
        '--proto', '=https', '--proto-redir', '=https', '--max-redirs', '4',
        '--max-filesize', '1048576', '--max-time', '30', '--retry', '2',
        f'{PRODUCTION_REPO}/dists/{suite}/InRelease'], timeout=105)


def authenticate(data):
    key = KEYRING.read_bytes()
    require(sha(key) == PUBLIC_SHA256, 'unexpected public keyring')
    release = data.partition(b'\n\n')[2].partition(b'-----BEGIN PGP SIGNATURE-----')[0]
    signer = verified_signer(data, release, key, PRODUCTION_PRIMARY)
    require(ROLES.get(signer) in ('routine', 'emergency'), 'unexpected signing key')
    return release


def assess(release, suite, now):
    header, hashes = release.decode('ascii').split('\nSHA256:\n')
    require(hashes.strip(), 'empty index list')
    fields = {}
    for line in header.splitlines():
        name, value = line.split(': ', 1)
        require(name.lower() not in fields, 'duplicate release field')
        fields[name.lower()] = value
    require(fields['origin'] == fields['label'] == 'WsprryPi'
            and fields['suite'] == fields['codename'] == suite, 'wrong archive or suite')

    def timestamp(value):
        date = email.utils.parsedate_to_datetime(value)
        require(date.tzinfo and email.utils.format_datetime(date, usegmt=True) == value,
                'invalid release date')
        return date.timestamp()

    created = timestamp(fields['date'])
    expiry = timestamp(fields['valid-until'])
    require(created <= now and 0 < expiry - created <= LIFETIME, 'future or invalid validity interval')
    require(expiry > now, 'metadata expired on ' + fields['valid-until'])
    threshold = next((days for days in (7, 14, 30) if expiry - now <= days * DAY), None)
    return threshold, fields['valid-until']


def main():
    status = 0
    for suite in SUITES:
        try:
            release = authenticate(fetch(suite))
            threshold, deadline = assess(release, suite, time.time())
            if threshold:
                print(f'::warning::{suite} APT metadata expires within {threshold} days ({deadline}). Renew now.')
                status = max(status, 1)
            else:
                print(f'{suite} APT metadata valid until {deadline}')
        except (OSError, ValueError, KeyError, TypeError, OverflowError, subprocess.SubprocessError) as exc:
            print(f'::error::{suite} APT metadata check failed: {exc}')
            status = 2
    return status


if __name__ == '__main__':
    sys.exit(main())
