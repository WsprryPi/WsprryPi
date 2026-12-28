# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

ARCHIVE = 'wsprrypi-archive-keyring_1_all.deb'
ROOT = Path('/var/lib/wsprrypi-apt')
CONFIG = ROOT/'enrollment.json'
TOOL = Path('/usr/local/lib/wsprrypi-apt/enrollment.py')
SOURCE = Path('/etc/apt/sources.list.d/wsprrypi.sources')
APT = Path('/etc/apt/apt.conf.d/92wsprrypi-admission')
DPKG = Path('/etc/dpkg/dpkg.cfg.d/92wsprrypi-admission')
ARCHIVE_KEY = Path('/usr/share/keyrings/wsprrypi-archive-keyring.gpg')
PRODUCTION_REPO = 'https://apt.wsprrypi.net'
PRODUCTION_PRIMARY = '4AF5999703D84086E3881119F1FC18BB1890DC46'
PUBLIC_SHA256 = 'f3813b0f31b426fca8364a88105c65997789d88dd0e302df1096681e9b34ca95'
BOOTSTRAP_SHA256 = 'ed3c3d2b304ff90f3a0d2cdfbda5b731229273be95282846d36671c933be8fec'
DROPINS = tuple(Path('/etc/systemd/system')/f'wsprrypi{suffix}.service.d/93-wsprrypi-package.conf'
                for suffix in ('', '-maintenance', '-web'))
RETIRED = (*DROPINS, Path('/etc/systemd/system/wsprrypi-apt-recovery.service'),
           Path('/etc/systemd/system/multi-user.target.d/93-wsprrypi-apt.conf'),
           TOOL.with_name('rp1_coordinator.py'), TOOL.with_name('station_reader.py'),
           TOOL.with_name('apt_first_install.py'))
INFO = Path('/var/lib/dpkg/info')
DEVICE_TREE = Path('/proc/device-tree')
SYSTEM = Path('/')
DRIVER = 'rp1-gpclk-dkms'
RP1_KERNEL = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+\+rpt-rpi-(2712|v8)')
PACKAGES = ('wsprrypi-core', 'wsprrypi-web', 'wsprrypi')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def trusted(path):
    for directory in path.parents:
        info = directory.lstat()
        require(directory.is_dir() and not directory.is_symlink() and not info.st_uid
                and not info.st_mode & 0o022, f'Unsafe directory {directory}')
    info = path.lstat()
    require(path.is_file() and not path.is_symlink() and not info.st_uid and info.st_nlink == 1
            and not info.st_mode & 0o022, f'Unsafe file {path}')
    return path.read_bytes()


CHANNELS = {'stable': 'main', 'testing': 'main testing', 'development': 'main testing development'}


def node_source(components, channel):
    words = components.split()
    base = [c for c in words if not c.startswith('insights-') and c != 'node' and not c.startswith('node-')]
    require(' '.join(base) in CHANNELS.values(), 'Review existing APT channel')
    require(not channel or ' '.join(base) == CHANNELS[channel], 'Existing channel differs. Review the APT source before changing channels.')
    wanted = ['node', *('node-' + c for c in base[1:])]
    current = [c for c in words if c == 'node' or c.startswith('node-')]
    require(not current or current == wanted, 'Review conflicting node components')
    return components if current else ' '.join([*words, *wanted])


def platform_info():
    suite = output('sh', '-c', '. /etc/os-release; echo "$VERSION_CODENAME"')
    arch = output('dpkg', '--print-architecture')
    require(suite in ('bookworm', 'trixie') and arch in ('arm64', 'armhf'), 'Unsupported station')
    return suite, arch


