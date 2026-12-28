#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Unprivileged station-only APT query. Never acquire lists or commit changes."""
import email.utils
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time

CACHE_ROOT = Path('/tmp')
HOST = 'apt.wsprrypi.net'
SOURCE = Path('/etc/apt/sources.list.d/wsprrypi.sources')
KEY = Path('/usr/share/keyrings/wsprrypi-archive-keyring.gpg')
LISTS = Path('/var/lib/apt/lists')
PACKAGES = ('wsprrypi-core', 'wsprrypi-web', 'wsprrypi')
CHANNELS = {
    'stable': 'main node',
    'testing': 'main testing node node-testing',
    'development': 'main testing development node node-testing node-development',
}


def subscription(text, suite, arch):
    # Match the bootstrap's signed deb822 subscription, including shared Insights components.
    lines = text.splitlines()
    if suite not in ('bookworm', 'trixie') or arch not in ('arm64', 'armhf') or len(lines) != 6:
        return None
    if lines != ['Types: deb', 'URIs: https://' + HOST, 'Suites: ' + suite, lines[3],
                 'Architectures: ' + arch, 'Signed-By: ' + str(KEY)] or not lines[3].startswith('Components: '):
        return None
    parts = [x for x in lines[3].split()[1:] if not x.startswith('insights-')]
    return next((name for name, value in CHANNELS.items() if value.split() == parts), None)


def release(suite, arch, channel, now):
    prefix = f'{HOST}_dists_{suite}_'
    signed = LISTS/(prefix + 'InRelease')
    subprocess.run(['/usr/bin/gpgv', '--keyring', KEY, signed], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
    text = signed.read_text()

    def timestamp(key):
        value = re.search(r'^' + key + r': (.+)$', text, re.M)
        return int(email.utils.parsedate_to_datetime(value[1]).timestamp())
    published, expires = timestamp('Date'), timestamp('Valid-Until')
    if not published <= now < expires:
        return None
    for part in CHANNELS[channel].split():
        if not part.startswith('node'):
            continue
        name = f'{part}/binary-{arch}/Packages'
        entry = re.search(r'^ +([0-9a-f]{64}) +(\d+) +' + name + '$', text, re.M)
        if not entry:
            return None
        indexes = list(LISTS.glob(prefix + name.replace('/', '_') + '*'))
        if not indexes and int(entry[2]) == 0:
            continue
        if len(indexes) != 1:
            return None
        data = subprocess.check_output(['/usr/lib/apt/apt-helper', 'cat-file', indexes[0]],
                                       stderr=subprocess.DEVNULL, timeout=3)
        if len(data) != int(entry[2]) or hashlib.sha256(data).hexdigest() != entry[1]:
            return None
    return published, expires


def eligible_origin(version, suite, channel):
    origins = [o for o in version.origins if o.archive != 'now']
    return bool(origins and version.uris and
                all(uri.startswith('https://' + HOST + '/') for uri in version.uris) and
                all(o.trusted and o.site == HOST and o.origin == 'WsprryPi' and o.archive == suite
                    and o.component.startswith('node') and o.component in CHANNELS[channel].split()
                    for o in origins))


def assess(cache, policy, suite, channel):
    packages = [cache[n] for n in PACKAGES if n in cache and cache[n].is_installed]
    if not all(n in cache and cache[n].is_installed for n in PACKAGES[:2]):
        return {'status': 'configuration'}
    target = packages[-1]
    installed = target.installed.version
    candidate = target.candidate.version if target.candidate else None
    result = dict(installed=installed, candidate=candidate, status='blocked')
    if any(p.installed.version != installed or p._pkg.current_state != policy.CURSTATE_INSTALLED
           for p in packages) or cache.broken_count:
        return result
    if any(p._pkg.selected_state == policy.SELSTATE_HOLD for p in packages):
        return dict(result, status='held')
    if any(p._pkg.selected_state != policy.SELSTATE_INSTALL or not p.candidate or
           p.candidate.version != candidate for p in packages):
        return result
    comparison = policy.version_compare(candidate, installed)
    if comparison <= 0:
        return dict(result, status='current' if comparison == 0 else 'ahead')
    if not all(eligible_origin(p.candidate, suite, channel) for p in packages):
        return result
    # Resolve the complete installed profile in memory, respecting local pins.
    target.mark_install(auto_fix=True, auto_inst=True, from_user=False)
    if cache.broken_count or not all(p.marked_upgrade and p.candidate.version == candidate for p in packages):
        return result
    changes = cache.get_changes()
    chrony = cache['chrony'] if 'chrony' in cache else None
    timesyncd = cache['systemd-timesyncd'] if 'systemd-timesyncd' in cache else None
    for p in changes:
        if (p == timesyncd and p.marked_delete and p.is_installed
                and p._pkg.selected_state == policy.SELSTATE_INSTALL
                and p._pkg.current_state == policy.CURSTATE_INSTALLED
                and chrony in changes and chrony.marked_install and not chrony.is_installed):
            continue
        if (p.marked_delete or p.marked_downgrade or p._pkg.selected_state == policy.SELSTATE_HOLD
                or not p.candidate or not p.candidate.downloadable
                or not any(o.trusted for o in p.candidate.origins)):
            return result
    return dict(result, status='available')


def inspect(now):
    import apt
    import apt_pkg
    import platform
    suite = platform.freedesktop_os_release().get('VERSION_CODENAME')
    arch = apt_pkg.config.find('APT::Architecture')
    if not SOURCE.is_file() or not KEY.is_file():
        return {'status': 'configuration'}
    channel = subscription(SOURCE.read_text(), suite, arch)
    if not channel:
        return {'status': 'configuration'}
    try:
        dates = release(suite, arch, channel, now)
    except (subprocess.SubprocessError, OSError, ValueError, TypeError, IndexError):
        dates = None
    if not dates:
        return dict(status='stale', channel=channel)
    with apt.Cache(memonly=True) as cache:
        result = assess(cache, apt_pkg, suite, channel)
    return dict(result, channel=channel, published=dates[0], expires=dates[1])


def fingerprint():
    paths = [SOURCE, KEY, LISTS, Path('/var/lib/dpkg/status'), Path('/etc/apt/preferences'),
             Path('/etc/apt/sources.list'), Path('/etc/apt/apt.conf'), Path(__file__)]
    paths.extend(sorted(LISTS.glob(HOST + '_*')))
    for directory in ('preferences.d', 'sources.list.d', 'apt.conf.d'):
        paths.extend(sorted((Path('/etc/apt')/directory).glob('*')))
    return [[str(path), path.stat().st_ctime_ns] for path in paths if path.is_file() or path == LISTS]


def query(manual):
    # Share results between Apache workers. A private directory prevents other
    # local accounts from supplying a cache file or substituting a symlink.
    directory = CACHE_ROOT/f'wsprrypi-apt-{os.geteuid()}'
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError('cache')
    with (directory/'status').open('a+') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        now = int(time.time())
        stamp = fingerprint()
        stream.seek(0)
        try:
            saved = json.load(stream)
            result = saved['result']
            if (not manual and saved['stamp'] == stamp and now < result.get('expires', now + 1)
                    and 0 <= now - result['checked'] < 3600):
                return result
        except (ValueError, KeyError, TypeError):
            pass
        result = dict(inspect(now), checked=now)
        if fingerprint() != stamp:
            return {'status': 'unknown'}
        stream.truncate(0)
        json.dump(dict(stamp=stamp, result=result), stream)
        return result


if __name__ == '__main__':
    try:
        print(json.dumps(query(sys.argv[1:] == ['--manual'])))
    except Exception:
        print('{"status":"unknown"}')
