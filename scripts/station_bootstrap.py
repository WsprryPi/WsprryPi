#!/usr/bin/python3
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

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


def enroll():
    suite = output('sh', '-c', '. /etc/os-release; echo "$VERSION_CODENAME"')
    arch = output('dpkg', '--print-architecture')
    require(suite in ('bookworm', 'trixie') and arch in ('arm64', 'armhf'), 'Unsupported station')
    prefix = f'Types: deb\nURIs: {PRODUCTION_REPO}\nSuites: {suite}\nComponents: '
    suffix = f'\nArchitectures: {arch}\nSigned-By: {ARCHIVE_KEY}\n'
    existing = os.path.lexists(SOURCE)
    if existing:
        source = trusted(SOURCE).decode()
        require(source.startswith(prefix) and source.endswith(suffix)
                and source[len(prefix):-len(suffix)].split()[:1] == ['main']
                and '\n' not in source[len(prefix):-len(suffix)], 'Review existing APT source')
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
    require(trusted(ARCHIVE_KEY) and output('dpkg-query', '-W', '-f=${db:Status-Status}', keyring) == 'installed'
            and str(ARCHIVE_KEY) in output('dpkg-query', '-L', keyring).splitlines()
            and not output('dpkg', '--verify', keyring), 'Review installed archive keyring')
    if not existing:
        with SOURCE.open('x') as stream:
            stream.write(prefix+'main testing'+suffix)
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


def bootstrap(args):
    if args.repository_only:
        enroll()
        return
    for name in ('/usr/local/bin/wsprrypi', '/usr/local/bin/wsprrypi_debug',
                 '/usr/local/etc/wsprrypi.ini', '/var/lib/wsprrypi-controller-install'):
        require(not os.path.lexists(name), f'Separate conversion required for {name}')
    paths = retirement()
    installed = output('dpkg-query', '-W', '-f=${Package} ${db:Status-Status}\\n').splitlines()
    names = [p for p in PACKAGES if p+' installed' in installed]
    for line in installed:
        package, status = line.split()
        if package in PACKAGES:
            require(status in ('installed', 'not-installed', 'config-files'), 'Finish dpkg recovery first')
            if status == 'config-files' and paths:
                raise ValueError(f'Review residual {package} configuration before retiring hooks')
    if names and not os.path.lexists(CONFIG):
        print('Already managed by APT. Use APT for updates.')
        return
    require(not set(output('apt-mark', 'showhold').split()).intersection(PACKAGES),
            'Review station package holds first')
    enroll()
    subprocess.check_call(['apt-get', '-o', 'APT::Update::Error-Mode=any', 'update'])
    # Request only the top-level package so automatic dependencies stay automatic.
    target = names[-1] if names else ('wsprrypi-core' if args.no_web else 'wsprrypi')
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
        require(retirement() == paths, 'Station hooks changed during download')
        for path in paths:
            if path != TOOL:
                path.unlink()
    subprocess.check_call(install)
    if os.path.lexists(CONFIG):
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
    parser.add_argument('--repository-only', action='store_true')
    parser.add_argument('--no-web', action='store_true')
    parser.add_argument('--binary-source', choices=('auto', 'release'))
    parser.add_argument('--release-tag')
    parser.add_argument('checkout', type=Path)
    args = parser.parse_args()
    require((args.binary_source == 'release' and args.release_tag == 'v4.0.0-rc.2.7') or
            (args.binary_source != 'release' and not args.release_tag), 'Expected v4.0.0-rc.2.7')
    require(os.geteuid() == 0 and not os.environ.get('DPKG_FRONTEND_LOCKED'), 'Run under sudo outside APT')
    os.environ.update(LC_ALL='C', DEBIAN_FRONTEND='noninteractive', NEEDRESTART_MODE='l')
    bootstrap(args)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f'Station bootstrap stopped. {error}')
