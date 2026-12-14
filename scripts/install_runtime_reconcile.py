#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Install/remove the fixed application startup files with attributable retries."""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

import rp1_gpclk_dkms_install as installer
import runtime_reconcile as recovery

ROOT = Path(__file__).resolve().parents[1]
STATE = Path('/var/lib/wsprrypi/rp1-startup-files.json')
OWNER_UID = 0
FILES = {
    '/usr/local/lib/wsprrypi/rp1-provider-requirements.json': ('config/rp1-provider-requirements.json', 0o644),
    '/usr/local/lib/wsprrypi/runtime_reconcile.py': ('scripts/runtime_reconcile.py', 0o755),
    '/usr/local/lib/wsprrypi/rp1_gpclk_dkms_install.py': ('scripts/rp1_gpclk_dkms_install.py', 0o755),
    '/etc/systemd/system/wsprrypi-rp1-reconcile.service': ('systemd/wsprrypi-rp1-reconcile.service', 0o644),
    '/etc/systemd/system/wsprrypi.service.d/92-rp1-reconcile.conf': ('systemd/92-rp1-reconcile.conf', 0o644),
}


def read(path):
    for parent in path.parents:
        if parent.is_symlink() or parent.exists():
            info = parent.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != OWNER_UID or info.st_mode & 0o022:
                raise ValueError('unsafe startup integration directory: '+str(parent))
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != OWNER_UID or info.st_mode & 0o022 or info.st_nlink != 1:
        raise ValueError('unsafe startup integration file: '+str(path))
    return path.read_bytes()


