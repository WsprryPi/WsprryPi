#!/usr/bin/python3 -IB
# SPDX-License-Identifier: MIT
"""Offline, explicit reset of a removed package station. Never a maintainer script."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import stat
import sqlite3
import shutil
import tempfile
import subprocess
import sys
import tarfile

HOME = Path(pwd.getpwuid(os.geteuid()).pw_dir)
APT = Path('/var/lib/wsprrypi-apt')
STATION = Path('/var/lib/wsprrypi')
HISTORY = Path('/var/lib/wsprrypi-history')
STATE = STATION/'application-state'
AUTHORITY = STATE/'authority.json'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def directory(path):
    for parent in (*reversed(path.parents), path):
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and not info.st_uid and not info.st_mode & 0o022,
                f'unsafe directory {parent}')


def digest(path):
    directory(path.parent)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not info.st_uid and info.st_nlink == 1
            and not info.st_mode & 0o022, f'untrusted file {path}')
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def offline():
    for path in (APT/'transaction.json', APT/'handback', APT/'finished-handback',
                 APT/'driver-preparation.json', APT/'developer-holds.json', APT/'enrollment.json',
                 Path('/var/lib/wsprrypi-apt-status/reboot'), STATION/'rp1-apt-takeover.json',
                 Path('/usr/bin/wsprrypi'), Path('/usr/local/bin/wsprrypi'),
                 Path('/usr/local/bin/wsprrypi_debug')):
        require(not os.path.lexists(path), f'review installation or recovery at {path}')
    maintenance = Path('/var/lib/wsprrypi-maintenance')
    registry = maintenance/'jobs.json'
    if os.path.lexists(maintenance):
        directory(maintenance)
        require(not os.path.lexists(maintenance/'pruning.json'), 'maintenance cleanup pending')
        jobs = maintenance/'jobs'
        if os.path.lexists(jobs):
            directory(jobs)
        if os.path.lexists(registry):
            digest(registry)
            data = json.loads(registry.read_bytes())
            require(data['schema'] == 'recovery-jobs/1' and data['role'] == 'pi'
                    and data['active'] is None and set(data['jobs']) == {j.name for j in jobs.iterdir()},
                    'unfinished maintenance')
            for job in data['jobs']:
                require(re.fullmatch('[0-9a-f]{32}', job), 'invalid job')
                record = jobs/job/'job.json'
                digest(record)
                state = json.loads(record.read_bytes())
                require(state['state'] in ('ready','completed','failed') and
                        not (state['state']=='failed' and state.get('confirmation_sha256')),
                        'unfinished recovery')
        else:
            require(not jobs.exists() or not any(jobs.iterdir()), 'unattributed jobs')
    inventory = subprocess.check_output(['dpkg-query','-W','-f=${Package} ${db:Status-Status}\\n'], text=True)
    for row in inventory.splitlines():
        name, status = row.split()
        if name in ('wsprrypi','wsprrypi-core','wsprrypi-web'):
            require(status in ('config-files','not-installed'), 'remove station packages first')
    for name in ('wsprrypi','wsprrypi-web','wsprrypi-maintenance','wsprrypi-log','wsprrypi-rp1-reconcile'):
        status = subprocess.run(['systemctl','is-active',name+'.service'], capture_output=True, text=True)
        require(status.returncode in (3,4) and status.stdout.strip() in ('inactive','unknown','failed'),
                'cannot prove inactive: '+name)


def private_state(files):
    # Match the Pi storage owners' station and namespace bindings. A directory
    # name alone never authorizes deleting the catalog or any credentials.
    selection = json.loads(AUTHORITY.read_bytes())
    identity = selection['identity']
    require(selection['schema'] == 'application-state/1' and selection['role'] == 'pi'
            and selection['state'] == 'ready' and re.fullmatch('[0-9a-f]{32}', identity),
            'unverified station identity')
    directory(HOME)

    def owned(path, expected):
        directory(path)
        require(stat.S_IMODE(path.lstat().st_mode) == 0o700 and
                {p.name for p in path.iterdir()} == set(expected), f'review private directory {path}')
        files[path] = None

    def document(path):
        files[path] = digest(path)
        data = json.loads(path.read_bytes())
        require(isinstance(data, dict), f'invalid record {path}')
        return data

    listener = document(STATION/'listeners.json')
    require(listener['schema'] == 'listener-bootstrap/1' and listener['role'] == 'pi'
            and listener['device_id'] == identity, 'different station authority')
    pairing = HOME/('.wsprrypi-pairing-'+identity)
    peers = list(HOME.glob(pairing.name+'.ns-*'))
    if os.path.lexists(pairing) or peers:
        owned(pairing, ['authority.json'])
        selector = document(pairing/'authority.json')
        namespace = selector['namespace_id']
        require(selector['schema'] == 'pi-management-pair-history/1' and selector['self_id'] == identity
                and re.fullmatch('[0-9a-f]{32}', namespace)
                and peers == [HOME/(pairing.name+'.ns-'+namespace)], 'review pairing ownership')
        catalog, = peers
        # Initial pairing state can precede creation of the journal directory.
        journal = catalog/'transactions'
        expected = ['authority.json', 'operations.json', 'peers.json']
        if os.path.lexists(journal):
            expected.append('transactions')
            owned(journal, [])
        owned(catalog, expected)
        for key, name in [('catalog','authority'),('operations','operations'),('peers','peers')]:
            path = catalog/(name+'.json')
            files[path] = digest(path)
            require(selector[key+'_digest'] == files[path], 'pairing data changed')

    retirement = HOME/('.wsprrypi-controller-retirements-'+identity)
    anchor = retirement.with_name(retirement.name+'.established')
    if os.path.lexists(retirement) or os.path.lexists(anchor):
        owned(retirement, ['authority.json','transactions'])
        owned(retirement/'transactions', [])
        book = document(retirement/'authority.json')
        seal = document(anchor)
        require(book['schema'] == 'controller-retirement-book/1' and
                seal['schema'] == 'controller-retirement-anchor/1' and
                book['controller_id'] == seal['controller_id'] == identity and
                seal['authority_digest'] == files[retirement/'authority.json'], 'review retirement history')

    require(not os.path.lexists(HOME/('.wsprrypi-recurrence-'+identity)), 'review prior recurrence state')
    output = HOME/'.wsprrypi-output'
    if os.path.lexists(output):
        directory(output)
        record = output/'revocation-v1'
        owned(output, ['revocation-v1'] if os.path.lexists(record) else [])
        if os.path.lexists(record):
            files[record] = digest(record)
            require(re.fullmatch('local-output-revocation-v1 '+identity+' [0-9]+\\n', record.read_text()),
                    'review output ownership')


def inventory():
    if not os.path.lexists(STATE):
        return {}
    files = {AUTHORITY: digest(AUTHORITY)}
    private_state(files)
    generation = re.compile(r'generation-[1-9][0-9]*')
    sources = {'source-'+name for name in ('configuration','operations','catalog','managed-settings',
                                           'recurrence-authority')}
    for path in STATE.iterdir():
        if generation.fullmatch(path.name):
            directory(path)
            for entry in path.iterdir():
                if entry.name == 'confirmed-pi-serial':
                    files[entry] = digest(entry)
                    serial = entry.read_bytes()
                    require(not entry.lstat().st_mode & 0o077 and re.fullmatch(b'[0-9a-f]{16}', serial)
                            and serial not in (b'0'*16, b'f'*16), 'review board identity')
                    continue
                if entry.name == 'configuration.pi-recurrence-progress':
                    directory(entry)
                    require(not any(entry.iterdir()), 'review recurrence evidence')
                    continue
                require(entry.name in ('state.sqlite3','state.sqlite3-wal','state.sqlite3-shm',
                                       'configuration.recurrence-progress.json'), f'review {entry}')
                files[entry] = digest(entry)
        else:
            require(path == AUTHORITY or path.name in sources, f'review {path}')
            files[path] = digest(path)
    hardware = STATION/'hardware-setup.json'
    if os.path.lexists(hardware):
        files[hardware] = digest(hardware)
    if os.path.lexists(HISTORY):
        directory(HISTORY)
        names = {entry.name for entry in HISTORY.iterdir()}
        database = 'history-receipts.sqlite3'
        require({'incarnation', database} <= names <= {'incarnation', database, database+'-wal', database+'-shm'},
                'review history store or pending retirement')
        files[HISTORY] = None
        # Open a private copy so preview cannot checkpoint or rewrite shared memory.
        with tempfile.TemporaryDirectory() as tmp:
            for name in names:
                files[HISTORY/name] = digest(HISTORY/name)
                if not name.endswith('-shm'):
                    shutil.copyfile(HISTORY/name, Path(tmp)/name)
            incarnation = (HISTORY/'incarnation').read_text()
            identity = json.loads(AUTHORITY.read_bytes())['identity']
            db = sqlite3.connect(Path(tmp)/database)
            try:
                db.execute('PRAGMA trusted_schema=OFF')
                require(re.fullmatch('[a-f0-9]{32}', incarnation)
                        and db.execute('PRAGMA application_id').fetchone() == (1464354896,)
                        and db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
                        and db.execute('SELECT pi,incarnation FROM meta').fetchall() == [(identity, incarnation)],
                        'history station mismatch')
            finally:
                db.close()
    bundles = STATION/'support-bundles'
    if os.path.lexists(bundles):
        directory(bundles)
        for job in bundles.iterdir():
            if not re.fullmatch('[a-zA-Z0-9]{32}', job.name):
                continue
            directory(job)
            records = list(job.glob('WsprryPi-support-*.tar.gz.result.json'))
            require(len(records) == 1, f'review support job {job}')
            record, = records
            files[record] = digest(record)
            meta = json.loads(record.read_bytes())
            archive = record.with_name(record.name.removesuffix('.result.json'))
            checksum = archive.with_name(archive.name+'.sha256')
            files[archive] = digest(archive)
            files[checksum] = digest(checksum)
            require(meta.get('schema_version') == 1 and meta.get('status') == 'success'
                    and checksum.read_bytes() == (files[archive]+'  '+archive.name+'\n').encode()
                    and meta['archive_filename'] == archive.name and meta['sha256_filename'] == checksum.name
                    and meta['sha256'] == files[archive], f'unverified bundle {record}')
    return files


def reset(backup, apply):
    offline()
    files = inventory()
    if not files:
        print('No removed station to reset.')
        return
    for path in sorted(files):
        print('DELETE', path)
    print('KEEP all other files, including backups, exports, recovery archives and repository enrollment.')
    print('Use --backup /absolute/new.tar to save a private copy before deletion.')
    if not apply:
        return
    if input('Type RESET WsprryPi to delete the listed data: ') != 'RESET WsprryPi':
        print('Cancelled.')
        return
    if backup:
        require(backup.is_absolute() and '..' not in backup.parts and
                not any(backup.is_relative_to(p) for p in (STATION, APT, HISTORY)), 'choose an external backup')
        directory(backup.parent)
        with backup.open('xb') as out:
            with tarfile.open(fileobj=out, mode='w') as tar:
                for path in files:
                    tar.add(path, arcname=str(path.relative_to('/')), recursive=False)
            out.flush()
            os.fsync(out.fileno())
        with tarfile.open(backup) as tar:
            for path, expected in files.items():
                if expected is None:
                    require(tar.getmember(str(path.relative_to('/'))).isdir(), 'backup directory missing')
                    continue
                stream = tar.extractfile(str(path.relative_to('/')))
                h = hashlib.sha256()
                for block in iter(lambda: stream.read(1024*1024), b''):
                    h.update(block)
                require(h.hexdigest() == expected, 'backup verification failed')
    offline()
    require(inventory() == files, 'station changed during review')
    for path in files:
        if files[path] is not None and path != AUTHORITY:
            path.unlink()
    for folder in sorted((p for p in files if files[p] is None), key=lambda p: -len(p.parts)):
        folder.rmdir()
    for job in {p.parent for p in files if p.parent.parent == STATION/'support-bundles'}:
        if not any(job.iterdir()):
            job.rmdir()
    for path in STATE.glob('generation-*'):
        progress = path/'configuration.pi-recurrence-progress'
        if progress.exists():
            progress.rmdir()
        path.rmdir()
    AUTHORITY.unlink()
    STATE.rmdir()
    require(not any(os.path.lexists(p) for p in files), 'incomplete reset')
    print('Reset verified.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    require(os.geteuid() == 0, 'root required')
    os.umask(0o077)
    os.environ['PATH'] = '/usr/sbin:/usr/bin:/sbin:/bin'
    directory(STATION)
    lock = os.open(STATION, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        reset(args.backup, args.apply)
    finally:
        os.close(lock)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, EOFError, sqlite3.Error, subprocess.SubprocessError, tarfile.TarError) as error:
        sys.exit('Reset refused: '+str(error))
