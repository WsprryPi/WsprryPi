#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build an isolated APT snapshot from an independently reviewed flat directory."""
import argparse
import datetime as dt
import email.utils
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import warnings


VALIDITY_DAYS = 180
LEGACY_COMPONENTS = ('main', 'testing', 'development')
COMPONENTS = (*LEGACY_COMPONENTS, 'node', 'node-testing', 'node-development')
TEST_COMPONENTS = (*COMPONENTS, 'insights-testing', 'insights-development')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def immutable(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        require(path.read_bytes() == data, f'changed immutable object {path}')
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    tmp = Path(f.name)
    try:
        tmp.chmod(0o644)
        os.link(tmp, path)
    finally:
        tmp.unlink()


def package_fields(path):
    raw = run('dpkg-deb', '-f', path)
    fields = dict(line.split(': ', 1) for line in re.sub(r'\n[ \t]+', ' ', raw).splitlines()
                  if ': ' in line and not line.startswith(' '))
    name, version, arch = (fields[k] for k in ('Package', 'Version', 'Architecture'))
    require(path.name == f'{name}_{version}_{arch}.deb' and
            re.fullmatch(r'[a-z0-9][a-z0-9.+~-]*_[a-zA-Z0-9.+~-]+_(arm64|armhf|all)\.deb', path.name),
            'unexpected package filename')
    require(not {'Filename','Size','SHA256','MD5sum','SHA1'} & fields.keys(), 'reserved fields')
    return name, version, arch, raw, fields


def package(path, *, production=False):
    name, version, arch, raw, fields = package_fields(path)
    if name == 'rp1-gpclk-dkms':
        require(arch == 'all', 'unsupported provider')
    elif name == 'wsprrypi-archive-keyring':
        require(arch == 'all' and not production and '~test' in version, 'test keyring required')
    elif name in ('picotool', 'wsprrypi-core'):
        require(arch != 'all', 'native package required')
    else:
        require(arch == 'all' and (name in ('wsprrypi', 'wsprrypi-web') or
                (not production and name in ('station-demo', 'insights-demo'))),
                'unknown package')
    if name in ('wsprrypi', 'wsprrypi-core', 'wsprrypi-web'):
        for field in ('Depends', 'Pre-Depends', 'Recommends'):
            require(not re.search(r'(?<![\w.+-])rp1-gpclk-dkms(?![\w.+-])', fields.get(field, '')),
                    'station must not require RP1')
    return name, version, arch, raw, fields.get('Depends', '')


def component(name, version, *, historical=False):
    # Revision 7's installed hook stops services before dpkg can refuse unpack.
    node = not historical and name in ('wsprrypi', 'wsprrypi-web', 'wsprrypi-core', 'rp1-gpclk-dkms')
    prefix = 'node-' if node else 'insights-' if name == 'insights-demo' else ''
    if '~dev' in version or '~alpha' in version:
        return prefix + 'development'
    if '~rc' in version or '~beta' in version:
        return prefix + 'testing'
    require(name == 'wsprrypi-archive-keyring' or '~' not in version, 'unknown release class')
    return 'node' if node else 'main'


def selected(name, version, suite):
    if name == 'picotool':
        # The suffix identifies the Debian ABI, independently of tool releases.
        return re.search(r'\+wsprrypi' + {'bookworm':'12', 'trixie':'13'}[suite] + r'u[0-9]+$', version) is not None
    if name in ('wsprrypi', 'wsprrypi-core', 'wsprrypi-web'):
        suites = re.findall(r'\+(bookworm|trixie)\.', version)
        require(len(suites) == 1, 'missing or ambiguous suite')
        return suites[0] == suite
    return True


def validate(cell):
    versions = {}
    for name, v, deps, stanza in cell:
        require(v not in versions.setdefault(name, set()), 'duplicate package')
        versions[name].add(v)
    require({'wsprrypi-core', 'wsprrypi-web', 'wsprrypi', 'wsprrypi-archive-keyring',
             'picotool'} <= versions.keys(), 'missing dependencies')
    core = versions['wsprrypi-core']
    require(core == versions['wsprrypi-web'] == versions['wsprrypi'], 'partial station set')
    for name, v, deps, stanza in cell:
        relations = {x.strip() for x in deps.split(',')}
        for dep in {'wsprrypi': ['wsprrypi-core', 'wsprrypi-web'],
                    'wsprrypi-web': ['wsprrypi-core']}.get(name, []):
            require(f'{dep} (= {v})' in relations, 'unmatched station dependency')
        if name == 'wsprrypi-core':
            # APT selects a version for the enabled channels and installed state.
            tools = [r for r in relations if r.partition(' ')[0] == 'picotool']
            require(tools and all(re.fullmatch(r'picotool(?: \((?:>=|<=|=|<<|>>) [0-9][a-zA-Z0-9.+:~-]*\))?', r)
                                  for r in tools), 'missing or malformed picotool dependency')


def check_authority(rows, primary, signer, now):
    keys = {}
    record = None
    require(sum(row.startswith('pub:') for row in rows) == 1, 'expected one primary key')
    for row in rows:
        fields = row.split(':')
        if fields[0] in ('pub', 'sub'):
            record = fields
        elif fields[0] == 'fpr' and record:
            keys[fields[9]] = record
            record = None
    for identity, kind, usage in ((primary, 'pub', 'c'), (signer, 'sub', 's')):
        key = keys.get(identity)
        require(key and key[0] == kind and usage in key[11] and 'D' not in key[11]
                and key[1] not in ('r', 'd', 'e', 'i') and int(key[5]) <= now,
                'inactive signing authority')
        remaining = int(key[6] or 0) - now
        require(remaining > 0, 'missing expiry or expired signing authority')
        if remaining <= 180 * 86400:
            warnings.warn('Prepare replacement for ' + identity, RuntimeWarning)

    require(sum(k[0] == 'sub' and 's' in k[11] and 'D' not in k[11]
                and k[1] not in ('r', 'd', 'e', 'i') and int(k[5]) <= now < int(k[6] or 0)
                for k in keys.values()) >= 2, 'two certified signing keys required')


def check_bootstrap(archive, primary, signer):
    # Verify the keyring that fresh clients actually receive. A capable
    # signing host does not establish that the packaged export is complete.
    payload = subprocess.check_output(['dpkg-deb', '--fsys-tarfile', archive])
    public = subprocess.check_output(['tar', '-xOf', '-',
        './usr/share/keyrings/wsprrypi-archive-keyring.gpg'], input=payload)
    with tempfile.TemporaryDirectory() as home:
        rows = subprocess.check_output(['gpg', '--homedir', home, '--batch', '--no-options',
            '--with-colons', '--show-keys'], input=public).decode().splitlines()
    check_authority(rows, primary, signer, dt.datetime.now(dt.timezone.utc).timestamp())


def unique_fields(pairs):
    fields = dict(pairs)
    require(len(fields) == len(pairs), 'duplicate approval field')
    return fields


def release_tag(record):
    require(isinstance(record, dict), 'invalid review')
    tag = record.get('release_tag')
    require(isinstance(tag, str) and len(tag) <= 100 and not tag.endswith('.lock') and
            re.fullmatch(r'apt-[0-9]+(?:[.-][a-z0-9]+)*', tag), 'invalid release tag')
    return tag


def bind_packages(root, tag, packages):
    # Bind the reviewed release and each filename before writing pool bytes.
    for filename, digest in packages.items():
        prior = root/'package-digests'/filename
        legacy = root/'pool'/filename
        if legacy.is_file():
            require(sha(legacy.read_bytes()) == digest, 'changed legacy package')
        if prior.exists():
            require(prior.read_bytes() == digest.encode('ascii'), 'changed package identity')
    immutable(root/'release-sets'/(tag+'.json'), json.dumps(packages, sort_keys=True).encode())
    for filename, digest in packages.items():
        immutable(root/'package-digests'/filename, digest.encode('ascii'))


def approved_packages(authorization, fingerprint):
    review = json.loads(authorization, object_pairs_hook=unique_fields)
    tag = release_tag(review)
    require(set(review) == {'release_tag', 'authorized', 'primary', 'signer', 'packages'}
            and isinstance(review['packages'], dict) and review['packages'], 'invalid review')
    require(re.fullmatch('[A-F0-9]{40}', fingerprint), 'invalid primary')
    signer = review['signer']
    require(review['authorized'] is True and isinstance(signer, str) and
            review['primary'] == fingerprint and re.fullmatch('[A-F0-9]{40}', signer),
            'publication not approved')
    return tag, signer, review['packages']


def build(inputs, root, approval, fingerprint, signer):
    # Bind snapshot identity to the exact approval that passed review.
    authorization = approval.read_bytes()
    tag, approved_signer, packages = approved_packages(authorization, fingerprint)
    require(signer == approved_signer, 'publication not approved')
    keys = run('gpg','--with-colons','--list-keys',fingerprint).splitlines()
    check_authority(keys, fingerprint, signer, dt.datetime.now(dt.timezone.utc).timestamp())
    root.mkdir(parents=True, exist_ok=True)
    cells = {(s,a): [] for s in ('bookworm','trixie') for a in ('armhf','arm64')}
    inventory = []
    with tempfile.TemporaryDirectory() as work:
        bootstrap = None
        for filename, digest in sorted(packages.items()):
            require(Path(filename).name == filename and filename.endswith('.deb'), 'bad filename')
            data = (inputs / filename).read_bytes()
            require(sha(data) == digest, 'unapproved bytes ' + filename)
            f = Path(work)/filename
            f.write_bytes(data)
            name, version, arch, raw, deps = package(f)
            if name == 'wsprrypi-archive-keyring' and (bootstrap is None or
                    subprocess.run(['dpkg', '--compare-versions', version, 'gt', bootstrap[0]]).returncode == 0):
                bootstrap = (version, f)
            channel = component(name, version)
            pool = f'pool/{tag}/{filename}'
            stanza = f'{raw}\nFilename: {pool}\nSize: {len(data)}\nSHA256: {digest}\n\n'
            used = False
            for (suite, cpu), cell in cells.items():
                if arch in ('all',cpu) and selected(name, version, suite):
                    used = True
                    cell.append((name,version,deps,stanza))
                    inventory.append(dict(suite=suite, cpu=cpu, component=channel, file=pool,
                                          version=version, arch=arch, sha256=digest, size=len(data)))
            require(used, 'package not indexed')
        if bootstrap is not None:
            check_bootstrap(bootstrap[1], fingerprint, signer)
        for cell in cells.values():
            validate(cell)
        # Keep one immutable package set per tag, even across metadata renewals.
        bind_packages(root, tag, packages)
        for filename in packages:
            immutable(root/'pool'/tag/filename, (Path(work)/filename).read_bytes())
    stamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    date = lambda days: email.utils.format_datetime(stamp + dt.timedelta(days=days), usegmt=True)
    snapshot = sha(authorization + date(0).encode())
    stage = root/'snapshots'/snapshot
    stage.mkdir(parents=True)
    hashes = {}
    for suite in ('bookworm','trixie'):
        dist = stage/'dists'/suite
        release = (f'Origin: WsprryPi-Candidate\nLabel: WsprryPi-Candidate\nSuite: {suite}\nCodename: {suite}\n'
                   f'Date: {date(0)}\nValid-Until: {date(VALIDITY_DAYS)}\nArchitectures: armhf arm64\n'
                   f'Components: {" ".join(TEST_COMPONENTS)}\nAcquire-By-Hash: yes\nSHA256:\n')
        for arch in ('arm64','armhf'):
            for comp in TEST_COMPONENTS:
                plain = ''.join(p for n,v,_,p in cells[suite,arch] if component(n,v)==comp).encode()
                for ext, data in (('',plain),('.gz',gzip.compress(plain,mtime=0))):
                    rel = f'{comp}/binary-{arch}/Packages{ext}'
                    index = dist/rel
                    immutable(index, data)
                    immutable(root/'dists'/suite/Path(rel).parent/'by-hash/SHA256'/sha(data), data)
                    release += f' {sha(data)} {len(data)} {rel}\n'
                    hashes[f'{suite}/{rel}'] = sha(data)
        for row in inventory:
            require(sha((root/row['file']).read_bytes()) == row['sha256'], 'changed pool')
        signed = dist/'InRelease'
        subprocess.run(['gpg','--batch','--local-user',signer+'!','--output',signed,'--clearsign'],
                       input=release.encode(), check=True)
        status = run('gpg','--status-fd=1','--verify',signed)
        require('VALIDSIG '+signer+' ' in status, 'signature failed')
        hashes[suite+'/InRelease'] = sha(signed.read_bytes())
    (stage/'inventory.json').write_text(json.dumps(dict(snapshot=snapshot, release_tag=tag, signer=signer,
        primary=fingerprint, hashes=hashes, packages=inventory),indent=2)+'\n')
    return snapshot


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('inputs','root','approval'):
        parser.add_argument(arg,type=Path)
    parser.add_argument('fingerprint')
    parser.add_argument('signer')
    print(build(**vars(parser.parse_args())))
