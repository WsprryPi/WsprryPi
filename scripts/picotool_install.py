"""Validate picotool commands and build inputs without accessing USB."""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile

from precompiled_binary import elf_header

PREFIX = Path('/usr/local/lib/picotool')
OPTIONS = {
    'info': ('-a', '--ser'), 'save': ('-r', '-v', '-t', '--ser'),
    'load': ('--ignore-partitions', '-v', '-u', '-x', '--ser'),
    'verify': ('-t', '-o', '--ser'), 'erase': ('-r', '--ser'),
}
MAX_ARCHIVE = 32 * 1024 * 1024
MAX_CONTENT = 64 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*arguments, **kwargs):
    return subprocess.run([str(item) for item in arguments], check=True, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
                          env={**os.environ, 'LC_ALL': 'C'}, **kwargs).stdout


def validate(path):
    report = run(path, 'version')
    version = re.match(r'^picotool v(\d+)\.(\d+)\.(\d+) ', report)
    require(version and int(version[1]) == 2 and
            tuple(map(int, version.groups())) >= (2, 3, 0) and 'without USB support' not in report,
            'picotool 2.3 or newer within 2.x, with USB support, is required')
    for operation, options in OPTIONS.items():
        help_text = run(path, 'help', operation)
        require(all(re.search(r'(?<![\w-])' + re.escape(option) + r'(?![\w-])', help_text)
                    for option in options), 'picotool lacks required ' + operation + ' options')

    return '.'.join(version.groups())


DEFAULT_INPUTS = Path(__file__).resolve().parents[1] / 'config/picotool-release.json'


def build_inputs(path):
    policy = json.loads(path.read_text())
    for key in ('picotool_revision', 'sdk_revision'):
        revision = policy.get(key)
        require(isinstance(revision, str) and re.fullmatch('[0-9a-f]{40}', revision),
                'Invalid source revision')
    require(policy.get('schema') == 'wsprrypi-picotool-release/1', 'Unsupported picotool release policy')
    return policy


def policy_record(policy, target):
    require(policy.get('schema') == 'wsprrypi-picotool-release/1',
            'Unsupported picotool release policy')
    require(target in policy['targets'], 'Unsupported picotool target')
    record = policy['targets'][target]
    require(record['asset'] == 'picotool-' + target + '.tar.gz' and
            type(record['bytes']) is int and 0 < record['bytes'] <= MAX_ARCHIVE and
            re.fullmatch(r'[0-9a-f]{64}', record['sha256']), 'Invalid picotool archive identity')
    require({'picotool', 'enc_bootloader.elf', 'xip_ram_perms.elf', 'rp2350_otp_contents.json'} <=
            set(record['files']), 'Incomplete picotool support-file inventory')
    return record


def unpack(data, record, destination):
    require(len(data) == record['bytes'] and sha(data) == record['sha256'],
            'picotool archive size/SHA-256 mismatch')
    inventory = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            require(member.isfile() and not path.is_absolute() and '..' not in path.parts and
                    str(path) == member.name and member.name not in inventory,
                    'Unsafe or duplicate picotool archive entry')
            total += member.size
            require(total <= MAX_CONTENT and len(inventory) < 256, 'Oversized picotool content')
            require(member.name in record['files'], 'Unexpected picotool package file')
            payload = archive.extractfile(member).read()
            require({'bytes': len(payload), 'sha256': sha(payload)} == record['files'][member.name],
                    'picotool package file identity mismatch')
            inventory[member.name] = payload
    require(set(inventory) == set(record['files']), 'Incomplete picotool package')
    for name, payload in inventory.items():
        path = destination/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        path.chmod(0o755 if name == 'picotool' else 0o644)


def validate_elf(path, target):
    cpu, _release = target.split('-')
    elf_header(path, cpu)
    loader = '/lib/ld-linux-armhf.so.3' if cpu == 'armv6' else '/lib/ld-linux-aarch64.so.1'
    require(f'Requesting program interpreter: {loader}]' in run('readelf', '-l', path),
            'picotool has an unexpected dynamic loader')
    if cpu == 'armv6':
        attrs = run('readelf', '-A', path)
        require(all(re.search(pattern, attrs, re.M) for pattern in
                    (r'Tag_CPU_arch: v6$', r'Tag_FP_arch: VFPv2$',
                     r'Tag_ABI_VFP_args: VFP registers$')), 'picotool is not ARMv6/VFPv2 hard-float')
    require('[libusb-1.0.so.0]' in run('readelf', '-d', path), 'picotool does not link libusb')
