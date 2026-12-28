#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Package configuration for a Debian station. No package or driver installs."""
import configparser
import hashlib
import io
import json
import shutil
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
import sys
import tempfile

import application_state_install as state
import history_install as history

MOUNTS = Path('/proc/self/mountinfo') if sys.platform == 'linux' else None
ROOT = Path('/var/lib/wsprrypi')
CONFIG = Path('/etc/wsprrypi')
LISTENERS = ROOT / 'listeners.json'


def directory(path, mode, *, private=False):
    path.mkdir(mode=mode, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode & 0o022:
        raise ValueError(f'unsafe station directory {path}')
    if private and (info.st_gid != 0 or stat.S_IMODE(info.st_mode) != mode):
        raise ValueError(f'expected private root:root mode {mode:04o} directory at {path}')


def check(*, convert=False):
    history.check_packaged_observation(convert=convert)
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


def legacy_ini(text, *, public=False):
    # The application parser supplies current defaults, validates settings and
    # derives Manual PPM from Calibration.PPM when GPIO.Use NTP is false.
    ini = configparser.ConfigParser(interpolation=None, strict=False, delimiters=('=',))
    ini.optionxform = str
    ini.read_string('\n'.join(line.partition(';')[0].strip() for line in text.splitlines()))
    if ini.defaults() or (public and set(ini.sections()) - {'Control','Common','Extended','Server'}):
        raise ValueError('Unexpected settings in legacy INI')
    for old, new, keys in (
        ('Common', 'WSPR', 'Call Sign,Grid Square,TX Power,Frequency'),
        ('Common', 'GPIO', 'Transmit Pin'), ('Extended', 'GPIO', 'Power Level'),
        ('Extended', 'Calibration', 'PPM'), ('Extended', 'Operation', 'LED Pin,Use LED'),
        ('Server', 'Operation', 'Web Port,Socket Port,Use Shutdown,Shutdown Button'),
        ('Extended', 'WSPR', 'Offset:Use Random Offset'),
        ('Extended', 'GPIO', 'Use NTP,Self Cal:Use NTP'),
    ):
        if old in ini:
            if new not in ini:
                ini.add_section(new)
            for pair in keys.split(','):
                key, _, target = pair.partition(':')
                if key in ini[old]:
                    ini[new].setdefault(target or key, ini[old][key])
    for old in ('Control', 'Common', 'Extended', 'Server'):
        ini.remove_section(old)
    # Never hide a misspelled current setting by adding its canonical default.
    for section in ini.sections():
        if section.lower() == 'operation' and (section != 'Operation' or any(
                key.lower() == 'mode' and key != 'Mode' for key in ini[section])):
            raise ValueError('Noncanonical Operation or Mode in legacy INI')
    if 'Operation' not in ini:
        ini.add_section('Operation')
    ini['Operation'].setdefault('Mode', 'WSPR')
    ini['Operation'].update({'Transmit':'False', 'Enable on Boot':'Never'})
    result = io.StringIO()
    ini.write(result)
    return result.getvalue().encode()


def install_state(root, database):
    local = root/'usr/local'
    current, prior = (local/'etc'/name for name in ('wsprrypi.ini', 'wspr.ini'))
    source = current if os.path.lexists(current) else prior
    helpers = 'shutdown-button shutdown_button shutdown-watch shutdown_watch wspr-watch wspr_watch'.split()
    units = ('wspr wsprrypi wsprrypi-web wsprrypi-maintenance wsprrypi-rp1-reconcile'.split() + helpers)
    programs = {'/usr/local/bin/'+name for name in ('wspr', 'wspr_debug', 'wsprrypi', 'wsprrypi_debug')}
    programs.update('/usr/local/bin/'+name+'.py' for name in helpers)
    programs.add('/usr/local/lib/wsprrypi/runtime_reconcile.py')
    paths = [root/name[1:] for name in sorted(programs)]
    paths += [local/'lib/wsprrypi'/name for name in ('route_application.py',
              'rp1_gpclk_dkms_install.py', 'rp1-provider-requirements.json')]
    paths += [root/'etc/systemd/system/wsprrypi.service.d/92-rp1-reconcile.conf',
              root/'var/lib/wsprrypi/rp1-startup-files.json', local/'etc/wsprrypi-listeners.json',
              local/'etc/wsprrypi-apache-network-policy.conf']
    paths += [root/directory/(name+'.service') for directory in ('etc/systemd/system','usr/lib/systemd/system')
              for name in units if directory.startswith('etc') or name in helpers+['wspr','wsprrypi-rp1-reconcile']]
    paths += [root/directory/name for directory in ('var/www/html','var/log','etc/logrotate.d')
              for name in ('wspr','wsprrypi','WsprryPi')]
    site = root/'etc/apache2/sites-enabled/wsprrypi.conf'
    paths += [site, root/'etc/apache2/sites-available/wsprrypi.conf']
    paths = [p for p in paths if os.path.lexists(p) and not (p.is_symlink() and os.readlink(p)=='/dev/null')]
    # A retained package database has a package listener descriptor. A script
    # installation kept its descriptor in /usr/local/etc.
    established = os.path.lexists(database)
    legacy = any('wspr' in p.name.lower() or p.parent.name == 'wsprrypi' for p in paths)
    if not legacy and not os.path.lexists(source) and (not established or os.path.lexists(LISTENERS)):
        return state.admit('/usr/bin/wsprrypi', database, current, LISTENERS)
    # Never follow directory aliases or remove a subtree containing package files.
    names = set()
    trees = []
    services = set()
    inputs = [source] if not established and os.path.lexists(source) else []
    for path in paths + inputs:
        if path.parent.resolve() != path.parent:
            raise ValueError(f'Unsafe legacy parent {path.parent}')
        name = '/'+str(path.relative_to(root))
        names.add(name)
        if not path.is_symlink() and path.is_dir():
            if path.parent not in (root/'var/log', root/'var/www/html') or path.is_mount():
                raise ValueError(f'Unexpected legacy directory {path}')
            trees.append(name+'/')
        if path.suffix == '.service':
            history.safe(path)
            starts = re.findall(r'(?m)^ExecStart=(?:(?:/usr/bin/)?python3 +)?(\S+)', path.read_text())
            if len(starts) != 1 or starts[0] not in programs:
                raise ValueError(f'Unrecognized service {path}')
            services.add(path.name)
    # is_mount() misses nested and same-filesystem bind mounts.
    if trees and MOUNTS:
        for line in MOUNTS.read_bytes().splitlines():
            mount = Path(os.fsdecode(line.split()[4].replace(b'\\040', b' ')))
            if any(mount.is_relative_to(root/tree[1:]) for tree in trees):
                raise ValueError(f'Mounted legacy tree {mount}')
    info = root/'var/lib/dpkg/info'
    if not (info/'wsprrypi-core.list').is_file():
        raise ValueError('Cannot verify package ownership')
    trees = tuple(trees)
    for listing in info.glob('*.list'):
        for entry in listing.read_text(errors='surrogateescape').splitlines():
            if entry in names or entry.startswith(trees) or ('/usr'+entry in names and entry.startswith('/lib/')):
                raise ValueError(f'Package-owned legacy path {entry}')
    if inputs:
        history.safe(source.parent, directory=True)
        meta = source.lstat()
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_uid != os.geteuid() or meta.st_size > 1048576:
            raise ValueError(f'Unsafe legacy INI {source}')
        if meta.st_mode & 0o022 and source != prior:
            raise ValueError(f'Unsafe legacy INI {source}')
    if services:
        run('systemctl', 'disable', '--now', *sorted(services))
    if inputs:
        # v1 installed root-owned wspr.ini as 0666 for its PHP editor.
        public = source == prior and bool(meta.st_mode & 0o022)
        data = legacy_ini(source.read_text(), public=public)
        store(source, data, 0o600, public=public)
    state.admit('/usr/bin/wsprrypi', database, source, LISTENERS, convert=True)
    for path in paths:
        if not path.is_symlink() and path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
    if services:
        run('systemctl', 'daemon-reload')
    if site in paths:
        run('systemctl', 'try-reload-or-restart', 'apache2.service')


def load_i2c_dev():
    # Offline images get the vendor modules-load.d file at unpack time. Never
    # load a module into the build host, even with /run mounted in a chroot.
    if (not Path('/run/systemd/system').is_dir() or
            os.environ.get('SYSTEMD_OFFLINE', '').lower() in ('1', 'yes', 'true', 'on')):
        return
    try:
        for flag in ('--chroot', '--container'):
            result = subprocess.run(['/usr/bin/systemd-detect-virt', '--quiet', flag],
                                    stdin=subprocess.DEVNULL, timeout=10)
            if result.returncode == 0:
                return
            if result.returncode != 1:
                result.check_returncode()
        # Resolve by basename so administrator overrides also apply at install.
        run('/lib/systemd/systemd-modules-load', 'wsprrypi-core.conf')
        if Path('/sys/class/i2c-dev').is_dir():
            return
        reason = 'the kernel did not expose /sys/class/i2c-dev'
    except (OSError, subprocess.SubprocessError) as exc:
        reason = str(exc)
    print(f'Warning: i2c-dev unavailable ({reason}). Check kernel module support and local module policy before using Si5351.', file=sys.stderr)


def configure(first=False):
    if os.path.lexists('/var/lib/wsprrypi-controller-install'):
        raise ValueError('Controller installation is not a station')
    database = ROOT/'application-state'
    existing = os.path.lexists(database)
    if not existing and (not first or os.path.lexists(LISTENERS)):
        raise ValueError(f'Missing established SQLite state at {database}. Restore it before continuing.')
    check_picotool()
    directory(CONFIG, 0o755)
    directory(ROOT, 0o700)
    directory(ROOT / 'support-bundles', 0o700, private=True)
    try:
        user = pwd.getpwnam('wsprrylog')
    except KeyError:
        run('/usr/sbin/useradd', '--system', '--user-group', '--no-create-home',
            '--home-dir', '/nonexistent', '--shell', '/usr/sbin/nologin', 'wsprrylog')
        user = pwd.getpwnam('wsprrylog')
    if not user.pw_uid or user.pw_shell != '/usr/sbin/nologin' or user.pw_dir != '/nonexistent':
        raise ValueError('unrecognized logging account')
    if not existing and hardware_record() is None:
        store(ROOT/'hardware-setup.json', b'{"phase":"pending"}\n', 0o600)
    if first:
        install_state(Path('/'), database)
    elif Path('/run/systemd/system').is_dir() and subprocess.run(
            ['systemctl', 'is-active', '--quiet', 'wsprrypi.service']).returncode == 0:
        check_live_listeners()
    else:
        state.admit('/usr/bin/wsprrypi', database, '/usr/local/etc/wsprrypi.ini', LISTENERS)
    check(convert=first)
    if state.read_listeners(LISTENERS)['role'] != 'pi':
        raise ValueError('controller state is not a station')
    load_i2c_dev()


def proxy(settings):
    web, socket = settings['web_port'], settings['socket_port']
    lines = ['# Managed by wsprrypi-web', 'Include /etc/wsprrypi/apache-network-policy.conf',
             'Alias /wsprrypi/ /usr/share/wsprrypi/web/', '<Directory /usr/share/wsprrypi/web>',
             '    Options -Indexes', '    AllowOverride None', '    Require all granted', '</Directory>']
    for path in ('config', 'version', 'api/support-bundles', 'api/recovery', 'api/support-intake',
                 'api/network-safety', 'api/control/v1', 'socket'):
        origin = f'ws://127.0.0.1:{socket}' if path == 'socket' else f'http://127.0.0.1:{web}'
        for directive in ('ProxyPass', 'ProxyPassReverse'):
            lines.append(f'{directive} /wsprrypi/{path} {origin}/{path}')
    return '\n'.join(lines)+'\n'


ROOT_INCLUDE = b'Include /usr/share/wsprrypi/apache-root.conf\n'
# Debian Bookworm and Trixie ship the same 000-default.conf. Unknown
# revisions stay on direct /wsprrypi/ access until reviewed.
DEFAULT_SITE_SHA256 = '39fe841a64538ee980ae4ef011bdf6ae7124f63bf44afd65553cf3e0618e952c'


def stock_home(root=Path('/')):
    www = root/'var/www/html'
    sites = root/'etc/apache2/sites-enabled'
    default = sites/'000-default.conf'
    site = root/'etc/apache2/sites-available/000-default.conf'
    index = www/'index.html'
    reference = root/'usr/share/apache2/default-site/index.html'
    try:
        if (www.resolve() != www or sites.resolve() != sites or
                any(path != index for path in www.iterdir()) or
                any(path != default for path in sites.iterdir()) or
                not default.is_symlink() or default.resolve() != site or
                any(not path.is_file() or path.is_symlink() for path in (site, index, reference)) or
                site.stat().st_size > 16384 or not 0 < reference.stat().st_size <= 65536 or
                hashlib.sha256(site.read_bytes()).hexdigest() != DEFAULT_SITE_SHA256 or
                index.stat().st_size != reference.stat().st_size or
                index.read_bytes() != reference.read_bytes()):
            return False
    except (OSError, RuntimeError):
        return False
    # Also exclude virtual hosts loaded outside sites-enabled.
    hosts = subprocess.check_output(['/usr/sbin/apache2ctl', '-t', '-D', 'DUMP_VHOSTS'], timeout=90)
    return bool(re.fullmatch(
        rb'VirtualHost configuration:\n\*:80[ \t]+\S+ +'
        rb'\(/etc/apache2/sites-enabled/000-default\.conf:1\)\n?', hosts))


def unweb():
    target = CONFIG/'apache-proxy.conf'
    if os.path.lexists(target) and LISTENERS.exists():
        history.safe(target)
        base = proxy(state.read_listeners(LISTENERS)).encode()
        if target.read_bytes() in (base, base + ROOT_INCLUDE):
            target.unlink()


def web():
    check()
    target = CONFIG/'apache-proxy.conf'
    settings = state.read_listeners(LISTENERS)
    data = proxy(settings).encode()
    previous = None
    if os.path.lexists(target):
        history.safe(target)
        previous = target.read_bytes()
        if previous not in (data, data + ROOT_INCLUDE):
            # RC.2.7 generated exactly two more directives for the retired route.
            route = 'api/rp1-gpclk-route'
            extra = ''.join(f"{verb} /wsprrypi/{route} http://127.0.0.1:{settings['web_port']}/{route}\n"
                            for verb in ('ProxyPass', 'ProxyPassReverse')).encode()
            anchor = b'ProxyPass /wsprrypi/api/control/v1 '
            if previous != data.replace(anchor, extra + anchor):
                raise ValueError('review existing Apache proxy settings')
    run('/usr/sbin/a2enmod', '-q', 'proxy_http', 'proxy_wstunnel', 'headers')
    # Keep the base include present even on a failed first configuration.
    # Otherwise a2enconf would leave Apache referencing a missing file.
    if previous not in (data, data + ROOT_INCLUDE):
        history.write(target, data)
        previous = data
    run('/usr/sbin/a2enconf', '-q', 'wsprrypi')
    wanted = data + ROOT_INCLUDE if stock_home() else data
    if previous != wanted:
        history.write(target, wanted)
    try:
        run('/usr/sbin/apache2ctl', 'configtest')
    except Exception:
        if previous != wanted:
            history.write(target, previous)
        raise


def store(path, data, mode, *, public=False):
    # Keep unrelated settings and the old file intact until replacement.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            if os.path.lexists(path):
                info = path.lstat()
                if info.st_nlink != 1 or info.st_uid or not stat.S_ISREG(info.st_mode) or (not public and info.st_mode & 0o022):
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
    if not model.startswith(b'Raspberry Pi'):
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


if __name__ == '__main__':
    if os.geteuid() or len(sys.argv) != 2:
        raise SystemExit('expected a root package operation')
    {'install': lambda: configure(True), 'core': configure, 'web': web, 'unweb': unweb, 'boot': hardware}[sys.argv[1]]()