def digest(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


UNIT = 'wsprrypi-rp1-reconcile.service'
DROP_IN = '92-rp1-reconcile.conf'


def assert_worker_idle(check_backend=False):
    queries = [(['list-jobs'], {UNIT, 'wsprrypi.service'} if check_backend else {UNIT}),
               (['list-units', '--all', '--state=active,activating,deactivating,reloading'], {UNIT})]
    if check_backend:
        queries.append((['list-units', '--all', '--state=activating,deactivating,reloading'], {'wsprrypi.service'}))
    for query, protected in queries:
        result = subprocess.run(['/usr/bin/systemctl', *query, '--no-legend', '--plain', '--no-pager'],
                                capture_output=True, text=True, check=True)
        busy = protected.intersection(result.stdout.split())
        if busy:
            raise ValueError(f'{sorted(busy)[0]}: service transaction is active')


def check_unit_search_path(units):
    """Retain the installed configuration if removal would expose another copy."""
    manager = 'org.freedesktop.systemd1'
    result = subprocess.run(['/usr/bin/busctl', '--system', '--json=short', 'get-property',
                             manager, '/org/freedesktop/systemd1', manager + '.Manager', 'UnitPath'],
                            capture_output=True, text=True, check=True)
    prop = recovery.strict_json(result.stdout)
    if (not isinstance(prop, dict) or prop.get('type') != 'as' or not isinstance(prop.get('data'), list)
            or not prop['data'] or not all(isinstance(p, str) and Path(p).is_absolute() for p in prop['data'])):
        raise ValueError('systemd Manager.UnitPath: invalid unit search path')
    for name, installed in units.items():
        installed = Path(installed)
        relative = Path(name) if name == UNIT else Path('wsprrypi.service.d') / name
        for directory in prop['data']:
            candidate = Path(directory) / relative
            if candidate.parent.resolve() == installed.parent.resolve():
                continue
            try:
                candidate.lstat()
            except (FileNotFoundError, NotADirectoryError):
                continue
            raise ValueError(f'{candidate}: alternate systemd definition; retaining {installed}')


def loaded_commands(unit, *properties):
    result = subprocess.run(['/usr/bin/systemctl', 'show', unit, '-p', 'LoadState',
                             *(f'--property={name}' for name in properties)], capture_output=True, text=True)
    if result.returncode:
        if result.returncode == 4 and 'LoadState=not-found' in result.stdout.splitlines():
            return ''
        result.check_returncode()
    if not any(line.startswith('LoadState=') for line in result.stdout.splitlines()):
        raise ValueError(f'{unit}: cannot determine loaded configuration')
    return result.stdout


def assert_hooks_detached(*, include_worker=False):
    consumers = ['wsprrypi.service', UNIT] if include_worker else ['wsprrypi.service']
    for name in consumers:
        commands = loaded_commands(name, 'ExecCondition', 'ExecStartPre', 'ExecStart', 'ExecStartPost',
                                   'ExecStop', 'ExecStopPost', 'ExecReload')
        if any(token in commands for token in ('runtime_reconcile.py', 'route_application.py', UNIT)):
            source = loaded_commands(name, 'FragmentPath', 'DropInPaths')
            raise ValueError(f'{name}: loaded RP1 startup dependency retained ({source.strip()})')


def reload_units():
    subprocess.run(['/usr/bin/systemctl', 'daemon-reload'], check=True)


# Startup sources shipped at 775ac080. Match by exact inventory source and
# installed mode; these exceptions apply only to receiptless non-RP1 retirement.
LEGACY = {
    'scripts/runtime_reconcile.py': 'fa9d02f2893276b7d7b488d2b0cc80ef22626482fbdba392a9be90d11e83e66c',
    'scripts/rp1_gpclk_dkms_install.py': 'c1bcafe8a76b71de55620522b9fde10627f42d64b027860d94dafe1da48d3ba6',
    'systemd/92-rp1-reconcile.conf': '47b347115149a4d66a1452d4d07c76d00c4fcce5a5f0db8c7aa81c346c6cfd08',
    'systemd/wsprrypi-rp1-reconcile.service': '7f09b5685a900258d2daf6675d1207cea22c4c9050766c46730ba570cd4abbf0',
}


def apply(remove=False, check_only=False, legacy=False):
    target = {name: None if remove else digest((ROOT/source).read_bytes())
              for name, (source, unused) in FILES.items()}
    raw = read(STATE)
    try:
        record = recovery.strict_json(raw) if raw is not None else None
    except ValueError as error:
        raise ValueError(f'{STATE}: {error}') from error
    if raw is not None and record is None:
        raise ValueError(f'{STATE}: invalid null ownership record')
    if record is not None:
        if (not isinstance(record, dict) or set(record) != {'version', 'phase', 'before', 'after'} or
                type(record['version']) is not int or record['version'] != 1 or record['phase'] not in ('pending', 'complete') or
                any(not isinstance(record[key], dict) or not record[key] or not set(record[key]) <= set(FILES)
                    for key in ('before', 'after'))
                or set(record['before'])!=set(record['after']) or
                any(value is not None and (not isinstance(value, str) or not installer.SHA256.fullmatch(value))
                    for key in ('before', 'after') for value in record[key].values())):
            raise ValueError(f'{STATE}: invalid startup installation ownership record')
        # Additive application inventories never claim an existing new path.
        # Its absent recorded digest must match the actual destination below.
        for name in FILES:
            record['before'].setdefault(name,None)
            record['after'].setdefault(name,None)
        if record['phase'] == 'pending' and record['after'] != target:
            raise ValueError(f'{STATE}: retry the exact pending startup installation first')
    current = {name: digest(read(Path(name))) for name in FILES}
    for name, actual in current.items():
        allowed = ({None, target[name]} if record is None else
                   {record['before'][name], record['after'][name]} if record['phase'] == 'pending' else
                   {record['after'][name]})
        if legacy and remove and record is None and actual is not None:
            source, mode = FILES[name]
            if stat.S_IMODE(Path(name).stat().st_mode) == mode:
                allowed.add(LEGACY.get(source))
                allowed.add(digest((ROOT / source).read_bytes()))
        if actual not in allowed:
            raise ValueError('startup file differs from recorded ownership: '+name)
    checkpoint = None
    if remove:
        # A completed worker receipt is terminal application state. Validate it
        # before retiring any code; a pending, foreign or malformed receipt must
        # retain the recovery implementation and ownership transaction.
        checkpoint = read(recovery.CHECKPOINT)
        if checkpoint is not None:
            if record is None:
                raise ValueError(f'{recovery.CHECKPOINT}: checkpoint without startup ownership retained')
            if stat.S_IMODE(recovery.CHECKPOINT.stat().st_mode) != 0o600:
                raise ValueError(f'{recovery.CHECKPOINT}: unsafe reboot reconciliation checkpoint retained')
            try:
                value = recovery.validate_checkpoint(recovery.strict_json(checkpoint))
            except (ValueError, TypeError, KeyError, AttributeError, installer.ContractError) as error:
                raise ValueError(f'{recovery.CHECKPOINT}: {error}') from error
            if value['phase'] != 'complete':
                raise ValueError(f'{recovery.CHECKPOINT}: incomplete reboot reconciliation checkpoint retained')
    if remove and record is None and all(value is None for value in current.values()):
        return []
    units = {Path(name).name: name for name in FILES if Path(name).name in (UNIT, DROP_IN)}
    if remove and units:
        check_unit_search_path(units)
        assert_worker_idle(check_backend=True)
    if check_only:
        paths = [Path(name) for name, value in current.items() if value is not None]
        if checkpoint is not None:
            paths.append(recovery.CHECKPOINT)
        if record is not None:
            paths.append(STATE)
        return paths
    STATE.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    installer.atomic_json(STATE, {'version': 1, 'phase': 'pending',
                                  'before': current, 'after': target})
    order = list(FILES)
    if remove:
        front = [units[key] for key in (DROP_IN, UNIT) if key in units]
        order = front + [name for name in order if name not in front]
    for name in order:
        source, mode = FILES[name]
        path = Path(name)
        if digest(read(path)) != current[name]:
            raise ValueError('startup destination changed after planning: '+name)
        if remove:
            if path.exists(): path.unlink()
        else:
            path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix='.rp1-startup-', dir=path.parent)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    os.fchmod(stream.fileno(), mode)
                    stream.write((ROOT/source).read_bytes())
                    stream.flush()
                    os.fsync(stream.fileno())
                if digest(Path(temporary).read_bytes()) != target[name]:
                    raise ValueError('startup source changed during installation')
                os.replace(temporary, path)
            finally:
                if os.path.exists(temporary): os.unlink(temporary)
        if path.parent.exists():
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try: os.fsync(fd)
            finally: os.close(fd)
        if remove and name in units.values():
            # Also reload on a retry where the unlink already succeeded.
            reload_units()
            assert_hooks_detached(include_worker=path.name == UNIT)
            assert_worker_idle(check_backend=True)
    if not remove or not units:
        reload_units()
    installer.atomic_json(STATE, {'version': 1, 'phase': 'complete',
                                  'before': target, 'after': target})
    if remove:
        failed = subprocess.run(['/usr/bin/systemctl','is-failed','--quiet','wsprrypi-rp1-reconcile.service'],check=False)
        if failed.returncode == 0:
            subprocess.run(['/usr/bin/systemctl','reset-failed','wsprrypi-rp1-reconcile.service'],check=True)
        if checkpoint is not None:
            if read(recovery.CHECKPOINT) != checkpoint:
                raise ValueError('reboot reconciliation checkpoint changed during removal')
            recovery.CHECKPOINT.unlink()
            fd=os.open(recovery.CHECKPOINT.parent,os.O_RDONLY|os.O_DIRECTORY)
            try:os.fsync(fd)
            finally:os.close(fd)
        STATE.unlink()



@contextmanager
def worker_lock(existing_only=False):
    try:
        with recovery.Linux().lock(existing_only=existing_only):
            yield
    except recovery.ReconciliationBusy as error:
        raise ValueError(f'{recovery.LOCK}: reconciliation is active') from error


def install(remove=False):
    if os.geteuid() != 0: raise ValueError('root required')
    if remove and read(recovery.CHECKPOINT) is None and read(STATE) is None and all(read(Path(name)) is None for name in FILES):return
    with worker_lock():
        apply(remove)


if __name__ == '__main__':
    try:
        if sys.argv[1:] not in (['install'], ['remove']): raise ValueError('expected install or remove')
        install(sys.argv[1] == 'remove')
    except (OSError, ValueError, installer.ContractError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
