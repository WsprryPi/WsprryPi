#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline WsprryPi archive preparation. No signing or network operations."""
import argparse
import datetime as dt
import email.utils
import gzip
import json
from pathlib import Path
import re
import subprocess
import tempfile

from candidate import (COMPONENTS, LEGACY_COMPONENTS, VALIDITY_DAYS, approved_packages, bind_packages, component, package, package_fields,
                       release_tag, require, selected, sha, unique_fields, validate)
from check_expiry import KEYRING, ROLES, assess, inspect_export
from station_bootstrap import BOOTSTRAP_SHA256, PRODUCTION_PRIMARY

# Historical metadata refreshes must retain the original immutable pool.
HISTORY = {
    'apt-20261222.1': ('rc27-r3.sha256', '3b75fe13c057906248e3f91e1c12764d0e88873e',
                      '94605d4224bc4de30081d76fdc3b33d9920883262499766f4b5856bcba1c2e93'),
    'apt-20261224.1': ('rc27-r7.sha256', 'b81628d891708693c45840319c8995cccbd53ac4',
                      '3c67d6a855611f4df72da34e7dc60560c9110f074e224ce92d7c7ad0e15eec0a'),
}
BOOT = 'wsprrypi-archive-keyring_1_all.deb'
SUITES = ('bookworm', 'trixie')
CPUS = ('arm64', 'armhf')
LIFETIME = VALIDITY_DAYS * 86400


def pins(tag):
    filename, _, digest = HISTORY[tag]
    data = Path(__file__).with_name(filename).read_bytes()
    require(sha(data) == digest, 'unexpected Phase 5 manifest')
    result = {Path(name).name: digest for digest, name in
              (line.split() for line in data.decode().splitlines())}
    return {**result, BOOT: BOOTSTRAP_SHA256}


def files(root):
    require(root.is_dir() and not root.is_symlink(), f'expected directory {root}')
    result = {}
    for path in root.rglob('*'):
        require(not path.is_symlink(), f'link in {root}')
        if not path.is_dir():
            require(path.is_file(), f'unexpected object {path}')
            result[path.relative_to(root).as_posix()] = path
    return result


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(data)


def github_names(packages):
    """Map reviewed Debian names to the flat asset namespace of one release."""
    names = {}
    for name in packages:
        asset = name.replace('~rc.', '.rc.', 1)
        require('~' not in asset, 'unsupported release filename ' + name)
        require(asset not in names, 'GitHub asset collision ' + asset)
        names[asset] = name
    return names


def check_assets(directory, expected, *, github=False):
    require(all(Path(name).name == name and name.endswith('.deb') for name in expected),
            'unsafe asset name')
    objects = files(directory)
    # Staging and signed indexes always retain the original Debian names.
    mapping = github_names(expected)
    if github:
        expected = {asset: expected[name] for asset, name in mapping.items()}
    require(objects.keys() == expected.keys(), 'incomplete or extra assets')
    for name, path in objects.items():
        require(sha(path.read_bytes()) == expected[name], 'wrong asset ' + name)


def indexes(assets, tag, stamp, inventory, *, lifetime=LIFETIME):
    cells = {(s, a): [] for s in SUITES for a in CPUS}
    for name, digest in sorted(inventory.items()):
        path = assets/name
        require(sha(path.read_bytes()) == digest, 'wrong asset ' + name)
        if tag in HISTORY or name == BOOT:
            pkg, version, arch, raw, fields = package_fields(path)
            deps = fields.get('Depends', '')
        else:
            pkg, version, arch, raw, deps = package(path, production=True)
        used = False
        stanza = (f'{raw}\nFilename: pool/{tag}/{name}\nSize: {path.stat().st_size}\n'
                  f'SHA256: {digest}\n\n')
        for (suite, cpu), cell in cells.items():
            if arch in ('all', cpu) and selected(pkg, version, suite):
                used = True
                cell.append((pkg, version, deps, stanza))
        require(used, 'package not indexed')
    objects = {}
    components = LEGACY_COMPONENTS if tag in HISTORY else COMPONENTS
    for suite in SUITES:
        prefix = f'dists/{suite}/'
        release = (f'Origin: WsprryPi\nLabel: WsprryPi\nSuite: {suite}\nCodename: {suite}\n'
                   f'Date: {email.utils.formatdate(stamp, usegmt=True)}\n'
                   f'Valid-Until: {email.utils.formatdate(stamp + lifetime, usegmt=True)}\n'
                   f'Architectures: {" ".join(CPUS)}\nComponents: {" ".join(components)}\n'
                   'Acquire-By-Hash: yes\nSHA256:\n')
        for cpu in CPUS:
            cell = cells[suite, cpu]
            validate(cell)
            for channel in components:
                plain = ''.join(row for pkg, v, _, row in cell
                                if component(pkg, v, historical=tag in HISTORY) == channel).encode()
                base = f'{channel}/binary-{cpu}/'
                for leaf, data in [('Packages', plain), ('Packages.gz', gzip.compress(plain, mtime=0))]:
                    objects[prefix+base+leaf] = data
                    objects[prefix+base+'by-hash/SHA256/'+sha(data)] = data
                    release += f' {sha(data)} {len(data)} {base}{leaf}\n'
        objects[prefix+'Release'] = release.encode()
    return objects


