# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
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


def enroll(channel):
    suite = output('sh', '-c', '. /etc/os-release; echo "$VERSION_CODENAME"')
    arch = output('dpkg', '--print-architecture')
    require(suite in ('bookworm', 'trixie') and arch in ('arm64', 'armhf'), 'Unsupported station')
    prefix = f'Types: deb\nURIs: {PRODUCTION_REPO}\nSuites: {suite}\nComponents: '
    suffix = f'\nArchitectures: {arch}\nSigned-By: {ARCHIVE_KEY}\n'
    existing = os.path.lexists(SOURCE)
    if existing:
        source = trusted(SOURCE).decode()
        components = source[len(prefix):-len(suffix)]
        require(source.startswith(prefix) and source.endswith(suffix)
                and components.split()[:1] == ['main'] and '\n' not in components,
                'Review existing APT source')
        if channel:
            selected = set(components.split()) & {'main', 'testing', 'development'}
            require(selected == set(CHANNELS[channel].split()),
                    'Existing channel differs. Review the APT source before changing channels.')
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
            stream.write(prefix+CHANNELS[channel or 'testing']+suffix)
        SOURCE.chmod(0o644)


def retirement():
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
    if names and not transition:
        if args.channel:
            require(os.path.lexists(SOURCE), 'Missing station APT source. Review enrollment first.')
            enroll(args.channel)
        print('Already managed by APT. Use APT for updates.')
        return
    enroll(args.channel)
    subprocess.check_call(['apt-get', '-o', 'APT::Update::Error-Mode=any', 'update'])
    # Request only the top-level package so automatic dependencies stay automatic.
    target = names[-1] if names else ('wsprrypi-core' if args.core_only else 'wsprrypi')
    # The requested package selects the whole station through exact dependencies.
    # Its candidate can differ from core under administrator pinning.
    for line in output('apt-cache', 'policy', target).splitlines():
        if line.strip().startswith('Candidate:'):
            version = line.split()[1]
            require(version != '(none)' and subprocess.call(
                ['dpkg', '--compare-versions', version, 'ge', '4.0.0~rc.2.8-1']) == 0,
                'No hook-free station candidate')
            break
    else:
        raise ValueError('No station candidate')
    install = ['apt-get', '-y', '--no-remove', '--no-install-recommends', 'install', f'{target}={version}']
    if paths:
        subprocess.check_call([*install, '--download-only'])
        require(station(True) == names, 'Station packages changed during download')
        require(retirement() == paths, 'Station hooks changed during download')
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


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument('--repository-only', action='store_true')
    profile.add_argument('--full', action='store_true')
    profile.add_argument('--core-only', '--no-web', action='store_true')
    parser.add_argument('--channel', choices=CHANNELS, action='append')
    parser.add_argument('--no-rp1', action='store_true', help='RP1 is independently installed')
    args = parser.parse_args()
    if args.channel:
        require(len(args.channel) == 1, 'Select one station channel')
        args.channel = args.channel[0]
    require(os.geteuid() == 0 and not os.environ.get('DPKG_FRONTEND_LOCKED'), 'Run under sudo outside APT')
    os.environ.update(LC_ALL='C', DEBIAN_FRONTEND='noninteractive', NEEDRESTART_MODE='l')
    bootstrap(args)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f'Station bootstrap stopped. {error}')
