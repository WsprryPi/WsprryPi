#!/usr/bin/env python3
"""Check standalone WsprryPi executables against the host OS and ABI."""
import os
from pathlib import Path
import re
import struct
import subprocess

MAX_BINARY = 64 * 1024 * 1024


def output(*args):
    return subprocess.check_output(args, text=True, env={**os.environ, 'LC_ALL': 'C'})


def os_release(path='/etc/os-release'):
    return dict(line.split('=', 1) for line in Path(path).read_text().splitlines()
                if '=' in line and not line.startswith('#'))


def host_target():
    release = os_release().get('VERSION_CODENAME', '').strip('"')
    arch = output('dpkg', '--print-architecture').strip()
    if release not in ('bookworm', 'trixie') or arch not in ('armhf', 'arm64'):
        raise ValueError('ARM builds require Bookworm/Trixie armhf or arm64 userspace')
    return ('armv6' if arch == 'armhf' else 'aarch64'), release


def elf_header(binary, cpu):
    with Path(binary).open('rb') as stream:
        data = stream.read(64)
    bits, expected_machine = {'armv6': (1, 40), 'aarch64': (2, 183), 'amd64': (2, 62)}[cpu]
    if len(data) < 64 or data[:4] != b'\x7fELF' or data[4:6] != bytes([bits, 1]):
        raise ValueError(f'executable is not a little-endian {cpu} ELF file')
    kind, machine = struct.unpack_from('<HH', data, 16)
    if kind not in (2, 3) or machine != expected_machine:
        raise ValueError('executable has the wrong ELF machine or type')
    if bits == 1 and not struct.unpack_from('<I', data, 36)[0] & 0x400:
        raise ValueError('ARM executable does not declare the hard-float ABI')


def inspect(binary, cpu, release):
    elf_header(binary, cpu)
    if cpu == 'armv6':
        attrs = output('readelf', '-A', str(binary))
        for pattern in (r'Tag_CPU_arch: v6$', r'Tag_FP_arch: VFPv2$',
                        r'Tag_ABI_VFP_args: VFP registers$'):
            if not re.search(pattern, attrs, re.M):
                raise ValueError('executable must use ARMv6/VFPv2 hard-float attributes')
    loader = '/lib/ld-linux-armhf.so.3' if cpu == 'armv6' else '/lib/ld-linux-aarch64.so.1'
    if f'Requesting program interpreter: {loader}]' not in output('readelf', '-l', str(binary)):
        raise ValueError('executable has an unexpected dynamic loader')
    dynamic = output('readelf', '-d', str(binary))
    mapping = {'libatomic.so.1': 'libatomic1', 'libstdc++.so.6': 'libstdc++6',
               'libgcc_s.so.1': 'libgcc-s1', 'libc.so.6': 'libc6', 'libm.so.6': 'libc6',
               'libpthread.so.0': 'libc6', 'librt.so.1': 'libc6', 'libdl.so.2': 'libc6',
               'libsystemd.so.0': 'libsystemd0', 'libsqlite3.so.0': 'libsqlite3-0',
               Path(loader).name: 'libc6',
               'libavahi-client.so.3': 'libavahi-client3', 'libavahi-common.so.3': 'libavahi-common3',
               'libssl.so.3': 'libssl3' if release == 'bookworm' else 'libssl3t64',
               'libcrypto.so.3': 'libssl3' if release == 'bookworm' else 'libssl3t64'}
    generation = ('1', '2', 'libgpiod2') if release == 'bookworm' else ('2', '3', 'libgpiod3')
    mapping['libgpiodcxx.so.' + generation[0]] = generation[2]
    mapping['libgpiod.so.' + generation[1]] = generation[2]
    needed = re.findall(r'\(NEEDED\).*\[(.*?)\]', dynamic)
    if not needed:
        raise ValueError('executable has no required shared libraries')
    unsupported = [name for name in needed if name not in mapping]
    if unsupported:
        raise ValueError(f'unsupported libraries for {release}: {unsupported}')
    return sorted({mapping[name] for name in needed})