def enroll(channel):
    suite, arch = platform_info()
    prefix = f'Types: deb\nURIs: {PRODUCTION_REPO}\nSuites: {suite}\nComponents: '
    suffix = f'\nArchitectures: {arch}\nSigned-By: {ARCHIVE_KEY}\n'
    existing = os.path.lexists(SOURCE)
    if existing:
        source = trusted(SOURCE).decode()
        components = source[len(prefix):-len(suffix)]
        require(source.startswith(prefix) and source.endswith(suffix)
                and components.split()[:1] == ['main'] and '\n' not in components,
                'Review existing APT source')
    else:
        components = CHANNELS[channel or 'testing']
    desired = prefix + node_source(components, channel) + suffix
    keyring = 'wsprrypi-archive-keyring'
    if not os.path.lexists(ARCHIVE_KEY):
        require(keyring not in output('dpkg-query', '-W', '-f=${Package}\\n').splitlines(),
                'Restore the installed archive keyring first')
        require(not existing, 'Restore the installed archive keyring first')
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory)/ARCHIVE
            subprocess.check_call(['curl', '-q', '--proto', '=https', '--proto-redir', '=https',
                                   '-fsSL', '--max-time', '120', '-o', archive,
                                   PRODUCTION_REPO+'/pool/apt-20261222.1/'+ARCHIVE])
            require(hashlib.sha256(archive.read_bytes()).hexdigest() == BOOTSTRAP_SHA256,
                    'Unexpected bootstrap keyring package')
            subprocess.check_call(['dpkg', '-i', archive])
    require(trusted(ARCHIVE_KEY) and output('dpkg-query', '-W', '-f=${Status}', keyring)
            in ('install ok installed', 'hold ok installed')
            and str(ARCHIVE_KEY) in output('dpkg-query', '-L', keyring).splitlines()
            and not output('dpkg', '--verify', keyring), 'Review installed archive keyring')
    if not existing:
        with SOURCE.open('x') as stream:
            stream.write(desired)
        SOURCE.chmod(0o644)
    elif desired != source:
        return source, desired


def retirement():
    # A passive DKMS package alone does not own the outgoing station client.
    for path in ('/etc/rp1-gpclk-dkms/runtime-controller.json',
                 '/var/lib/rp1-gpclk-dkms/provider-installation.json',
                 '/var/lib/rp1-gpclk-dkms/provider-installation.json.removal-pending',
                 '/var/lib/rp1-gpclk-dkms/apt-handoff.json',
                 '/var/lib/wsprrypi/rp1-gpclk-dkms-installation.json',
                 *Path('/var/lib/wsprrypi').glob('rp1-apt-*.json')):
        require(not os.path.lexists(path), f'Managed RP1 state at {path}. Stop and retain the original client and driver.')
    for name in ('transaction.json', 'handback', 'finished-handback', 'driver-preparation.json'):
        require(not os.path.lexists(ROOT/name), 'Finish the previous package operation first')
    paths = [p for p in (APT, DPKG, *RETIRED, TOOL) if os.path.lexists(p)]
    if not os.path.lexists(CONFIG):
        require(not paths, 'Review unrecognized station hooks')
        return []
    require(not paths or TOOL in paths, 'Missing legacy helper')
    hashes = json.loads(trusted(CONFIG))['files']
    for path in [SOURCE, *paths]:
        require(hashlib.sha256(trusted(path)).hexdigest() == hashes[str(path)], f'Review changed {path}')
    return paths


def station(transition):
    names = set()
    held = False
    for line in output('dpkg-query', '-W', '-f=${Package} ${Status}\\n').splitlines():
        package, selection, error, status = line.split()
        if package not in PACKAGES:
            continue
        require(error == 'ok' and status in ('installed', 'not-installed', 'config-files'),
                'Finish dpkg recovery first')
        held |= selection == 'hold'
        if transition:
            require(status != 'config-files', f'Review residual {package} configuration before retiring hooks')
        if status == 'installed':
            require(selection in ('install', 'hold'), 'Review pending station removal first')
            names.add(package)
    require(not held or (names and not transition), 'Review station package holds first')
    require(names == set(PACKAGES[:len(names)]), 'Repair incomplete station dependencies first')
    return PACKAGES[:len(names)]