def review(tag, stamp, metadata, inventory, signer):
    identity = (dict(source=HISTORY[tag][1], channel='testing') if tag in HISTORY
                else dict(signer=signer))
    return json.dumps(dict(**identity, release_tag=tag, created=stamp,
                           primary=PRODUCTION_PRIMARY, assets=inventory,
                           metadata={k: sha(v) for k, v in metadata.items()}),
                      sort_keys=True, indent=2).encode() + b'\n'


def prepare(inputs, tag, stage, stamp, approval=None):
    release_tag({'release_tag': tag})
    signer = None
    if tag in HISTORY:
        require(approval is None, 'immutable historical tag')
        inventory = pins(tag)
    else:
        require(approval, 'independent approval required')
        path, digest = approval
        data = Path(path).read_bytes()
        require(sha(data) == digest, 'unreviewed approval')
        approved_tag, signer, inventory = approved_packages(data, PRODUCTION_PRIMARY)
        require(tag == approved_tag and ROLES.get(signer) in ('routine', 'emergency'), 'invalid approval')
        require(inventory.get(BOOT) == BOOTSTRAP_SHA256, 'wrong bootstrap')
        # These releases predate the staging root's immutable filename records.
        for prior in HISTORY:
            for name, digest in pins(prior).items():
                require(inventory.get(name, digest) == digest, 'changed published asset ' + name)
    check_assets(inputs, inventory)
    if stage.exists():
        raise FileExistsError(stage)
    with tempfile.TemporaryDirectory(dir=stage.parent) as tmp:
        work = Path(tmp)
        for name in inventory:
            write(work/'assets'/name, (inputs/name).read_bytes())
        metadata = indexes(work/'assets', tag, stamp, inventory)
        if tag not in HISTORY:
            bind_packages(stage.parent, tag, inventory)
        for name, data in metadata.items():
            write(work/'unsigned'/name, data)
        manifest = review(tag, stamp, metadata, inventory, signer)
        write(work/'review.json', manifest)
        work.rename(stage)
    return sha(manifest)


def verify(stage, digest, now, *, downloads=None, role=None):
    data = (stage/'review.json').read_bytes()
    require(sha(data) == digest, 'unreviewed manifest')
    record = json.loads(data, object_pairs_hook=unique_fields)
    stamp = record['created']
    tag = release_tag(record)
    require(type(stamp) is int and stamp <= now < stamp + LIFETIME, 'future or expired snapshot')
    inventory = pins(tag) if tag in HISTORY else record['assets']
    signer = record.get('signer')
    if tag not in HISTORY:
        require(inventory.get(BOOT) == BOOTSTRAP_SHA256 and ROLES.get(signer) in ('routine', 'emergency')
                and (role is None or ROLES[signer] == role), 'invalid bootstrap or signer')
    check_assets(stage/'assets', inventory)
    expected = indexes(stage/'assets', tag, stamp, inventory)
    if review(tag, stamp, expected, inventory, signer) != data:
        # Preserve rollback to a reviewed pre-transition snapshot only until its original deadline.
        require(tag in HISTORY, 'manifest mismatch')
        previous_lifetime = 7 * 86400
        expected = indexes(stage/'assets', tag, stamp, inventory, lifetime=previous_lifetime)
        require(review(tag, stamp, expected, inventory, signer) == data, 'manifest mismatch')
        require(now < stamp + previous_lifetime, 'expired snapshot')
    unsigned = files(stage/'unsigned')
    require(unsigned.keys() == expected.keys(), 'unexpected metadata set')
    for key, content in expected.items():
        require(unsigned[key].read_bytes() == content, 'changed metadata ' + key)
    if downloads is not None:
        require(not downloads.samefile(stage/'assets'), 'need separate downloads')
        check_assets(downloads, inventory, github=True)
    return expected


def verify_signature(data, release, keyring, primary, signer):
    require(verified_signer(data, release, keyring, primary) == signer, 'wrong signer')


