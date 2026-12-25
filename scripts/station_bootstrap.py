#!/usr/bin/python3
# SPDX-License-Identifier: MIT
# RC.2.7 Raspberry Pi station dispatch. Use only through install.sh.
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

RAW = 'https://raw.githubusercontent.com/WsprryPi/WsprryPi/220a9887904e9ce3fb574f76398f6cddf2d0027b/scripts/'
PROVIDER = 'https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/download/v2.0.6/'
ARCHIVE = 'wsprrypi-archive-keyring_1_all.deb'
PINS = {
    'apt_enrollment.py': '00501fe97f68a97a65c797b9b54fd9fa8a8afe047451ea3ea65b77db8bce4329',
    'runtime_reconcile.py': '959d408ed693ea19fda9458515f946906d925d07b6f52b0ad3c41446544cdbf7',
    'route_application.py': 'ac15ccab121137f3eb53ead4d69d6815809ff503034110772b42a3da30bdba1b',
    'apt/rc27-r7.sha256': '3c67d6a855611f4df72da34e7dc60560c9110f074e224ce92d7c7ad0e15eec0a',
}
# Published executable identities by userspace, RC.2.3 through RC.2.6.
BRIDGES = {
    ('bookworm', 'arm64'): (
        '5ffbdd20584778cd628dd8173688b20d0a8ec199eaa3bef1d785265816fe5e99',
        'a6bb80b6b4bba6a7d7402387cf893a29f07f00602a27e3742145553f2415c615',
        '3386577ebaeddf9443f820ff04a4ad8ab165f83176162f2b77f4519b48b46dc0',
        '86c397fe6c9e021077fbd67a1d70b7e8416f06b87fc0d405942aac6f39ff57b6',
    ),
    ('trixie', 'arm64'): (
        '17f2d4c537430fe00f0d4780204d0919f135e66b58079b121b7b608cfe2b8a6a',
        '19d446ec62b5dad99fc19d1728c25e653684959419d65bdb7ff68ba1ed121c72',
        'b9c609059d6f6c48266d0c59d36dd8bed90e66508df213ac5052d11249f02752',
        'd31a8f2d4a9a597194614267f2334e1d56e797ec39781f98d64f428b18254afc',
    ),
    ('bookworm', 'armhf'): (
        '2e2e3601e1b4a4f6f0de7d517826d302156c66abd1e5fe4352c91ffebb76d393',
        'eddee980a2e43df90042d27eb1299a852fc9198eb8bbf099350a04b8e356cb5e',
        'f33e8f4fdef33098d9b5532349aa98e694868399f4b92679852747e8764bfb49',
        '9d1c95a5c3a092ea2affde485f31c35bd44c41ade178078291f3a6861befa134',
    ),
    ('trixie', 'armhf'): (
        'a969dc2bebded1767561419a6c3ced23b658ee9b4f7c2bad7ca21d9074abe6d8',
        'cb702caf0549b9179bd55de906f37c427d8cfe0e0e75663ce5688af5229b4f43',
        '479639525ae5559cb915fd7f4b388dbe1b7e2935bcef86bc9ac6919e974047c7',
        '7cb4e57160605c19ea241c1f59319ef6e998fa8de2d629a297f658e3937ccadc',
    ),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fetch(path, url, digest, local=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if local is not None:
        data = local.read_bytes()
    else:
        data = subprocess.check_output(['curl', '-q', '--proto', '=https', '--proto-redir', '=https',
                                        '-fsSL', '--max-time', '120', url])
    require(hashlib.sha256(data).hexdigest() == digest, f'Unexpected digest for {path.name}')
    path.write_bytes(data)


def prepare(work, local):
    for name, digest in PINS.items():
        fetch(work/name, RAW+name, digest, local/name if local else None)
    spec = importlib.util.spec_from_file_location('apt_enrollment', work/'apt_enrollment.py')
    apt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(apt)
    key = 'apt/'+apt.ARCHIVE_KEY.name
    fetch(work/key, RAW+key, apt.PUBLIC_SHA256, local/key if local else None)
    fetch(work/apt.FIRST_TOOL.name, PROVIDER+apt.FIRST_TOOL.name, apt.FIRST_SHA)
    return apt


def installed(name):
    query = subprocess.run(['dpkg-query', '-W', '-f=${db:Status-Status} ${Version}', name],
                           text=True, capture_output=True)
    if query.returncode == 1 and not query.stdout:
        return None
    require(query.returncode == 0, f'Cannot inspect {name}')
    status, _, version = query.stdout.partition(' ')
    if status in ('not-installed', 'config-files'):
        return None
    require(status == 'installed' and version, f'Finish dpkg recovery for {name} before retrying')
    return version


def predecessor(apt, cell, previous):
    print('Checking script ownership for mandatory APT conversion. Settings will be retained. Services may restart.', flush=True)
    manifest = {}
    for path in (*apt.PREDECESSOR, *apt.COMPANIONS):
        if os.path.lexists(path):
            apt.verify_file(path)
            manifest[str(path)] = apt.file_digest(path)
    require(manifest.get(str(apt.OLD_BINARY)) in BRIDGES[cell],
            'Unrecognized script binary. RC.2.2 requires the pinned v4.0.0-rc.2.3 installer first.')
    require(not previous or previous == manifest, 'Script installation changed since enrollment')
    apt.verify_script_station(manifest)
    services = apt.legacy_services()
    web = apt.UNITS[2] in services and '--no-web' not in services[apt.UNITS[1]]['arguments'].split()
    profile = 'full' if web else 'core'
    apt.verify_takeover_profile(apt.developer_packages(profile), manifest)
    reader = str(apt.RUNTIME/'route_application.py')
    if reader in manifest:
        require(manifest[reader] == PINS['route_application.py'],
                'Restore the reviewed script route reader before conversion')
    worker = str(apt.RUNTIME/'runtime_reconcile.py')
    if worker in manifest:
        require(manifest[worker] == PINS['runtime_reconcile.py'],
                'Update the script reconciliation worker with the reviewed bridge before conversion')
        helper = apt.RUNTIME/'rp1_gpclk_dkms_install.py'
        apt.verify_file(helper)
        require(apt.file_digest(helper) == '5ae30390c7093bd2ddf411e2cd48a81e7fd31640928c6d0f9223d0a86d4939ec',
                'Restore the reviewed RP1 station helper before conversion')
    return manifest, profile


def inspect_station(apt, args, cell):
    exists = os.path.lexists
    require(not any(exists(p) for p in (apt.PENDING, apt.RESUME, apt.DRIVER_DRAFT, apt.REBOOT_NOTICE,
                                       '/var/lib/wsprrypi/rp1-apt-takeover.json')),
            'Finish pending station or RP1 recovery before retrying')
    require(not apt.run('dpkg', '--audit'), 'Resolve outstanding dpkg work before enrollment')
    config = json.loads(apt.contents(apt.CONFIG)) if exists(apt.CONFIG) else {}
    source_missing = not exists(apt.SOURCE)
    if exists(apt.CONFIG):
        require(isinstance(config, dict) and config and config['repo'] == apt.PRODUCTION_REPO and
                config['fingerprint'] == apt.PRODUCTION_PRIMARY and
                (config['suite'], config['arch']) == cell and config['channel'] in apt.CHANNELS,
                'Conflicting enrollment. Review repository ownership and channel first.')
        if source_missing:
            # The enrollment writer makes the source visible last. Only a
            # matching unfinished initial enrollment may recreate it.
            require(str(apt.SOURCE) in config['files'], 'Missing recorded source identity')
            apt.verify_enrollment(dict(config, files={k:v for k,v in config['files'].items()
                                                       if k != str(apt.SOURCE)}))
        else:
            apt.verify_enrollment(config)
    else:
        require(not exists(apt.SOURCE) and not exists(apt.APT) and not exists(apt.DPKG),
                'Unmanaged repository or transaction hooks. Review enrollment first.')
    driver = installed(apt.DRIVER)
    require(not driver or apt.DRIVER_RELEASE.fullmatch(driver),
            'Complete pending recovery and remove RP1 1.x through its original owner first.')
    packages = apt.installed_application()
    retained = apt.removed_services()
    previous = config.get('predecessor')
    manifest = None
    disabled = args.no_rp1 or exists('/etc/rp1-gpclk-dkms/disable-dkms')
    rp1 = config.get('rp1', 'disabled' if disabled else 'auto')
    if exists(apt.OLD_BINARY):
        require(not packages and not retained and not args.repository_only,
                'Script station detected. Use the station bootstrap for mandatory conversion.')
        manifest, profile = predecessor(apt, cell, previous)
        require(not config or (previous == manifest and not apt.takeover_complete(previous)),
                'Conflicting or completed script takeover. Review existing ownership.')
        web = 'preserve'
        if not config:
            rp1 = 'preserve' if driver and not disabled else 'disabled'
        require(not disabled or not exists('/var/lib/rp1-gpclk-dkms/provider-installation.json'),
                'Review managed RP1 ownership before opting out')
        action = 'convert'
    else:
        apt.application_ownership()
        require(not previous or apt.takeover_complete(previous), 'Complete interrupted takeover first')
        if packages or retained:
            require(config and not source_missing, 'Missing APT ownership record. Repair enrollment first.')
            require(not packages or (apt.CORE in packages and len(set(packages.values())) == 1 and
                    ('wsprrypi' not in packages or apt.WEB in packages)), 'Repair partial station first')
            profile = 'full' if apt.WEB in packages or (not packages and apt.WEB in retained) else 'core'
            web = config['web']
            action = 'existing' if packages else 'restore'
        else:
            web = config.get('web', 'disabled' if args.no_web else 'enabled')
            profile = 'core' if web == 'disabled' else 'full'
            apt.check_fresh_station(dict(web=web, rp1=rp1), apt.developer_packages(profile))
            require(not driver or apt.inactive_provider(), 'Existing RP1 provider requires ownership review')
            action = 'fresh'
    require(not args.no_web or profile == 'core', 'Profile conflict. Use the packaged web removal procedure.')
    require(not args.no_rp1 or rp1 == 'disabled', 'Review existing RP1 policy before changing it')
    if args.repository_only and config and not source_missing:
        action = 'enrolled'
    elif args.repository_only:
        action = 'repository'
    elif action != 'existing':
        require(config.get('channel', 'testing') == 'testing',
                'RC.2.7 requires testing. Review the existing subscription before installing.')
        apt.check_joint_holds(apt.developer_packages(profile))
        if installed('picotool') != pico_version(cell[0]):
            apt.check_joint_holds(['picotool'])
        if driver != '2.0.6-1':
            apt.check_joint_holds([apt.DRIVER])
    return action, profile, web, rp1, manifest, config


def pico_version(suite):
    return '2.3.1-1+wsprrypi' + ('12' if suite == 'bookworm' else '13') + 'u1'


def reviewed(work):
    return {Path(name).name: sha for sha, name in
            (line.split() for line in (work/'apt/rc27-r7.sha256').read_text().splitlines())}


def verify_candidates(apt, config, profile, work):
    suite, arch = config['suite'], config['arch']
    version = f'4.0.0~rc.2.7-1+{suite}.7'
    pico = pico_version(suite)
    versions = dict.fromkeys(apt.developer_packages(profile), version)
    versions.update({apt.DRIVER: '2.0.6-1', 'picotool': pico})
    pins = reviewed(work)
    targets = {}
    for name, expected in versions.items():
        cpu = arch if name in (apt.CORE, 'picotool') else 'all'
        digest = pins[f'{name}_{expected}_{cpu}.deb']
        policy = apt.run('apt-cache', 'policy', name)
        require(re.findall(r'^\s*Candidate: (\S+)', policy, re.M) == [expected],
                f'Expected {name} {expected}. Check the signed testing indexes, pins and holds.')
        listing = apt.run('apt-cache', 'show', name+'='+expected)
        require(set(re.findall(r'^SHA256: (\S+)', listing, re.M)) == {digest},
                f'Conflicting package bytes for {name}')
        targets[name] = dict(version=expected, arch=cpu, sha=digest)
    apt.authenticate(targets, config)
    return versions


def preflight_index(apt, work, cell):
    # Reject the old public snapshot before installing a keyring or activating
    # any hooks. APT validates the signature and expiry with isolated lists.
    suite, arch = cell
    key = work/'apt'/apt.ARCHIVE_KEY.name
    if os.path.lexists(apt.ARCHIVE_KEY):
        apt.verify_file(apt.ARCHIVE_KEY)
        key = apt.ARCHIVE_KEY
    # Let APT's sandbox traverse to the public key and partial lists.
    work.chmod(0o711)
    (work/'apt').chmod(0o711)
    if key.parent == work/'apt':
        key.chmod(0o644)
    source = work/'review.list'
    source.write_text(f'deb [arch={arch} signed-by={key}] {apt.PRODUCTION_REPO} {suite} main testing\n')
    lists = work/'lists'
    (lists/'partial').mkdir(parents=True)
    lists.chmod(0o755)
    opts = ['-o', f'Dir::Etc::sourcelist={source}', '-o', 'Dir::Etc::sourceparts=-',
            '-o', f'Dir::State::lists={lists}', '-o', 'Dir::State::status=/dev/null',
            '-o', 'Dir::Cache::pkgcache=', '-o', 'Dir::Cache::srcpkgcache=']
    run_apt(*opts, '-o', 'APT::Update::Error-Mode=any', 'update')
    index = apt.run('apt-cache', *opts, 'show', apt.CORE)
    name = f'wsprrypi-core_4.0.0~rc.2.7-1+{suite}.7_{arch}.deb'
    require(set(re.findall(r'^SHA256: (\S+)', index, re.M)) == {reviewed(work)[name]},
            'Signed testing repository does not yet contain revision 7. Enrollment stopped.')


def run_apt(*args):
    subprocess.run(['apt-get', *args], stdin=subprocess.DEVNULL, check=True)


def migrate(apt, profile, versions):
    target = 'wsprrypi' if profile == 'full' else apt.CORE
    # Joint handback admits only protected archives. Resolve other dependencies
    # before asking the existing transaction guard to take custody.
    options = ['--no-install-recommends', '--no-remove', 'install']
    requested = [target+'='+versions[target], apt.DRIVER+'='+versions[apt.DRIVER],
                 'picotool='+versions['picotool']]
    plan = apt.run('apt-get', '-s', *options, *requested)
    dependencies = []
    for line in plan.splitlines():
        if line.startswith('Inst '):
            name = line.split()[1]
            require(re.fullmatch(r'[a-z0-9][a-z0-9+.-]*(?::[a-z0-9]+)?', name), 'Unknown APT plan')
            if name.split(':')[0] not in apt.NAMES:
                dependencies.append(name)
    if dependencies:
        preview = apt.run('apt-get', '-s', *options, *dependencies)
        require(not any(line.split()[1].split(':')[0] in apt.NAMES
                        for line in preview.splitlines() if line.startswith('Inst ')),
                'Cannot isolate migration prerequisites')
        run_apt('-y', *options, *dependencies)
    run_apt('-y', *options, *requested)


def bootstrap(apt, args, work):
    cell = apt.platform()
    action, profile, web, rp1, manifest, existing = inspect_station(apt, args, cell)
    channel = existing.get('channel', 'testing')
    if action == 'enrolled':
        print(f'Already enrolled ({channel}). No station changes.')
        return
    if action == 'existing':
        print(f'Already managed by APT ({profile}, {channel}). Keeping settings and holds. Use APT for updates.')
        return
    if action == 'repository':
        print(f'Enroll repository only ({channel}). No station installation or conversion.', flush=True)
    else:
        verb = {'fresh': 'Install', 'convert': 'Convert the script installation to', 'restore': 'Restore'}[action]
        print(f'{verb} APT ({channel}, {profile}). Settings are retained. Services may restart.', flush=True)
    archive = work/ARCHIVE
    fetch(archive, apt.PRODUCTION_REPO+'/pool/apt-20261222.1/'+ARCHIVE, apt.BOOTSTRAP_SHA256)
    preflight_index(apt, work, cell)
    if apt.missing_provider_packages(['gpg']):
        run_apt('-o', 'APT::Update::Error-Mode=any', 'update')
        run_apt('-y', '--no-remove', 'install', 'gpg')
    # Do not let a concurrent subscription or profile change become a channel switch.
    current = json.loads(apt.contents(apt.CONFIG)) if os.path.lexists(apt.CONFIG) else {}
    require(current == existing, 'Station enrollment changed. Review it and retry.')
    apt.enrollment(apt.PRODUCTION_REPO, None, None, web=web, rp1=rp1,
                   predecessor=manifest, archive=archive, channel=None if existing else channel)
    config = json.loads(apt.contents(apt.CONFIG))
    apt.verify_enrollment(config)
    require((config['channel'], config['web'], config['rp1'], config.get('predecessor')) ==
            (channel, web, rp1, manifest or existing.get('predecessor')), 'Enrollment changed during bootstrap')
    run_apt('-o', 'APT::Update::Error-Mode=any', 'update')
    if action == 'repository':
        return
    versions = verify_candidates(apt, config, profile, work)
    if action == 'fresh':
        # APT may retain a different already-installed version satisfying the
        # dependency bounds. Confirm the actual plan before first admission.
        target = 'wsprrypi' if profile == 'full' else apt.CORE
        plan = apt.run('apt-get', '-s', '--no-remove', 'install', target)
        for name in (apt.DRIVER, 'picotool'):
            if installed(name) != versions[name]:
                require(re.search(r'^Inst '+re.escape(name)+r'(?::\S+)? (?:\[[^]]+\] )?\('+
                                  re.escape(versions[name])+r' ', plan, re.M),
                        f'APT would retain an incompatible {name}. Review the installed package first.')
        apt.fresh_install(profile)
    elif action == 'convert':
        migrate(apt, profile, versions)
        require(apt.takeover_complete(manifest), 'Finish station takeover recovery')
    else:
        target = 'wsprrypi' if profile == 'full' else apt.CORE
        run_apt('-y', '--no-remove', 'install', target+'='+versions[target],
                apt.DRIVER+'='+versions[apt.DRIVER], 'picotool='+versions['picotool'])
    require(apt.installed_application() == {p: versions[p] for p in apt.developer_packages(profile)}
            and all(installed(p) == versions[p] for p in (apt.DRIVER, 'picotool')),
            'Installed packages differ from RC.2.7 revision 7. Inspect APT recovery.')
    require(not apt.PENDING.exists() and not apt.RESUME.exists(), 'Station recovery is still pending')
    print('APT installation complete. Use APT for future updates.')


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--repository-only', action='store_true')
    parser.add_argument('--no-web', action='store_true')
    parser.add_argument('--no-rp1', action='store_true')
    parser.add_argument('--binary-source', choices=('auto', 'release'))
    parser.add_argument('--release-tag')
    parser.add_argument('checkout', type=Path)
    args = parser.parse_args()
    require((args.binary_source == 'release' and args.release_tag == 'v4.0.0-rc.2.7') or
            (args.binary_source != 'release' and not args.release_tag), 'Expected v4.0.0-rc.2.7')
    require(os.geteuid() == 0 and not os.environ.get('DPKG_FRONTEND_LOCKED'), 'Run under sudo outside APT')
    require(os.environ.get('INSTALL_RP1_GPCLK_DKMS', 'auto') in ('auto', 'false'),
            'Forced driver replacement is unsupported')
    args.no_rp1 |= os.environ.get('INSTALL_RP1_GPCLK_DKMS') == 'false'
    os.environ.update(LC_ALL='C', DEBIAN_FRONTEND='noninteractive', NEEDRESTART_MODE='l')
    with tempfile.TemporaryDirectory(prefix='wsprrypi-rc-', dir='/var/tmp') as directory:
        work = Path(directory)
        local = None if str(args.checkout) == '-' else args.checkout
        bootstrap(prepare(work, local), args, work)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f'Station bootstrap stopped. {error}')
