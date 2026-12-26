#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify historical RP1 qualification evidence offline."""
import hashlib
import json
import os
from pathlib import Path
import stat

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {'rp1-qualification.json', 'rp1-qualification.schema.json', 'qualification_status.py', 'SHA256SUMS'}
BUNDLE_NAME = 'rp1-qualification'


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def strict_json(raw):
    def pairs(items):
        value = {}
        for key, item in items:
            require(key not in value, 'duplicate JSON field: ' + key)
            value[key] = item
        return value
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _: require(False, 'nonfinite JSON number'))


def lock_path():
    return ROOT / 'release_tools/rp1-qualification-lock.json'


def bundle_path():
    return ROOT / 'release_tools' / BUNDLE_NAME


def read(path, limit=4*1024*1024):
    for parent in path.parents:
        require(not parent.is_symlink(), 'symlink parent refused')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_size <= limit,
                'unsafe or oversized metadata file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(limit+1)
        require(len(data) <= limit, 'metadata limit exceeded')
        return data
    finally:
        os.close(fd)


def validate_assets(assets, lock):
    require(set(assets) == set(lock['assets']) == ASSETS, 'supplement asset set differs')
    for name, data in assets.items():
        require(sha(data) == lock['assets'][name], 'supplement digest differs: ' + name)
    sums = ''.join(lock['assets'][n] + '  ' + n + '\n' for n in sorted(ASSETS - {'SHA256SUMS'})).encode()
    require(assets['SHA256SUMS'] == sums, 'supplement checksum inventory differs')
    # Only the source-reviewed, digest-pinned supplemental interpreter is executed.
    scope = {'__name__': 'pinned_rp1_qualification'}
    exec(compile(assets['qualification_status.py'], 'pinned qualification_status.py', 'exec'), scope)
    metadata = scope['validate'](assets['rp1-qualification.json'], lock)
    return metadata, scope['interpret']


def evidence_assets(directory, lock):
    if not directory.exists() and not directory.is_symlink():
        raise FileNotFoundError('bundled evidence absent')
    require(directory.is_dir() and not directory.is_symlink(), 'unsafe evidence directory')
    require({p.name for p in directory.iterdir()} == ASSETS, 'bundled evidence asset set differs')
    assets = {name: read(directory / name) for name in ASSETS}
    validate_assets(assets, lock)
    return assets


def status(lock, route, report, ownership, directory=None):
    base = {'status': 'missing', 'state': 'Evidence missing', 'permissionGate': False,
            'applicationEligibility': 'WsprryPi band/mode policy'}
    try:
        require(isinstance(report, dict), 'malformed runtime inspection')
        safety = report.get('safety', {})
        base['operationalReady'] = safety.get('operationalReady', 'unknown')
        base['currentOutput'] = safety
        snapshot = report.get('manager', {}).get('idle', {}).get('state', {}).get('outputLifecycle', {}).get('snapshot', {})
        base['structuralCompatibility'] = {3: 'Compatible-unqualified', 4: 'Unavailable',
                                          5: 'Rejected'}.get(snapshot.get('compatibility'), 'Unknown')
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        report = {}
        base['providerInspection'] = str(error)
    try:
        assets = evidence_assets(directory or bundle_path(), lock)
        metadata, interpret = validate_assets(assets, lock)
    except FileNotFoundError:
        return base
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {**base, 'status': 'invalid', 'state': 'Evidence invalid', 'reason': str(error)}
    try:
        return interpret(metadata, report, route or report.get('routes', {}).get('active'), ownership)
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {**base, 'status': 'unattributed', 'state': 'Provider identity unverified', 'reason': str(error)}
