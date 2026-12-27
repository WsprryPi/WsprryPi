#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Package a reviewed USB tool offline in a matching Raspberry Pi OS guest."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import picotool_install as tool
from precompiled_binary import host_target

ROOT = Path(__file__).resolve().parents[1]


def build(archives, output, inputs=tool.DEFAULT_INPUTS, revision=1):
    cpu, suite = host_target()
    target = f'{cpu}-{suite}'
    arch = {'armv6': 'armhf', 'aarch64': 'arm64'}[cpu]
    release = {'bookworm': 12, 'trixie': 13}[suite]
    policy = tool.build_inputs(inputs)
    record = tool.policy_record(policy, target)
    tool.require(revision > 0, 'Expected a positive package revision')
    receipt = archives / 'build.json'
    if inputs != tool.DEFAULT_INPUTS or receipt.exists():
        export = json.loads(receipt.read_text())
        tool.require(export['target'] == target and all(export[k] == policy[k] for k in
                     ('picotool_revision', 'sdk_revision')), 'Unexpected picotool build identity')
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        source = work / 'verified'
        with (archives / record['asset']).open('rb') as stream:
            tool.unpack(stream.read(record['bytes'] + 1), record, source)
        binary = source / 'picotool'
        tool.validate_elf(binary, target)
        upstream = tool.validate(binary)
        tool.require(upstream == policy['version'], 'Unexpected picotool version')
        version = f'{upstream}-1+wsprrypi{release}u{revision}'
        result = output.resolve() / f'picotool_{version}_{arch}.deb'
        package = work / 'package'
        package.mkdir()
        package.chmod(0o755)
        doc = package / 'usr/share/doc/picotool'
        doc.mkdir(parents=True)
        shutil.copytree(source / 'licenses', doc / 'licenses')
        shutil.copyfile(source / 'licenses/picotool/LICENSE.TXT', doc / 'copyright')
        (doc / 'release.json').write_text(json.dumps(dict(target=target, archive=record,
            revision=policy['picotool_revision'], sdk=policy['sdk_revision']), sort_keys=True) + '\n')
        share = package / 'usr/share/picotool'
        share.mkdir()
        for name in ('enc_bootloader.elf', 'xip_ram_perms.elf', 'rp2350_otp_contents.json'):
            shutil.copyfile(source / name, share / name)
        (package / 'usr/bin').mkdir()
        binary.rename(package / 'usr/bin/picotool')
        # Derive suite-specific ABI dependencies without stripping the tested binary.
        (work / 'debian').mkdir()
        (work / 'debian/control').write_text('Source: picotool\n\nPackage: picotool\nArchitecture: any\n')
        deps = tool.run('dpkg-shlibdeps', '-O', 'package/usr/bin/picotool', cwd=work).splitlines()
        depends, = [line.split('=', 1)[1] for line in deps if line.startswith('shlibs:Depends=')]
        tool.require('libusb-1.0-0' in depends, 'USB dependency missing')
        control = package / 'DEBIAN'
        control.mkdir()
        shutil.copyfile(ROOT / 'scripts/picotool.preinst', control / 'preinst')
        (control / 'control').write_text(f"""Package: picotool
Version: {version}
Architecture: {arch}
Section: utils
Priority: optional
Maintainer: WsprryPi Project <noreply@github.com>
Depends: {depends}
Description: Raspberry Pi Pico USB tool (WsprryPi build for {suite})
 Shared command-line tool for inspecting and programming Pico devices.
""")
        for path in package.rglob('*'):
            path.chmod(0o755 if path.is_dir() or path in (package / 'usr/bin/picotool', control / 'preinst') else 0o644)
        # Publish only a complete artifact. Use stable timestamps for repeat builds.
        with tempfile.TemporaryDirectory(dir=result.parent) as stage:
            candidate = Path(stage) / result.name
            subprocess.run(['dpkg-deb', '--root-owner-group', '-Zxz', '--build', package, candidate],
                           check=True, env=dict(os.environ, SOURCE_DATE_EPOCH='1'))
            if result.exists():
                tool.require(candidate.read_bytes() == result.read_bytes(), 'Changed package under existing version')
            else:
                os.link(candidate, result)
    print(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--revision', type=int, default=1, help='Suite package update number')
    parser.add_argument('--inputs', type=Path, default=tool.DEFAULT_INPUTS,
                        help='Independently reviewed picotool build inputs')
    args = parser.parse_args()
    build(args.archives, args.output, args.inputs, args.revision)