def bootstrap(args):
    if args.repository_only:
        if not os.path.lexists(SOURCE):
            require(not retirement() and not os.path.lexists(CONFIG), 'Review missing legacy source')
        enroll(args.channel)
        return
    require(not os.path.lexists('/var/lib/wsprrypi-controller-install'), 'Controller installation is not a station')
    paths = retirement()
    transition = os.path.lexists(CONFIG)
    names = station(transition)
    if names:
        require(not (args.core_only and 'wsprrypi-web' in names) and
                not (args.full and 'wsprrypi-web' not in names),
                'Use APT to change the installed station profile.')
    if names and not transition and not os.path.lexists(SOURCE):
        require(not args.channel, 'Missing station APT source. Review enrollment first.')
        print('Already managed by APT. Use APT for updates.')
        return
    change = enroll(args.channel)
    if not change:
        if names and not transition:
            print('Already managed by APT. Use APT for updates.')
            return
        result = install_node(args, names, paths, transition, [])
        show_output_guide(result)
        return

    # Let only this transaction see the new components. The live source stays
    # byte-identical for the outgoing owner until the last legacy script exits.
    original, desired = change
    with tempfile.TemporaryDirectory(dir=SOURCE.parent, prefix='.wsprrypi-') as folder:
        for path in SOURCE.parent.iterdir():
            if path != SOURCE and path.suffix in ('.list', '.sources'):
                (Path(folder)/path.name).symlink_to(path)
        staged = Path(folder)/SOURCE.name
        staged.write_text(desired)
        staged.chmod(0o644)
        result = install_node(args, names, paths, transition, ['-o', 'Dir::Etc::sourceparts=' + folder])
        require(trusted(SOURCE).decode() == original, 'APT source changed during transition')
        staged.replace(SOURCE)
    show_output_guide(result)


def check_time_swap(removals, installs):
    require(removals == ['systemd-timesyncd'] and installs.count('chrony') == 1,
            'Only replacement of systemd-timesyncd with chrony is allowed. Review the APT plan.')


def check_transaction(stream):
    # APT Pre-Install-Pkgs protocol v2 describes the locked transaction.
    require(stream.readline() == 'VERSION 2\n', 'Unexpected APT hook protocol')
    for line in stream:
        if line == '\n':
            break
    removals, installs = [], []
    for line in stream:
        name, old, direction, new, action = line.split()
        if action == '**REMOVE**':
            require(old != '-' and new == '-', 'Unexpected APT removal state')
            removals.append(name)
        elif action.startswith('/') and old == '-':
            require(direction == '<' and new != '-', 'Unexpected APT install state')
            installs.append(name)
        else:
            require(action == '**CONFIGURE**' or action.startswith('/'), 'Unknown APT action')
    check_time_swap(removals, installs)


def station_plan(options, request):
    apt = ['apt-get', *options, '-y', '--no-install-recommends']
    plan = output(*apt, '--simulate', 'install', request).splitlines()
    require(not any(line.split()[1].split(':')[0] == DRIVER for line in plan
                    if line.startswith(('Inst ', 'Conf ', 'Remv ', 'Purg '))),
            'Station installation cannot change the independent RP1 package')
    removals = [line.split()[1] for line in plan if line.startswith(('Remv ', 'Purg '))]
    if not removals:
        return apt, False
    check_time_swap(removals, [line.split()[1] for line in plan if line.startswith('Inst ')])
    require(not any(line.startswith('Purg ') for line in plan), 'Unexpected APT purge')
    return apt, True


@contextmanager
def station_install(options, request):
    apt, swap = station_plan(options, request)
    args = ['install', request]
    if not swap:
        yield [*apt, '--no-remove', *args]
        return
    # APT keys protocol options by the first word of the hook command.
    # Give this hook its own name so existing Python hooks keep their protocol.
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='wsprrypi-apt-') as folder:
        guard = Path(folder)/'check-swap'
        guard.symlink_to('/usr/bin/python3')
        hook = f'{guard} -IB {shlex.quote(str(Path(__file__).resolve()))} --check-transaction'
        yield [*apt, '--no-purge', '-o', 'DPkg::Pre-Install-Pkgs::=' + hook,
               '-o', f'DPkg::Tools::Options::{guard}::Version=2', *args]


