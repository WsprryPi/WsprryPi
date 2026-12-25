#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Reproduce offline station inputs in a new directory. Never publish the successor."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import station_inputs as inputs


def successor_source(release, destination):
    # No writes to the reviewed checkout. Create a deterministic, disposable
    # Git object for the version header consumed by the source verifier.
    subprocess.run(['git', 'clone', '--no-local', '--quiet', str(release), str(destination)], check=True)

    def git(*args, **kwargs):
        return subprocess.check_output(['git', '-C', str(destination), *args], **kwargs).decode().strip()

    git('remote', 'set-url', 'origin', 'https://github.com/WsprryPi/RP1-GPCLK-DKMS.git')
    header = 'include/rp1_gpclk/version.h'
    data = (destination / header).read_bytes().replace(b'"2.0.0"', b'"2.0.1"')
    blob = git('hash-object', '-w', '--stdin', input=data)
    stream = ('commit refs/heads/test-only\ncommitter Fixture <test@example.invalid> 1797199457 +0000\n'
              f'data 7\nFixture\nfrom {inputs.BASE}\nM 100644 {blob} {header}\n\ndone\n')
    git('fast-import', '--quiet', input=stream.encode())
    git('switch', '--detach', 'test-only')
    inputs.source(destination, inputs.NEXT)


def prepare(release, assets, predecessor, candidate, output):
    inputs.source(release, inputs.BASE)
    sys.path.insert(0, str(release / 'scripts'))
    import provider_lifecycle as owner
    import version_identity

    output.mkdir()
    previous = output / 'previous'
    successor = output / 'successor'
    previous.mkdir()
    successor.mkdir()
    manifest = inputs.MANIFEST
    base = json.loads((assets / manifest).read_bytes())
    fixture = json.loads((predecessor / 'predecessor.json').read_bytes())
    policy = json.loads((release / 'release/lifecycle-version-fixture-v1.json').read_bytes())
    inputs.check(all(fixture[key] == value for key, value in policy.items())
                 and fixture['reproducible'] is True and fixture['sourceCommit'] == inputs.BASE,
                 'unexpected predecessor')
    successor_source(release, successor / 'source')

    def write(directory, version, native, commit, inventory, digest):
        uapi = dict(base['uapi'], path=f'usr/src/{owner.PACKAGE_NAME}-{version}/include/uapi/linux/rp1_gpclk.h')
        record = dict(base, productVersion=version, debianVersion=native, sourceCommit=commit,
                      releaseTag='v'+version, uapi=uapi, packageInventory=inventory,
                      packageInventorySha256=owner.sha256_bytes(owner.canonical(inventory)),
                      package=dict(name=owner.PACKAGE_NAME, filename=version_identity.package_filename(native),
                                   sha256=digest))
        valid = owner.validate_manifest(record, tag='v'+version, tag_commit=commit)
        (directory / manifest).write_bytes(owner.canonical(valid) + b'\n')

    write(previous, fixture['version'], fixture['debianVersion'], inputs.BASE,
          fixture['packageInventory'], fixture['packageSha256'])
    package = 'rp1-gpclk-dkms_2.0.1-1_all.deb'
    shutil.copyfile(candidate / package, successor / package)
    write(successor, '2.0.1', '2.0.1-1', inputs.NEXT, json.loads((candidate / manifest).read_bytes())['packageInventory'],
          owner.sha256_file(successor / package))
    names = [package, manifest]
    (successor / 'SHA256SUMS').write_text(''.join(f'{owner.sha256_file(successor / n)}  {n}\n' for n in names))
    prefix = 'https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/download/v2.0.1/'
    files = [dict(name=n, browser_download_url=prefix+n, digest='sha256:'+owner.sha256_file(successor / n),
                  state='uploaded') for n in names + ['SHA256SUMS']]
    metadata = dict(tag_name='v2.0.1', draft=False, prerelease=False, assets=files,
                    published_at='2026-12-13T00:00:00Z', name='TEST ONLY')
    (successor / 'fixture.json').write_text(json.dumps(metadata))
    (successor / 'refs.txt').write_text(f'{inputs.NEXT} refs/tags/v2.0.1^{{}}\n')
    (output / 'baseline').symlink_to(predecessor)
    (output / 'candidate').symlink_to(assets)
    inputs.verify(output, True)


if __name__ == '__main__':
    if len(sys.argv) != 6:
        sys.exit('usage: prepare_station_inputs.py RELEASE_CHECKOUT ASSETS PREDECESSOR STEP1_CANDIDATE NEW_DIRECTORY')
    prepare(*(Path(arg).resolve() for arg in sys.argv[1:]))
