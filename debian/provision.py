#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Package configuration for an enrolled station. No package or driver installs."""
import json
import os
from pathlib import Path
import pwd
import stat
import subprocess
import sys

import application_state_install as state
import history_install as history
import picotool_install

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


def run(*args):
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL, timeout=90)


def check_picotool():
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


def start():
    check()
    run('/usr/bin/systemctl', 'daemon-reload')
    units = ['wsprrypi-maintenance.service', 'wsprrypi.service']
    if (UNITS/WEB).exists():
        units.append(WEB)
    for unit in units:
        status = subprocess.check_output(['systemctl', 'show', '--property=LoadState', '--value', unit], text=True).strip()
        if status == 'masked':
            continue
        if status != 'loaded':
            raise ValueError('unavailable station service: '+unit)
        # Fresh enrollment starts after dpkg exits, outside a maintainer script.
        run('/usr/bin/systemctl', 'enable', unit)
        run('/usr/bin/deb-systemd-invoke', 'start', unit)
    if WEB in units:
        run('/usr/bin/deb-systemd-invoke', 'reload', 'apache2.service')


if __name__ == '__main__':
    if os.geteuid() or len(sys.argv) != 2:
        raise SystemExit('expected a root package operation')
    {'check': check, 'core': configure, 'web': web, 'start': start}[sys.argv[1]]()
