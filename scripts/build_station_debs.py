#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the current working tree as a local station package set, without root."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def read(*cmd, cwd=ROOT):
    return subprocess.check_output(cmd, cwd=cwd, text=True).strip()


def allocate(root, base, suite, sequence_number=None):
    # Lock the directory so replacing the counter cannot split the lock.
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        sequence = root/'.sequence'
        last = 0
        if os.path.lexists(sequence):
            info = sequence.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid():
                raise ValueError('unsafe version counter')
            value = sequence.read_text()
            if not value.isascii() or not value.isdecimal():
                raise ValueError('invalid version counter')
            last = int(value)
        number = max(time.time_ns(), last+1) if sequence_number is None else sequence_number
        if number <= last:
            raise ValueError('candidate sequence must advance')
        version = f'{base}+{suite}.local{number}'
        if os.path.lexists(root/version):
            raise ValueError('local version already exists')
        with tempfile.TemporaryDirectory(dir=root) as work:
            temp = Path(work)/'number'
            with temp.open('w') as stream:
                stream.write(str(number))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, sequence)
            os.fsync(fd)
        return version
    finally:
        os.close(fd)


def snapshot(target):
    commit = read('git','rev-parse','HEAD')
    branch = read('git','branch','--show-current')
    subprocess.run(['git','clone','--no-local','--no-checkout','--quiet',str(ROOT),str(target)], check=True)
    if read('git','rev-parse','HEAD',cwd=target) != commit:
        raise ValueError('source revision changed')
    # Populate the disposable index without checking out or replacing files.
    # Otherwise status reports every tracked source as deleted.
    read('git','read-tree','HEAD',cwd=target)
    dirty = bool(read('git','status','--porcelain','--untracked-files=all'))
    digest = hashlib.sha256()
    names = subprocess.check_output(['git','ls-files','-z','--cached','--others','--exclude-standard'],cwd=ROOT)
    for name in sorted(set(names.rstrip(b'\0').split(b'\0'))):
        path = Path(os.fsdecode(name))
        src, dest = ROOT/path, target/path
        if src.is_symlink() or not src.resolve().is_relative_to(ROOT):
            raise ValueError(f'unreviewed link: {path}')
        if not src.exists():
            continue
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(src,dest)
        digest.update(name+b'\0'+str(dest.stat().st_mode).encode()+b'\0'+hashlib.sha256(dest.read_bytes()).digest())
    if commit != read('git','rev-parse','HEAD') or branch != read('git','branch','--show-current'):
        raise ValueError('source revision changed while copying')
    return dict(commit=commit, branch=branch, dirty=dirty or bool(read('git','status','--porcelain','--untracked-files=all')), source=digest.hexdigest())


def inspect_set(directory, version, arch):
    artifacts = {}
    for deb in directory.glob('*.deb'):
        def field(key):
            return read('dpkg-deb','-f',deb,key)
        name = field('Package')
        if name in artifacts or field('Version') != version or field('Architecture') != (arch if name == 'wsprrypi-core' else 'all'):
            raise ValueError(f'inconsistent package: {deb}')
        deps = field('Depends').split(', ')
        required = {'wsprrypi': ('wsprrypi-core','wsprrypi-web'), 'wsprrypi-web': ('wsprrypi-core',), 'wsprrypi-core': ()}[name]
        if any(f'{item} (= {version})' not in deps for item in required):
            raise ValueError(f'inconsistent dependency: {name}')
        if name == 'wsprrypi-core' and ('rp1-gpclk-dkms (>= 2.0.1-1)' not in deps or 'rp1-gpclk-dkms (<< 3~)' not in deps):
            raise ValueError('unverified provider bound')
        artifacts[name] = dict(filename=deb.name, architecture=field('Architecture'),
                               sha256=hashlib.sha256(deb.read_bytes()).hexdigest())
    if set(artifacts) != {'wsprrypi-core','wsprrypi-web','wsprrypi'}:
        raise ValueError('incomplete package set')
    return artifacts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--debug', action='store_true')
    parser.add_argument('--ci-sequence', type=int, help='Shared timestamp for clean CI matrix builds')
    parser.add_argument('--jobs', choices=(1, 2, 3, 4), type=int, default=1)
    args = parser.parse_args()
    if not os.getuid():
        parser.error('build as an unprivileged user')
    suite = platform.freedesktop_os_release()['VERSION_CODENAME']
    arch = read('dpkg','--print-architecture')
    if suite not in ('bookworm','trixie') or arch not in ('arm64','armhf'):
        parser.error('use a matching ARM builder')
    root = args.output.resolve()
    if root.is_relative_to(ROOT):
        parser.error('choose an output directory outside the source tree')
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o022:
        parser.error('use a private build directory')
    with tempfile.TemporaryDirectory(prefix="wsprrypi-build-") as work:
        repo = Path(work)/'source'
        record = snapshot(repo)
        base = read('dpkg-parsechangelog','-SVersion',cwd=repo)
        if args.ci_sequence is not None and (record['dirty'] or args.debug):
            parser.error('CI requires a clean release build')
        version = allocate(root,base,suite,args.ci_sequence)
        log = repo/'debian/changelog'
        log.write_text(log.read_text().replace('('+base+')', '('+version+')', 1))
        if not record['dirty']:
            # Only the generated revision differs from a clean source. Keep
            # real changelog edits visible and never alter the caller's index.
            read('git','update-index','--assume-unchanged','debian/changelog',cwd=repo)
        options = f'parallel={args.jobs}' + (' debug nostrip' if args.debug else '')
        subprocess.run(['dpkg-buildpackage','-us','-uc','-b'],cwd=repo,check=True,
                       env={**os.environ,'DEB_BUILD_OPTIONS':options})
        metadata = (repo/'src/build/generated/build_metadata.hpp').read_text().splitlines()
        for field, value in [('MAKE_COMMIT', record['commit']), ('MAKE_DIRTY', str(record['dirty']).lower())]:
            if f'#define {field} "{value}"' not in metadata:
                raise ValueError('packaged source identity differs from the checkout')
        record.update(version=version,suite=suite,debug=args.debug,artifacts=inspect_set(Path(work),version,arch))
        output = root/version
        with tempfile.TemporaryDirectory(dir=root) as staging:
            publish = Path(staging)/version
            publish.mkdir()
            for artifact in record['artifacts'].values():
                shutil.copyfile(Path(work)/artifact['filename'], publish/artifact['filename'])
            (publish/'manifest.json').write_text(json.dumps(record,sort_keys=True,indent=2)+'\n')
            publish.rename(output)
        print(output)


if __name__ == '__main__':
    main()