def print_advisory(message):
    # A failed diagnostic stream must not change the package transaction result.
    try:
        print(message, file=sys.stderr)
    except OSError:
        pass


def rp1_board():
    # Match the standalone driver's supported board and SoC pairs.
    try:
        raw = (DEVICE_TREE / 'compatible').read_bytes()
        model = (DEVICE_TREE / 'model').read_bytes()
    except OSError:
        return
    if not raw.endswith(b'\0') or not model.endswith(b'\0'):
        return
    ids = raw[:-1].split(b'\0')
    boards = [item for item in ids if item.startswith(b'raspberrypi,')]
    socs = [item for item in ids if item.startswith(b'brcm,bcm')]
    models = {
        b'raspberrypi,5-model-b': (b'Raspberry Pi 5', b'Raspberry Pi 5 Model B'),
        b'raspberrypi,5-compute-module': (b'Raspberry Pi Compute Module 5', b'Raspberry Pi Compute Module 5 Lite'),
    }
    if (len(boards) != 1 or socs not in ([b'brcm,bcm2712'], [b'brcm,bcm2712d0'])
            or not all(item.isascii() and item for item in ids)
            or b'\0' in model[:-1]):
        return
    name = re.sub(rb' [Rr]ev [0-9]+(?:\.[0-9]+)*\Z', b'', model[:-1])
    if name in models.get(boards[0], ()):
        return 'Raspberry Pi 5' if boards[0] == b'raspberrypi,5-model-b' else 'Compute Module 5'


def existing_station():
    # A script installation can predate both dpkg and the enrollment record.
    # Match the legacy entry points consumed by debian/provision.py.
    paths = ('usr/local/etc/wsprrypi.ini', 'usr/local/etc/wspr.ini', 'usr/local/etc/wsprrypi-listeners.json',
             'usr/local/etc/wsprrypi-apache-network-policy.conf', 'usr/local/lib/wsprrypi',
             'etc/wsprrypi', 'var/lib/wsprrypi', 'usr/bin/wsprrypi',
             'etc/apache2/sites-enabled/wsprrypi.conf', 'etc/apache2/sites-available/wsprrypi.conf')
    programs = ('wspr', 'wspr_debug', 'wsprrypi', 'wsprrypi_debug', 'wspr-watch.py', 'wspr_watch.py')
    services = ('wspr', 'wsprrypi', 'wsprrypi-web', 'wsprrypi-maintenance', 'wsprrypi-rp1-reconcile',
                'wspr-watch', 'wspr_watch')
    markers = [SYSTEM/path for path in paths]
    markers.extend(SYSTEM/'usr/local/bin'/name for name in programs)
    markers.extend(SYSTEM/folder/(name+'.service') for folder in ('etc/systemd/system', 'usr/lib/systemd/system')
                   for name in services)
    markers.append(SYSTEM/'etc/systemd/system/wsprrypi.service.d/92-rp1-reconcile.conf')
    markers.extend(SYSTEM/folder/name for folder in ('var/www/html', 'var/log', 'etc/logrotate.d')
                   for name in ('wspr', 'wsprrypi', 'WsprryPi'))
    return any(os.path.lexists(path) for path in markers)


