#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Select application startup integration and retire attributable non-RP1 files."""
import argparse
import re
import stat
import subprocess
from pathlib import Path

import install_ownership as owner
import install_runtime_reconcile as startup
import rp1_qualification as qualification

COMPATIBLE = Path('/proc/device-tree/compatible')
# Board/SoC pairs from the installer's supported Raspberry Pi model table.
BOARDS = {
    'bcm2712': {'5-model-b', '5-compute-module'},
    'bcm2711': {'400', '4s-compute-module', '4-compute-module', '4-model-b'},
    'bcm2837': {'3-plus-compute-module', '3-compute-module', '0-compute-module',
                '3-model-a-plus', '3-model-b-plus', '3-model-b', 'model-zero-2-w'},
    'bcm2836': {'2-model-b'},
    'bcm2835': {'compute-module', 'model-a-plus', 'model-b-plus', 'model-b-rev2',
                'model-a', 'model-b', 'model-zero', 'model-zero-w'},
}
# Exact application companion shipped at 775ac080:scripts/route_application.py.
LEGACY_ROUTE = '3d03c02db2a13feb32f29ee44d921635a44c2aeb97f7cebdfc512e8c025c463b'


def hardware(path=COMPATIBLE):
    raw = path.read_bytes()
    try:
        entries = raw.decode('ascii').split('\0')
    except UnicodeDecodeError as error:
        raise ValueError(f'{path}: malformed compatible strings') from error
    if entries.pop() or any(not re.fullmatch(r'[a-zA-Z0-9,._+-]+', s) for s in entries):
        raise ValueError(f'{path}: malformed compatible strings')
    models = [s.removeprefix('raspberrypi,') for s in entries if s.startswith('raspberrypi,')]
    chips = [s.removeprefix('brcm,') for s in entries if s.startswith('brcm,')]
    if len(models) != 1 or len(chips) != 1 or models[0] not in BOARDS.get(chips[0], ()):
        raise ValueError(f'{path}: unrecognized or conflicting board and SoC: {entries}')
    return 'rp1' if chips[0] == 'bcm2712' else 'non-rp1'


def route_files(root, action):
    receipt = owner.physical(root, owner.STATE)
    startup.read(receipt)  # Verify the receipt's location before relying on it for retirement.
    try:
        record = owner.load(root)
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError(f'{receipt}: {error}') from error
    if action == 'uninstall' and record and record['phase'] != 'complete':
        raise ValueError(f'{receipt}: incomplete installation must be recovered before uninstall')
    files = record['files'] if record else {}
    selected = {}
    for name in [owner.CODE, *(key for key in files if key.startswith('/usr/local/lib/wsprrypi/__pycache__/'))]:
        path = owner.physical(root, name)
        if name != owner.CODE and path.parent != owner.physical(root, '/usr/local/lib/wsprrypi/__pycache__'):
            raise ValueError(f'{path}: invalid cache receipt path')
        raw = startup.read(path)
        if raw is None:
            continue
        item = files.get(name)
        actual = owner.digest(raw)
        if item is None:
            owned = name == owner.CODE and actual == LEGACY_ROUTE and stat.S_IMODE(path.stat().st_mode) == 0o755
        else:
            owned = not item['preserve'] and actual == item['sha256']
        if not owned:
            raise ValueError(f'{path}: modified or unattributed companion retained')
        selected[path] = actual
    return selected


def retirement_plan(action, root):
    # A provider installation or binding on non-RP1 hardware can still have
    # recovery obligations. Its owner must resolve the contradiction.
    for name in (qualification.OWNERSHIP, startup.installer.UNRECOGNIZED_RECORD, startup.recovery.BINDING):
        path = owner.physical(root, str(name))
        if startup.read(path) is not None:
            raise ValueError(f'{path}: RP1 provider state conflicts with non-RP1 hardware')
    selected = route_files(root, action)
    if action == 'install':
        owner.begin(root, startup.ROOT, preflight_retirement=True)
    evidence = qualification.remove_runtime(check_only=True)
    hooks = startup.apply(remove=True, check_only=True, legacy=True)
    if not hooks:
        startup.assert_hooks_detached(include_worker=True)
        startup.assert_worker_idle()
    return selected, evidence, hooks


def retire(action, plan=False, root=Path('/')):
    # A dry run and an empty installation must never create the worker lock.
    with startup.worker_lock(existing_only=True):
        selected, evidence, hooks = retirement_plan(action, root)
    if plan:
        print('Omit RP1 startup integration on this hardware.')
        for path in [*hooks, *evidence, *selected]:
            print(f'Would retire {path}')
        return
    if not (selected or evidence or hooks):
        return
    with startup.worker_lock():
        selected, _, _ = retirement_plan(action, root)
        startup.apply(remove=True, legacy=True)
        if selected:
            startup.assert_hooks_detached(include_worker=True)
            startup.assert_worker_idle()
        qualification.remove_runtime()
        for path, expected in selected.items():
            if owner.digest(startup.read(path)) != expected:
                raise ValueError(f'{path}: changed during retirement')
            path.unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('classify', 'install', 'uninstall'))
    parser.add_argument('--plan', action='store_true')
    args = parser.parse_args()
    try:
        kind = hardware()
        if args.action == 'classify':
            print(kind)
        elif kind == 'non-rp1':
            retire(args.action, args.plan)
        else:
            raise ValueError('RP1 hardware cannot enter non-RP1 retirement')
    except (OSError, ValueError, TypeError, KeyError, startup.installer.ContractError,
            subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
