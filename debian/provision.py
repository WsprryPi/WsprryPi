#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Package configuration for an enrolled station. No package or driver installs."""
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import tempfile
import time

import application_state_install as state
import history_install as history

ROOT = Path('/var/lib/wsprrypi')
CONFIG = Path('/etc/wsprrypi')
LISTENERS = ROOT / 'listeners.json'
UNITS = Path('/usr/lib/systemd/system')
WEB = 'wsprrypi-web.service'
TRANSACTION = Path('/var/lib/wsprrypi-apt/transaction.json')


def directory(path, mode):
    path.mkdir(mode=mode, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode & 0o022:
        raise ValueError(f'unsafe station directory {path}')


def check():
    history.check_packaged_observation()
    for name in ('/usr/local/bin/wsprrypi', '/usr/local/bin/wsprrypi_debug',
                 '/usr/local/lib/wsprrypi/route_application.py', '/usr/local/etc/wsprrypi.ini'):
        if os.path.lexists(name):
            raise ValueError(f'legacy ownership requires review: {name}')
    if os.path.lexists(CONFIG):
        history.safe(CONFIG, directory=True)
        for path in CONFIG.iterdir():
            history.safe(path)


def run(*args, timeout=90):
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL, timeout=timeout)


def check_picotool():
    import picotool_install
    path = '/usr/bin/picotool'
    info = os.lstat(path)
    owner = picotool_install.run('/usr/bin/dpkg-query', '-S', path).strip()
    arch = picotool_install.run('/usr/bin/dpkg', '--print-architecture').strip()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_mode & 0o022
            or owner not in (f'picotool: {path}', f'picotool:{arch}: {path}')
            or picotool_install.run('/usr/bin/dpkg-divert', '--truename', path).strip() != path):
        raise ValueError('expected a package-owned picotool executable')
    picotool_install.validate(path)


def retained_daemon():
    if not os.path.lexists(TRANSACTION):
        return False
    history.safe(TRANSACTION.parent, directory=True)
    history.safe(TRANSACTION)
    tx = json.loads(TRANSACTION.read_bytes())
    return (tx.get('phase') == 'held' and 'wsprrypi-core' in tx['targets']
            and 'wsprrypi.service' in tx.get('unchanged', []))


def check_live_listeners():
    # The live owner holds exclusive state admission. A byte-identical
    # reinstall must not open its database offline or rewrite its bootstrap.
    saved = state.read_listeners(LISTENERS)
    view = json.loads(subprocess.check_output(
        ['/usr/bin/wsprrypi', '--settings', 'read'], timeout=10))
    if (view['schema'] != 'advanced-settings/1' or view['role'] != 'pi' or
            view['settings']['Operation.Web Port']['saved'] != saved['web_port'] or
            view['settings']['Operation.Socket Port']['saved'] != saved['socket_port']):
        raise ValueError('live station listener settings differ from bootstrap')


def configure():
    check()
    check_picotool()
    directory(CONFIG, 0o755)
    directory(ROOT, 0o700)
    if os.path.lexists(TRANSACTION):
        history.safe(TRANSACTION.parent, directory=True)
        history.safe(TRANSACTION)
        tx = json.loads(TRANSACTION.read_bytes())
        if tx.get('newStation') and hardware_record() is None:
            store(ROOT/'hardware-setup.json', b'{"phase":"pending"}\n', 0o600)
    try:
        user = pwd.getpwnam('wsprrylog')
    except KeyError:
        run('/usr/sbin/useradd', '--system', '--user-group', '--no-create-home',
            '--home-dir', '/nonexistent', '--shell', '/usr/sbin/nologin', 'wsprrylog')
        user = pwd.getpwnam('wsprrylog')
    if not user.pw_uid or user.pw_shell != '/usr/sbin/nologin' or user.pw_dir != '/nonexistent':
        raise ValueError('unrecognized logging account')
    if retained_daemon():
        check_live_listeners()
    else:
        state.admit('/usr/bin/wsprrypi', ROOT/'application-state', '/usr/local/etc/wsprrypi.ini', LISTENERS)
    if state.read_listeners(LISTENERS)['role'] != 'pi':
        raise ValueError('controller state is not a station')