def rp1_packages():
    # Track future kernel updates as well as every currently installed ABI.
    kernels = sorted(path.name for path in (SYSTEM/'lib/modules').iterdir()
                     if RP1_KERNEL.fullmatch(path.name) and path.is_dir() and not path.is_symlink())
    require(os.uname().release in kernels, 'Running Raspberry Pi kernel files are missing. Restart after updates and retry.')
    families = sorted({name.rsplit('-', 1)[1] for name in kernels})
    headers = ['linux-headers-'+name for name in kernels]
    headers.extend('linux-headers-rpi-'+family for family in families)
    # Do not enable a foreign architecture or change the station's APT sources.
    if platform_info()[1] == 'armhf' and 'arm64' in output('dpkg', '--print-foreign-architectures').splitlines():
        headers = [name+':arm64' for name in headers]
    return headers + ['dkms', 'make', 'gcc-aarch64-linux-gnu', 'device-tree-compiler']


def prior_package_state():
    for line in output('dpkg-query', '-W', '-f=${Package} ${Status}\\n').splitlines():
        package, selection, error, status = line.split()
        if package in (*PACKAGES, DRIVER):
            require(error == 'ok' and status in ('installed', 'config-files', 'not-installed'),
                    'Finish package recovery before installing WsprryPi.')
            if status != 'not-installed' or selection == 'hold':
                return True
    return any(os.path.lexists(SYSTEM/path) for path in
               ('usr/libexec/rp1-gpclk-dkms', 'var/lib/rp1-gpclk-dkms', 'var/lib/dkms/rp1-gpclk-dkms'))


def install_rp1(options):
    apt = ['apt-get', *options, '-y', '--no-install-recommends', '--no-remove']
    policy = output('apt-cache', *options, 'policy', DRIVER)
    candidate = re.search(r'^\s*Candidate: (3\.[^\s]+)$', policy, re.M)
    require(candidate, 'No compatible RP1 driver available. Check the WsprryPi APT repository.')
    driver = DRIVER+'='+candidate[1]
    prerequisites = rp1_packages()
    # The driver's preinst checks build tools before ordinary Depends are
    # guaranteed configured. Complete that transaction first.
    for packages in (prerequisites, [driver]):
        plan = output(*apt, '--simulate', 'install', *packages)
        for line in plan.splitlines():
            require(not line.startswith(('Remv ', 'Purg ')), 'Unexpected removal in the RP1 plan')
            if line.startswith(('Inst ', 'Conf ')):
                name = line.split()[1].split(':')[0]
                require(name not in PACKAGES and (name != DRIVER or packages == [driver]),
                        'Unexpected station or RP1 change in the APT plan')
        require(not retirement() and not os.path.lexists(CONFIG) and not prior_package_state()
                and not existing_station(), 'Station or driver changed during RP1 setup')
        subprocess.check_call([*apt, 'install', *packages])
    guard = '/usr/libexec/rp1-gpclk-dkms/package_preflight.py'
    require(output('/usr/bin/python3', '-I', guard, 'policy') == 'eligible',
            'The RP1 package is installed but inactive.')
    output('/usr/bin/python3', '-I', guard, 'installed')


def output_plan(board, args, names, transition):
    if not board:
        return
    reason = None
    if args.no_rp1:
        reason = 'Skipped RP1 installation (--no-rp1).'
    elif names or transition or existing_station():
        reason = 'Existing station. RP1 left unchanged.'
    elif (os.environ.get('SYSTEMD_OFFLINE') == '1' or
          os.path.lexists(SYSTEM/'etc/rp1-gpclk-dkms/disable-dkms') or
          os.path.lexists(SYSTEM/'etc/dkms/no-autoinstall')):
        reason = 'Automatic driver setup is disabled.'
    elif platform_info() == ('bookworm', 'armhf') or not RP1_KERNEL.fullmatch(os.uname().release):
        reason = 'RP1 needs a supported 64-bit Pi kernel and OS.'
    elif prior_package_state():
        reason = 'Existing package state. RP1 left unchanged.'
    return board, reason


def announce_output(result):
    board, reason = result
    print_advisory(f'{board} detected.\n' + (reason or 'Installing the RP1 driver for GPIO output.') +
                   '\nThe RP1 driver is optional for an external Si5351 system.\nDetails follow installation.')


