#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Package the fixed maintenance runtime from the selected verified executable.

The installer stops the independent worker before invoking this helper. No
service, database, application identity, archive, or hardware is operated here.
"""
import argparse
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import tempfile

MODULES = ('__init__.py', 'archive.py', 'durable.py', 'evidence.py', 'jobs.py', 'lifecycle.py', 'publication.py', 'proxy.py', 'private_acl.py', 'state_owner.py', 'state_owner_worker.py', 'worker.py')


def directory(path):
    for current in (*reversed(path.parents), path):
        try:
            info = current.lstat()
        except FileNotFoundError:
            current.mkdir(mode=0o755, exist_ok=True)
            info = current.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, os.geteuid()) or (info.st_mode & 0o022 and not (info.st_uid == 0 and info.st_mode & stat.S_ISVTX)):
            raise ValueError('unsafe runtime parent')


def read_member(path, *, allow_group_write=False):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_mode & (0o002 if allow_group_write else 0o022) or before.st_size > 1024 * 1024:
            raise ValueError('unsafe packaged source')
        with os.fdopen(os.dup(descriptor), 'rb') as stream:
            data = stream.read(1024 * 1024 + 1)
        after = os.fstat(descriptor)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns) or len(data) != before.st_size:
            raise ValueError('packaged source changed')
        return data, before.st_mode
    finally:
        os.close(descriptor)


def source_bytes(path):
    data, _ = read_member(path)
    return data


def install_checkout(binary, checkout, destination):
    # Resolve the fixed module list against one tree, independently of the index
    # and worktree. A group-writable file may supply only those exact Git bytes.
    members = (*MODULES, 'THIRD_PARTY_NOTICES.txt')
    tree = subprocess.check_output(
        ['git', '--no-replace-objects', '-C', checkout, 'ls-tree', '-z',
         'HEAD:src/application_recovery', '--', *members])
    source = checkout / 'src/application_recovery'
    shared_directory = False
    for directory_path in (checkout, source.parent, source):
        mode = directory_path.lstat().st_mode
        if not stat.S_ISDIR(mode) or mode & stat.S_IWOTH:
            raise ValueError('unsafe maintenance source directory')
        shared_directory = shared_directory or bool(mode & stat.S_IWGRP)
    entries = {}
    for record in tree.split(b'\0'):
        if record:
            metadata, name = record.split(b'\t', 1)
            mode, kind, oid = metadata.decode('ascii').split()
            if mode == '100644' and kind == 'blob':
                entries[name.decode('ascii')] = oid

    with tempfile.TemporaryDirectory(prefix='wsprrypi-maintenance-source-') as temporary:
        staged = Path(temporary)
        for name in members:
            data, mode = read_member(source / name, allow_group_write=True)
            if shared_directory or mode & stat.S_IWGRP:
                oid = entries.get(name, '')
                algorithm = {40: 'sha1', 64: 'sha256'}.get(len(oid))
                header = f'blob {len(data)}\0'.encode('ascii')
                if not algorithm or hashlib.new(algorithm, header + data).hexdigest() != oid:
                    raise ValueError(f'shared maintenance source differs from selected commit: {name}')
            target = staged / name
            with target.open('xb') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(data)
        install(binary, staged, destination)


def check_installed_member(path):
    if path.exists() or path.is_symlink():
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1 or info.st_mode & 0o022:
            raise ValueError('unsafe installed runtime member')


def publish(path, data, mode):
    check_installed_member(path)
    if path.exists() and stat.S_IMODE(path.stat().st_mode) == mode and path.read_bytes() == data:
        return
    descriptor, temporary = tempfile.mkstemp(prefix='.maintenance-install-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data);stream.flush();os.fchmod(stream.fileno(), mode);os.fsync(stream.fileno())
        os.replace(temporary, path)
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        Path(temporary).unlink(missing_ok=True)


def install(binary, source, destination):
    binary, source, destination = binary.absolute(), source.absolute(), destination.absolute()
    directory(destination)
    package = destination / 'recovery'
    directory(package)
    # Read all modules before changing installed contents. Existing private
    # recovery jobs live elsewhere and are never traversed by this helper.
    modules = {name: source_bytes(source / name) for name in MODULES}
    notices = source_bytes(source / 'THIRD_PARTY_NOTICES.txt')
    with tempfile.TemporaryFile(dir=destination) as output:
        result = subprocess.run([str(binary), '--export-recovery-age-helper'], stdin=subprocess.DEVNULL,
                                stdout=output, stderr=subprocess.DEVNULL, timeout=30, check=False)
        size = output.tell()
        if result.returncode != 0 or not 0 < size <= 64 * 1024 * 1024:
            raise ValueError('recovery helper export unavailable')
        output.seek(0)
        helper = output.read()
    # Reject an unsafe existing member before replacing any part of the package.
    check_installed_member(destination / 'recovery-age')
    for name in (*modules, 'THIRD_PARTY_NOTICES.txt'):
        check_installed_member(package / name)
    publish(destination / 'recovery-age', helper, 0o755)
    for name, data in modules.items():
        publish(package / name, data, 0o644)
    publish(package / 'THIRD_PARTY_NOTICES.txt', notices, 0o644)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, required=True)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument('--source', type=Path)
    sources.add_argument('--checkout', type=Path)
    parser.add_argument('--destination', type=Path, default=Path('/usr/local/lib/wsprrypi'))
    args = parser.parse_args()
    if args.checkout:
        install_checkout(args.binary, args.checkout, args.destination)
    else:
        install(args.binary, args.source, args.destination)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        raise SystemExit('Maintenance runtime packaging failed; installed state and recovery jobs were retained.')