def proxy(settings):
    web, socket = settings['web_port'], settings['socket_port']
    lines = ['# Managed by wsprrypi-web', 'Include /etc/wsprrypi/apache-network-policy.conf',
             'Alias /wsprrypi/ /usr/share/wsprrypi/web/', '<Directory /usr/share/wsprrypi/web>',
             '    Options -Indexes', '    AllowOverride None', '    Require all granted', '</Directory>']
    for path in ('config', 'version', 'api/support-bundles', 'api/recovery', 'api/support-intake',
                 'api/network-safety', 'api/rp1-gpclk-route', 'api/control/v1', 'socket'):
        origin = f'ws://127.0.0.1:{socket}' if path == 'socket' else f'http://127.0.0.1:{web}'
        for directive in ('ProxyPass', 'ProxyPassReverse'):
            lines.append(f'{directive} /wsprrypi/{path} {origin}/{path}')
    return '\n'.join(lines)+'\n'


def web():
    check()
    target = CONFIG/'apache-proxy.conf'
    data = proxy(state.read_listeners(LISTENERS)).encode()
    if os.path.lexists(target):
        history.safe(target)
        if target.read_bytes() != data:
            raise ValueError('review existing Apache proxy settings')
    else:
        history.write(target, data)
    run('/usr/sbin/a2enmod', '-q', 'proxy_http', 'proxy_wstunnel', 'headers')
    run('/usr/sbin/a2enconf', '-q', 'wsprrypi')
    run('/usr/sbin/apache2ctl', 'configtest')


def store(path, data, mode):
    # Keep unrelated settings and the old file intact until replacement.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            if os.path.lexists(path):
                info = path.lstat()
                if info.st_nlink != 1 or info.st_uid or not stat.S_ISREG(info.st_mode) or info.st_mode & 0o022:
                    raise ValueError('unsafe setup destination: '+str(path))
                if info.st_gid != os.fstat(f.fileno()).st_gid:
                    os.fchown(f.fileno(), -1, info.st_gid)
            if stat.S_IMODE(os.fstat(f.fileno()).st_mode) != mode:
                os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
            os.replace(temp, path)
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temp.unlink(missing_ok=True)


def hardware_record():
    path = ROOT/'hardware-setup.json'
    history.safe(ROOT, directory=True)
    if not os.path.lexists(path):
        # An established installation without a first-install request
        # must never inherit new hardware defaults on an upgrade.
        return None
    history.safe(path)
    if path.stat().st_mode & 0o077 or path.stat().st_nlink != 1:
        raise ValueError('unsafe hardware progress')
    record = json.loads(path.read_bytes())
    if record not in ({'phase':'pending'}, {'phase':'complete'}):
        raise ValueError('invalid hardware progress')
    return record['phase']


def hardware():
    if hardware_record() != 'pending':
        return
    model = Path('/proc/device-tree/model').read_bytes().rstrip(b'\0')
    # The provider checks the board, SoC and model together, even for opt-out.
    result = subprocess.check_output(['/usr/bin/python3', '-I',
        '/usr/libexec/rp1-gpclk-dkms/package_preflight.py', 'policy'], timeout=15, text=True)
    if result.strip() not in ('eligible', 'inactive') or not model.startswith(b'Raspberry Pi'):
        raise ValueError('target Pi identity unavailable')
    boot = Path('/boot/firmware/config.txt')
    if not os.path.lexists(boot) and not boot.parent.is_dir():
        boot = Path('/boot/config.txt')
    history.safe(Path('/boot'), directory=True)
    history.safe(boot.parent, directory=True)
    history.safe(boot)
    files = [(boot, rb'dtparam=i2c_arm=on', b'[all]\ndtparam=i2c_arm=on')]
    if not model.startswith((b'Raspberry Pi 5', b'Raspberry Pi Compute Module 5')):
        files.append((Path('/etc/modprobe.d/alsa-blacklist.conf'), rb'blacklist\s+snd_bcm2835',
                      b'blacklist snd_bcm2835'))
    for path, pattern, line in files:
        history.safe(path.parent, directory=True)
        data, mode = b'', 0o644
        if os.path.lexists(path):
            history.safe(path)
            if path.stat().st_nlink != 1:
                raise ValueError('linked hardware settings')
            mode = stat.S_IMODE(path.stat().st_mode)
            data = path.read_bytes()
        if any(re.fullmatch(pattern, item.split(b'#', 1)[0].strip()) for item in data.splitlines()):
            continue
        # Write the notice first so a crash cannot lose the reboot request.
        for notice in (Path('/run/reboot-required'), Path('/run/reboot-required.pkgs')):
            if os.path.lexists(notice):
                history.safe(notice)
        notice = Path('/run/reboot-required')
        if not notice.exists():
            store(notice, b'*** System restart required ***\n', 0o644)
        pkgs = Path('/run/reboot-required.pkgs')
        previous = pkgs.read_bytes() if pkgs.exists() else b''
        if b'wsprrypi-core' not in previous.splitlines():
            store(pkgs, previous + (b'\n' if previous and not previous.endswith(b'\n') else b'') + b'wsprrypi-core\n', 0o644)
        store(path, data + b'\n# WsprryPi station setup\n' + line + b'\n', mode)
    store(ROOT/'hardware-setup.json', b'{"phase":"complete"}\n', 0o600)