def show_output_guide(result):
    if not result:
        return
    board, reason = result
    action = reason or ('RP1 installed. Restart before using GPIO.\n'
                        'After restarting, open Setup > Transmitter and\n'
                        'choose the GPIO pin that matches your wiring.')
    print_advisory(f"""
==============================================
{board} detected - Radio output
{action}

GPIO output requires RP1 GPCLK.
For an external Si5351, the driver is optional
and can stay installed and idle without
affecting the Si5351.

RP1 setup and verification:
https://pidocs.wsprrypi.net/devel/Advanced_Operations/rp1_gpclk.html""")


def install_node(args, names, paths, transition, options):
    subprocess.check_call(['apt-get', *options, '-o', 'APT::Update::Error-Mode=any', 'update'])
    # Request only the top-level package so automatic dependencies stay automatic.
    target = names[-1] if names else ('wsprrypi-core' if args.core_only else 'wsprrypi')
    # The requested package selects the whole station through exact dependencies.
    # Its candidate can differ from core under administrator pinning.
    for line in output('apt-cache', *options, 'policy', target).splitlines():
        if line.strip().startswith('Candidate:'):
            version = line.split()[1]
            require(version != '(none)' and subprocess.call(
                ['dpkg', '--compare-versions', version, 'ge', '4.0.0~rc.2.8-1']) == 0,
                'No hook-free station candidate')
            break
    else:
        raise ValueError('No station candidate')
    result = output_plan(rp1_board(), args, names, transition)
    if result and result[1] is None:
        # Validate the station plan before independent package work, then
        # recompute it against the resulting package set.
        station_plan(options, f'{target}={version}')
        announce_output(result)
        try:
            install_rp1(options)
        except (ValueError, OSError, subprocess.CalledProcessError) as error:
            raise ValueError(f'RP1 setup failed: {error}\nReview the error above before retrying. '
                             'For Si5351 only, you can rerun the installer with --no-rp1.') from error
    with station_install(options, f'{target}={version}') as install:
        if paths or options:
            subprocess.check_call([*install, '--download-only'])
            if names and not transition:
                require(not retirement() and station(False) == names, 'Node changed during enrollment')
                return
            require(station(True) == names, 'Station packages changed during download')
            require(retirement() == paths, 'Station hooks changed during download')
        if result and result[1] is not None:
            announce_output(result)
        for path in paths:
            if path != TOOL:
                path.unlink()
        subprocess.check_call(install)
    if transition:
        for script in INFO.iterdir():
            if script.name.startswith('wsprrypi') and script.suffix in ('.preinst', '.postinst', '.prerm', '.postrm'):
                require(bytes(TOOL) not in script.read_bytes(), f'Legacy helper still required by {script}')
        require(not any(p != TOOL for p in retirement()), 'Station hooks reappeared')
        TOOL.unlink(missing_ok=True)
        for name in ('configured-application.json', 'configured-packages.json', 'removed-services.json',
                     'managed-proxy.json', 'rp1-application-takeover.json'):
            (ROOT/name).unlink(missing_ok=True)
        CONFIG.unlink()
    return result


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument('--repository-only', action='store_true')
    profile.add_argument('--full', action='store_true')
    profile.add_argument('--core-only', '--no-web', action='store_true')
    parser.add_argument('--channel', choices=CHANNELS, action='append')
    parser.add_argument('--no-rp1', action='store_true', help='Skip automatic RP1 installation on a new Pi 5 or CM5 station')
    args = parser.parse_args()
    if args.channel:
        require(len(args.channel) == 1, 'Select one station channel')
        args.channel = args.channel[0]
    require(os.geteuid() == 0 and not os.environ.get('DPKG_FRONTEND_LOCKED'), 'Run under sudo outside APT')
    os.environ.update(LC_ALL='C', DEBIAN_FRONTEND='noninteractive', NEEDRESTART_MODE='l')
    bootstrap(args)


if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['--check-transaction']:
            check_transaction(sys.stdin)
        else:
            main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f'Station bootstrap stopped. {error}')