def verified_signer(data, release, keyring, primary):
    require(data.startswith(b'-----BEGIN PGP SIGNED MESSAGE-----\nHash: SHA256\n\n' + release
                            + b'-----BEGIN PGP SIGNATURE-----\n')
            and data.endswith(b'-----END PGP SIGNATURE-----\n')
            and data.count(b'-----BEGIN PGP SIGNATURE-----') == 1
            and data.count(b'-----END PGP SIGNATURE-----') == 1, 'invalid signature envelope')
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        write(home/'public.gpg', keyring)
        proc = subprocess.run(['gpg', '--no-options', '--homedir', tmp, '--batch', '--no-autostart',
                               '--no-default-keyring', '--keyring', str(home/'public.gpg'),
                               '--status-fd', '1', '--output', str(home/'message'), '--decrypt'],
                              input=data, stdout=subprocess.PIPE, check=True)
        rows = proc.stdout.decode().splitlines()
        require(not any(row.startswith(('[GNUPG:] EXPKEYSIG ', '[GNUPG:] EXPSIG ', '[GNUPG:] REVKEYSIG '))
                        for row in rows), 'expired or revoked signature')
        valid = [r.split() for r in rows if r.startswith('[GNUPG:] VALIDSIG ')]
        require(len(valid) == 1 and valid[0][-1] == primary
                and valid[0][9] == '8' and (home/'message').read_bytes() == release,
                'wrong signer, digest or signed content')
        return valid[0][2]


def tree_digest(objects):
    return sha(json.dumps({k: sha(v) for k, v in objects.items()}, sort_keys=True).encode())


def assemble(metadata, signatures, output, previous, keyring, primary, signer):
    pages = {k: v for k, v in metadata.items() if not k.endswith('/Release')}
    pages['.nojekyll'] = b''
    for suite in SUITES:
        base = f'dists/{suite}/'
        signed = signatures[base+'InRelease'].read_bytes()
        verify_signature(signed, metadata[base+'Release'], keyring, primary, signer)
        pages[base+'InRelease'] = signed
    if previous:
        source, digest = previous
        old = {name: path.read_bytes() for name, path in files(source).items()}
        require(tree_digest(old) == digest, 'unreviewed previous Pages tree')
        for name, data in old.items():
            if '/by-hash/' in name:
                require(re.fullmatch(r'dists/(bookworm|trixie)/(main|testing|development|node|node-testing|node-development)/binary-'
                                     r'(arm64|armhf)/by-hash/SHA256/[0-9a-f]{64}', name),
                        'unexpected historical path')
                require(sha(data) == Path(name).name, 'damaged historical index')
                pages[name] = data
    output.mkdir()
    for name, data in pages.items():
        write(output/name, data)
    return tree_digest(pages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    build = modes.add_parser('prepare')
    build.add_argument('inputs', type=Path)
    build.add_argument('tag')
    build.add_argument('stage', type=Path)
    build.add_argument('--approval', nargs=2, metavar=('FILE', 'SHA256'))
    action = modes.add_parser('assemble')
    for command in (modes.add_parser('verify'), action):
        command.add_argument('stage', type=Path)
        command.add_argument('digest')
    action.add_argument('downloads', type=Path)
    action.add_argument('output', type=Path)
    history = action.add_mutually_exclusive_group(required=True)
    history.add_argument('--first', action='store_true')
    history.add_argument('--previous', type=Path)
    action.add_argument('--previous-digest')
    action.add_argument('--role', choices=('routine', 'emergency'), default='routine')
    args = parser.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    keyring = KEYRING.read_bytes()
    require(assess(inspect_export(keyring), now) == 0, 'archive key attention required')
    if args.mode == 'prepare':
        print('Unsigned review SHA256', prepare(args.inputs, args.tag, args.stage, int(now.timestamp()), args.approval))
        return
    metadata = verify(args.stage, args.digest, now.timestamp(), downloads=getattr(args, 'downloads', None),
                      role=getattr(args, 'role', None))
    if args.mode == 'assemble':
        require(bool(args.previous) == bool(args.previous_digest), 'previous tree and digest must match')
        previous = (args.previous, args.previous_digest) if args.previous else None
        signer = next(k for k, role in ROLES.items() if role == args.role)
        signatures = files(args.stage/'signed')
        require(set(signatures) == {f'dists/{suite}/InRelease' for suite in SUITES}, 'signature set')
        digest = assemble(metadata, signatures, args.output, previous, keyring, PRODUCTION_PRIMARY, signer)
        print('Pages tree SHA256', digest)
    print('Local', args.mode, 'passed')


if __name__ == '__main__':
    main()