def permitted(unit, action='start'):
    policy = '/usr/sbin/policy-rc.d'
    if not os.access(policy, os.X_OK):
        return True
    result = subprocess.run([policy, unit, action], timeout=15)
    if result.returncode not in (0, 100, 101, 104):
        raise ValueError('cannot establish service policy for '+unit)
    return result.returncode != 101


def active(unit):
    return subprocess.run(['systemctl', 'is-active', '--quiet', unit]).returncode == 0


def ready(web):
    import http.client
    deadline = time.monotonic()+40
    ports = state.read_listeners(LISTENERS)
    endpoints = [(ports['web_port'], '/version')]
    if web:
        endpoints.append((80, '/wsprrypi/version'))
    for port, path in endpoints:
        while True:
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
            try:
                conn.request('GET', path)
                response = conn.getresponse()
                if response.status == 200 and response.read():
                    break
            except (OSError, http.client.HTTPException):
                pass
            finally:
                conn.close()
            if time.monotonic() >= deadline:
                raise ValueError(f'station listener unavailable on port {port} at {path}')
            time.sleep(.5)


def start():
    check()
    offline = os.environ.get('SYSTEMD_OFFLINE') == '1'
    if offline and Path('/run/systemd/system').exists():
        raise ValueError('offline image has a running system manager')
    if not offline:
        run('/usr/bin/systemctl', 'daemon-reload')
        hardware()
    units = ['wsprrypi-maintenance.service', 'wsprrypi.service']
    if (UNITS/WEB).exists():
        units.append(WEB)
    started = set()
    for unit in units:
        if offline:
            if (Path('/etc/systemd/system')/unit).is_symlink() and (Path('/etc/systemd/system')/unit).resolve() == Path('/dev/null'):
                continue
            run('/usr/bin/systemctl', '--root=/', 'enable', unit)
            continue
        status = subprocess.check_output(['systemctl', 'show', '--property=LoadState', '--value', unit], text=True).strip()
        if status == 'masked':
            continue
        if status != 'loaded':
            raise ValueError('unavailable station service: '+unit)
        run('/usr/bin/systemctl', 'enable', unit)
        if not permitted(unit):
            if unit == units[0]:
                # The daemon Wants maintenance even when direct start is denied.
                store(TRANSACTION.parent/'handback/maintenance-inactive', b'1\n', 0o600)
            continue
        if unit == WEB and units[1] not in started:
            continue
        # Allow systemd to finish both pre-start helpers before the caller
        # times out, including on low-memory armhf hosts during APT work.
        timeout = 330 if unit == 'wsprrypi.service' and sys.maxsize == 2**31-1 else 90
        run('/usr/bin/deb-systemd-invoke', 'start', unit, timeout=timeout)
        if not active(unit):
            raise ValueError('station service not active: '+unit)
        started.add(unit)
    proxy_active = WEB in started and active('apache2.service') and permitted('apache2.service', 'reload')
    if proxy_active:
        run('/usr/bin/deb-systemd-invoke', 'reload', 'apache2.service')
    if WEB in started:
        ready(proxy_active)
    for unit in started:
        if not active(unit):
            raise ValueError('station service exited during startup: '+unit)


if __name__ == '__main__':
    if os.geteuid() or len(sys.argv) != 2:
        raise SystemExit('expected a root package operation')
    {'check': check, 'core': configure, 'web': web, 'start': start, 'boot': hardware}[sys.argv[1]]()
