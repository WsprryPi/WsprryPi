#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Raspberry Pi OS enrollment and package transaction guard. Runs outside package payloads."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import shutil
import subprocess
import sys
import tempfile
import time
import syslog
import uuid
from urllib.parse import urlsplit

ROOT = Path('/var/lib/wsprrypi-apt')
PENDING = ROOT/'transaction.json'
RESUME = ROOT/'handback'
RETIRED = ROOT/'finished-handback'
IDLE_ENV = RESUME/'startup.env'
SKIP_MAINTENANCE = RESUME/'maintenance-inactive'
RESUME_RECORD = RESUME/'transaction.json'
DRIVER = 'rp1-gpclk-dkms'
DRIVER_REPOSITORY = 'WsprryPi/RP1-GPCLK-DKMS'
DRIVER_RELEASE = re.compile(r'((?:[2-9]|[1-9][0-9]+)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))-[0-9]+')
REBOOT_NOTICE = Path('/var/lib/wsprrypi-apt-status/reboot')
REBOOT_MARKER = Path('/run/reboot-required')
REBOOT_PACKAGES = Path('/run/reboot-required.pkgs')
REBOOT_UNIT = 'wsprrypi-apt-recovery.service'
DRIVER_DRAFT = ROOT/'driver-preparation.json'
COORDINATOR = Path('/usr/local/lib/wsprrypi-apt/rp1_coordinator.py')
RUNTIME = Path('/usr/local/lib/wsprrypi')
CONFIG = ROOT/'enrollment.json'
TOOL = Path('/usr/local/lib/wsprrypi-apt/enrollment.py')
FIRST_TOOL = TOOL.with_name('apt_first_install.py')
FIRST_SHA = '86e90246c113de244e932e7d494fe3fa320f4ae4ade0ef1af5fc0807c1f19786'
KEY = Path('/etc/apt/keyrings/wsprrypi.gpg')
SOURCE = Path('/etc/apt/sources.list.d/wsprrypi.sources')
APT = Path('/etc/apt/apt.conf.d/92wsprrypi-admission')
DPKG = Path('/etc/dpkg/dpkg.cfg.d/92wsprrypi-admission')
UNITS = ('wsprrypi-maintenance.service', 'wsprrypi.service', 'wsprrypi-web.service')
OLD_BINARY = Path('/usr/local/bin/wsprrypi')
OLD_UNITS = Path('/etc/systemd/system')
VENDOR = Path('/usr/lib/systemd/system')
PREDECESSOR = (OLD_BINARY, *(OLD_UNITS/unit for unit in UNITS))
CORE = 'wsprrypi-core'
WEB = 'wsprrypi-web'
NAMES = {'wsprrypi', CORE, WEB, DRIVER}
MAINT = Path('/var/lib/wsprrypi-maintenance')


def need(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def json_bytes(value):
    return (json.dumps(value, sort_keys=True) + '\n').encode()


def file_digest(path, algorithm='sha256'):
    digest = hashlib.new(algorithm)
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(128 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def safe_parent(path):
    for parent in reversed(path.parents):
        if not os.path.lexists(parent):
            parent.mkdir(mode=0o700 if parent == ROOT else 0o755, exist_ok=True)
            sync(parent.parent)
        st = parent.lstat()
        need(stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022, f'unsafe directory {parent}')


def verify_file(path):
    safe_parent(path)
    st = path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and st.st_nlink == 1 and not st.st_mode & 0o022,
         f'unsafe file {path}')


def contents(path):
    verify_file(path)
    return path.read_bytes()


def write(path, data, mode=0o600):
    safe_parent(path)
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        sync(path.parent)
    finally:
        Path(temp).unlink(missing_ok=True)


@contextlib.contextmanager
def lock():
    safe_parent(ROOT/'lock')
    with contextlib.ExitStack() as stack:
        fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        stack.callback(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield


def offline_image():
    if os.environ.get('SYSTEMD_OFFLINE') != '1':
        return False
    need(not Path('/run/systemd/system').exists(), 'offline image must not have a running system manager')
    need(Path('/etc/rpi-issue').is_file() and not os.path.lexists('/var/lib/wsprrypi-controller-install'),
         'Raspberry Pi OS station image required')
    return True


def service_permitted(unit, action):
    policy = '/usr/sbin/policy-rc.d'
    if not os.access(policy, os.X_OK):
        return True
    code = subprocess.run([policy, unit, action], timeout=15).returncode
    need(code in (0, 100, 101, 104), f'cannot establish service policy for {unit}')
    return code != 101


def platform():
    if offline_image():
        return suite_arch()
    model = Path('/proc/device-tree/model').read_bytes().rstrip(b'\0')
    need(model.startswith(b'Raspberry Pi') and Path('/etc/rpi-issue').is_file()
         and not os.path.lexists('/var/lib/wsprrypi-controller-install'), 'Raspberry Pi OS station required')
    return suite_arch()


def suite_arch():
    release = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    suite = release.get('VERSION_CODENAME', '').strip('"')
    arch = run('dpkg', '--print-architecture')
    need(suite in ('trixie','bookworm') and arch in ('arm64','armhf'), 'unsupported suite or architecture')
    return suite, arch


def verify_application_member(path, checksums, package='wsprrypi'):
    verify_file(path)
    owner = run('dpkg-query','-S',path)
    need(owner in (f'{package}: {path}', f'{package}:{run("dpkg","--print-architecture")}: {path}'),
         f'package ownership unresolved for {path}')
    expected = [line.split()[0] for line in checksums.splitlines()
                if line.split(maxsplit=1)[-1] == str(path).lstrip('/')]
    need(expected == [file_digest(path, 'md5')], f'installed file differs from its package: {path}')


def application_ownership():
    # Script-managed prerelease installations have a separate one-time handoff.
    # Ordinary enrollment may claim only fresh paths or the application package.
    def installed(package):
        result = subprocess.run(['dpkg-query','-W','-f=${db:Status-Status}',package],
                                capture_output=True, text=True)
        need(result.returncode in (0,1), 'cannot inspect application package status')
        need(result.stdout in ('','installed','config-files','not-installed'), 'partial application installation')
        return result.stdout == 'installed'

    split = installed(CORE)
    packages = {CORE if split else 'wsprrypi': [Path('/usr/bin/wsprrypi'), VENDOR/UNITS[0], VENDOR/UNITS[1]]}
    if split:
        packages[CORE] += [Path('/usr/lib/wsprrypi')/name for name in
                           ('route_application.py', 'runtime_reconcile.py', 'history_install.py', 'provision.py',
                            'application_state_install.py', 'picotool_install.py', 'precompiled_binary.py')]
        packages[WEB] = [VENDOR/UNITS[2]]
    else:
        packages['wsprrypi'].append(VENDOR/UNITS[2])
    for path in (OLD_BINARY, OLD_BINARY.with_name('wsprrypi_debug')):
        need(not os.path.lexists(path), f'unresolved script installation: {path}')
    for package, paths in packages.items():
        present = installed(package)
        checksums = run('dpkg-query','--control-show',package,'md5sums') if present else ''
        for path in paths:
            if present or os.path.lexists(path):
                verify_application_member(path, checksums, package)
    if split:
        subprocess.run(['/usr/bin/python3','-EsB','/usr/lib/wsprrypi/provision.py','check'], check=True)
    if split or installed('wsprrypi'):
        need(os.access('/usr/bin/wsprrypi', os.X_OK), 'installed station binary is not executable')


def check_fresh_station(config, targets):
    # Enrollment guides initial admission only. Never replay it on an upgrade.
    need(config.get('web') == ('enabled' if WEB in targets else 'disabled'),
         'package profile differs from initial web selection')
    need(config.get('rp1') in ('auto','disabled'), 'initial provider policy required')
    config_dir = Path('/etc/wsprrypi')
    if os.path.lexists(config_dir):
        st = config_dir.lstat()
        need(stat.S_ISDIR(st.st_mode) and not st.st_uid and not st.st_mode & 0o022, 'unsafe installation preferences')
        for entry in config_dir.iterdir():
            verify_file(entry)
    for unit in UNITS:
        fragment = OLD_UNITS/unit
        need(not os.path.lexists(fragment) or (fragment.is_symlink() and os.readlink(fragment) == '/dev/null'),
             f'foreign service ownership: {fragment}')
    for path in ('/var/lib/wsprrypi/application-state', '/var/lib/wsprrypi/hardware-setup.json',
                 '/var/lib/wsprrypi/listeners.json', '/usr/lib/wsprrypi/provision.py', '/usr/local/etc/wsprrypi.ini',
                 '/etc/systemd/system/wsprrypi.service.d/60-history-observation.conf',
                 '/etc/systemd/system/wsprrypi.service.d/50-web.conf',
                 '/etc/wsprrypi/apache-proxy.conf', '/etc/apache2/conf-available/wsprrypi.conf',
                 '/usr/lib/wsprrypi/route_application.py', '/usr/lib/wsprrypi/runtime_reconcile.py'):
        need(not os.path.lexists(path), f'existing station requires ownership review: {path}')


def validate_application_set(targets):
    versions = {item['version'] for name, item in targets.items() if name != DRIVER}
    need(len(versions) <= 1, 'mismatched application package versions')
    if CORE in targets:
        need(targets[CORE]['arch'] == run('dpkg','--print-architecture'), 'incorrect station architecture')
    if 'wsprrypi' in targets and (CORE in targets or WEB in targets):
        need(targets['wsprrypi']['arch'] == 'all', 'incorrect metapackage architecture')
    if WEB in targets:
        need(targets[WEB]['arch'] == 'all', 'incorrect web architecture')


def rp1_selection(*, completed=False):
    station = Path('/var/lib/wsprrypi')
    ticket = json.loads(contents(Path('/var/lib/rp1-gpclk-dkms/apt-handoff.json')))
    receipt = json.loads(contents(Path('/var/lib/rp1-gpclk-dkms/provider-installation.json')))
    runtime = json.dumps(receipt.pop('runtime'),sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
    need(ticket.get('successor') == receipt and ticket.get('runtimeSha256') == hashlib.sha256(runtime).hexdigest()
         and run('dpkg-query','-W','-f=${Status} ${Version}','rp1-gpclk-dkms') ==
         'install ok installed ' + receipt['manifest']['debianVersion'], 'released provider identity changed')
    pending, returned = station/'rp1-apt-takeover.json', station/'rp1-apt-handback.json'
    intent = json.loads(contents(station/'rp1-apt-package-complete.json'))
    need(ticket['phase'] == 'complete' and intent == {'state':ticket['state'], 'digest':ticket['plan']}
         and json.loads(contents(returned if completed else pending)) == 'selection'
         and not os.path.lexists(pending if completed else returned), 'RP1 package handback evidence differs')


def installer_driver_version(record):
    # The installed application may predate this enrollment helper.
    need(isinstance(record, dict) and record.get('client') == 'WsprryPi/WsprryPi'
         and record.get('repository') == DRIVER_REPOSITORY and record.get('owner') == 'RP1-GPCLK-DKMS'
         and record.get('channel') == 'release', 'foreign installer provider')
    manifest = record['manifest']
    version = manifest['debianVersion']
    match = DRIVER_RELEASE.fullmatch(version)
    need(match and manifest.get('repository') == DRIVER_REPOSITORY and match[1] == manifest.get('productVersion')
         and manifest.get('releaseTag') == record.get('tag') == 'v'+match[1]
         and manifest.get('sourceCommit') == record.get('sourceCommit')
         and re.fullmatch('[0-9a-f]{40}', str(record.get('sourceCommit'))),
         'unsupported installer provider release')
    return version


# The public installer omits the RP1 startup worker on pre-RP1 boards.
# Enroll the read-only state probe separately, never as a service or driver.
STATE_READER = TOOL.with_name('station_reader.py')


def incoming_inactive_preflight(config, targets, lines, stack):
    # Called only after the archive hashes and dependencies were authenticated.
    # A script station without RP1 has no installed worker to query. Check the
    # incoming provider itself in a private directory, never a PATH fallback.
    legacy = config.get('predecessor')
    if not (legacy and 'channel' in config and config['rp1'] == 'disabled'
            and CORE in targets and DRIVER in targets and not takeover_complete(legacy)
            and str(RUNTIME/'runtime_reconcile.py') not in legacy):
        return None
    need(len(lines) == len(targets) and not os.path.lexists('/var/lib/rp1-gpclk-dkms/provider-installation.json')
         and not os.path.lexists('/usr/libexec/rp1-gpclk-dkms/package_preflight.py'),
         'expected isolated first provider installation')
    state = run('dpkg-query','-W','-f=${Package}\n').splitlines()
    need(DRIVER not in state, 'existing provider requires review')
    work = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=ROOT)))
    return incoming_provider_policy(work, targets, lines)


def incoming_provider_policy(work, targets, lines):
    archive = work/'provider.deb'
    expected = targets[DRIVER]['sha']
    paths = [Path(line.rstrip('\n')) for line in lines]
    matches = [path for path in paths if file_digest(path) == expected]
    need(len(matches) == 1, 'missing reviewed provider')
    shutil.copyfile(matches[0], archive)
    need(file_digest(archive) == expected, 'provider archive changed')
    subprocess.run(['dpkg-deb','-x',archive,work/'unpacked'],check=True)
    return work/'unpacked/usr/libexec/rp1-gpclk-dkms/package_preflight.py'


def legacy_board_state(policy, incoming=None):
    compatible = Path('/proc/device-tree/compatible').read_bytes().split(b'\0')
    need(compatible[-2:-1] in ([b'brcm,bcm2835'], [b'brcm,bcm2836'], [b'brcm,bcm2837'], [b'brcm,bcm2711'])
         and not any(b'2712' in value for value in compatible), 'expected pre-RP1 board')
    if incoming is None:
        need(policy in ('auto', 'disabled') and inactive_provider(), 'expected inactive RP1 provider')
    else:
        verify_file(incoming)
        need(policy == 'disabled' and run('/usr/bin/python3','-I',incoming,'policy') == 'inactive',
             'incoming provider is not inactive')
    need(not any(os.path.lexists(path) for path in (
        Path('/etc/rp1-gpclk-dkms/runtime-controller.json'),
        Path('/var/lib/rp1-gpclk-dkms/apt-handoff.json'),
        Path('/var/lib/wsprrypi/rp1-runtime-reconcile.json'),
        RUNTIME/'rp1_gpclk_dkms_install.py', RUNTIME/'runtime_reconcile.py', RUNTIME/'route_application.py'))
        and not any(Path('/var/lib/wsprrypi').glob('rp1-apt-*.json')), 'unexpected RP1 state')
    enrolled = json.loads(contents(CONFIG))
    need(enrolled['files'].get(str(STATE_READER)) == hashlib.sha256(contents(STATE_READER)).hexdigest(),
         'unverified station reader')
    reader = STATE_READER
    if not os.path.lexists(OLD_BINARY):
        # After unpack only the core-owned helper knows the split package owner.
        reader = Path('/usr/lib/wsprrypi/route_application.py')
        verify_application_member(reader, run('dpkg-query','--control-show',CORE,'md5sums'), CORE)
    state = runpy.run_path(str(reader))['state']()
    need(state['transmit'] is False and state['backend'] in ('gpio','si5351'),
         'pre-RP1 takeover requires disabled scheduling and compatible output')
    return dict(legacy_board=True, policy=policy, settings=state)


def installer_provider_state(policy, *, scheduled=False):
    # Application-first migration must not manufacture a provider handback.
    # Recheck the same idle station under the route lock before and after dpkg.
    coordinator, system = driver_runtime()
    need(not any(os.path.lexists(path) for path in (
        coordinator.HOLD, coordinator.HANDED_BACK, coordinator.PACKAGE_INTENT,
        coordinator.PACKAGE_COMPLETE, coordinator.PACKAGE_ATTEMPT, coordinator.PACKAGE_SEEN,
        coordinator.PACKAGE_APPLIED, Path('/var/lib/rp1-gpclk-dkms/apt-handoff.json'))),
        'incomplete provider handoff')
    config = system.configuration()
    need(config['transmit'] is scheduled, 'application-first migration requires matching scheduling intent')
    record = system.ownership()
    if record is None:
        # Automatic inactivity is a provider decision, never inferred from
        # a missing receipt. Require the installed policy on both observations.
        inactive = policy == 'disabled' or (policy == 'auto' and inactive_provider())
        need(not scheduled and inactive and not os.path.lexists(coordinator.BINDING)
             and not os.path.lexists(coordinator.OWNERSHIP), 'unverified installer provider')
        return dict(settings=config, policy=policy)
    version = installer_driver_version(record)
    need(run('dpkg-query','-W','-f=${Status} ${Version}',DRIVER) == 'install ok installed ' + version,
         'installed provider differs from the reviewed receipt')
    requested = config['route']
    args = ['--requested-route', requested, '--configured-route', requested, '--persisted-route', requested]
    observation = coordinator.bound_inspection(system, record, args if config['backend'] == 'rp1-gpclk' else ())
    route = observation['routes']['active']
    if route is None:
        need(not scheduled, "enabled schedule lacks a selected route")
        coordinator.require_neutral(system, record)
    else:
        safety = observation['safety']
        need(policy in ('preserve','auto') and config['backend'] == 'rp1-gpclk' and
             route in ('gpio4','gpio20') and route == requested and
             all(observation['routes'][key] == route for key in ('requested','configured','persisted')) and
             observation['result'] == 'exact_ready' and safety['operationalReady'] is True and
             safety['owner'] is False and safety['lease'] is False and
             all(safety[key] == 'quiescent' for key in ('gpio','clock','dma')) and
             observation['manager']['query']['state']['outputEnabled'] is False,
             'installer output does not match idle station')
    return dict(settings=config, policy=policy, route=route, receipt=file_digest(coordinator.OWNERSHIP),
                binding=file_digest(coordinator.BINDING))


def confirm_selection_under_lock(tx, incoming=None):
    # PENDING already denies new switches. Wait for any previously admitted
    # selection using the same lock as the confirmed operator worker.
    fd = os.open('/run/lock/wsprrypi-rp1-reconcile.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        need(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600
             and info.st_nlink == 1, 'unsafe RP1 reconciliation lock')
        fcntl.flock(fd, fcntl.LOCK_EX)
        if 'installer_provider' in tx:
            previous = tx['installer_provider']
            if previous.get('legacy_board') is True:
                need(legacy_board_state(previous['policy'], incoming) == previous, 'pre-RP1 station changed')
                return
            scheduled = tx.get('applicationMigration') is True
            need(installer_provider_state(previous['policy'], scheduled=scheduled) == previous, 'installer provider changed')
            if scheduled and tx['phase'] == 'checking':
                coordinator, system = driver_runtime()
                need(coordinator.capture_driver_intent(system, previous['settings']) == tx['station'],
                     'scheduler changed during admission')
            return
        route = tx.get('completed_route')
        rp1_selection(completed=route is not None)
        helper = station_runtime()/'runtime_reconcile.py'
        verify_file(helper)
        if route is not None:
            # The script predecessor need not expose a new CLI command.
            coordinator, system = driver_runtime()
            coordinator.verify_completed_route(system, route)
            return
        need(run('/usr/bin/python3','-EsB',str(helper),'verify-takeover-selection') == 'neutral',
             'station did not confirm neutral RP1 hardware')
    finally:
        os.close(fd)


def verify_predecessor(manifest):
    completed = os.path.lexists('/var/lib/wsprrypi/rp1-apt-handback.json')
    rp1_selection(completed=completed)
    verify_script_station(manifest)
    if completed:
        coordinator, system = driver_runtime()
        with system.lock(wait=True):
            route = system.configuration()['route']
            coordinator.verify_completed_route(system, route)
            return route
    return None


# Only reviewed, fixed installer outputs are eligible for retirement.
SCRIPT_LOG = (OLD_UNITS/'wsprrypi-log.service', Path('/usr/local/bin/wsprrypi-log'))
COMPANIONS = (*SCRIPT_LOG, RUNTIME/'route_application.py', RUNTIME/'runtime_reconcile.py',
              OLD_UNITS/'wsprrypi.service.d/92-rp1-reconcile.conf',
              OLD_UNITS/'wsprrypi-rp1-reconcile.service', OLD_UNITS/'wsprrypi.service.d/50-web.conf')


def predecessor_files(manifest):
    allowed = (*PREDECESSOR, *COMPANIONS)
    need(isinstance(manifest,dict) and {str(p) for p in PREDECESSOR[:-1]} <= set(manifest)
         <= {str(p) for p in allowed}, 'expected reviewed installer binary and service identities')
    need((str(SCRIPT_LOG[0]) in manifest) == (str(SCRIPT_LOG[1]) in manifest),
         'review both logging unit and executable')
    return tuple(p for p in allowed if str(p) in manifest)


def verify_dormant_logging(manifest):
    unit, _ = SCRIPT_LOG
    if str(unit) not in manifest:
        return
    properties = dict(line.split('=', 1) for line in run(
        'systemctl', 'show', unit.name, '--property=FragmentPath,ActiveState,UnitFileState,DropInPaths'
    ).splitlines())
    # A retry may have moved the unit already, before daemon-reload.
    need(properties.get('ActiveState') == 'inactive' and not properties.get('DropInPaths')
         and not os.path.lexists(OLD_UNITS/'multi-user.target.wants'/unit.name)
         and ((properties.get('FragmentPath') == str(unit) and properties.get('UnitFileState') == 'disabled')
              or (not properties.get('FragmentPath') and os.path.lexists(retained(unit)))),
         'script logging requires a reviewed disabled, inactive service without overrides')


def verify_script_station(manifest):
    reviewed = predecessor_files(manifest)
    verify_dormant_logging(manifest)
    for path in (*PREDECESSOR, *COMPANIONS):
        if path not in reviewed:
            need(not os.path.lexists(path) and not os.path.lexists(retained(path)),
                 f'unreviewed installer object: {path}')
            continue
        verify_file(path)
        need(file_digest(path) == manifest[str(path)] and not os.path.lexists(retained(path)),
             f'unrecognized installer file or interrupted retirement: {path}')
        result = subprocess.run(['dpkg-query','-S',path], capture_output=True)
        need(result.returncode == 1, f'predecessor already owned by a package: {path}')
    need(not any(os.path.lexists(p) for p in (Path('/usr/bin/wsprrypi'), OLD_BINARY.with_name('wsprrypi_debug'),
             *(VENDOR/unit for unit in UNITS))), 'conflicting station software already present')


def retained(path):
    return path.with_name(path.name + '.apt-predecessor')


def takeover_complete(manifest):
    receipt = ROOT/'rp1-application-takeover.json'
    if not os.path.lexists(receipt):
        return False
    need(contents(receipt) == json_bytes(manifest), 'completed takeover identity differs')
    return True


def service_arguments(unit, executable):
    value = run('systemctl','show',unit,'--property=ExecStart','--value')
    commands = re.findall(r'(?:^|\{ )path=([^ ;]+) ; argv\[\]=(.+?) ;', value)
    prefix = str(executable) + ' '
    need(len(commands) == 1 and commands[0][0] == str(executable) and commands[0][1].startswith(prefix),
         f'unrecognized service command: {unit}')
    return commands[0][1][len(prefix):]


def verify_running_image(unit, executable, *, starting=False):
    # Type=simple can acknowledge start after fork, before exec. During
    # handback, keep the fence until the main process has the reviewed image.
    deadline = time.monotonic() + 10
    while True:
        pid = run('systemctl','show',unit,'--property=MainPID','--value')
        if pid.isascii() and pid.isdecimal() and int(pid) > 1:
            try:
                if os.path.samefile(Path('/proc')/pid/'exe', executable):
                    return
            except FileNotFoundError:
                pass
        need(starting and time.monotonic() < deadline,
             f'running service image differs from reviewed executable: {unit}')
        time.sleep(0.1)


OBSERVATION = OLD_UNITS/'wsprrypi.service.d/60-history-observation.conf'
ACTIVATION = Path('/etc/wsprry-history/backend-activation.json')
HISTORY_LOCK = Path('/run/wsprry-history-install.lock')
HISTORY_RUNTIME = Path('/opt/wsprry-history')


@contextlib.contextmanager
def observation_lock():
    # Serialize with both the station installer and the Setup forwarding control.
    if not any(os.path.lexists(path) for path in (OBSERVATION, ACTIVATION, HISTORY_LOCK)):
        yield
        return
    # /run is empty after reboot, even when the receipt is persistent.
    fd = os.open(HISTORY_LOCK, os.O_CREAT | os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644)
    try:
        st = os.fstat(fd)
        need(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and st.st_nlink == 1 and not st.st_mode & 0o022,
             'unsafe Insights installation lock')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def observation_install():
    for name in ('station-pending.json', 'station-pending.hold'):
        need(not os.path.lexists(ACTIVATION.with_name(name)), 'finish Insights station recovery first')
    raw = contents(ACTIVATION.with_name('station-install.json'))
    meta = json.loads(raw)
    need(isinstance(meta, dict) and meta.get('role') == 'station' and isinstance(meta.get('units'), dict)
         and isinstance(meta.get('commit'), str) and re.fullmatch('[0-9a-f]{40}', meta['commit']), 'invalid Insights station receipt')
    release = HISTORY_RUNTIME.with_name('wsprry-history-releases') / ('station-'+meta['commit'])
    need(HISTORY_RUNTIME.resolve(strict=True) == release and contents(release/'.complete') == meta['commit'].encode(),
         'Insights runtime differs from station receipt')
    return hashlib.sha256(raw).hexdigest()


def observation_owner(arguments):
    # Only the stock installer command with our exact activation receipt can
    # migrate. Never rewrite an administrator's service or Insights policy.
    if not os.path.lexists(OBSERVATION):
        need('--history-observation' not in arguments, 'unmanaged observation command')
        return None
    identity = observation_install()
    base = '-J --state-directory /var/lib/wsprrypi/application-state'
    need(arguments in (base+' --history-observation', base+' --no-web --history-observation'),
         'unrecognized observation arguments')
    command = str(OLD_BINARY)+' '+arguments
    drop = '[Service]\nExecStart=\nExecStart='+command+'\n'
    raw = contents(ACTIVATION)
    record = json.loads(raw)
    need(isinstance(record, dict) and set(record) == {'argv','drop','preserve_base'}
         and type(record['preserve_base']) is bool and record['argv'] == command.split()
         and record['drop'] == drop and contents(OBSERVATION) == drop.encode(),
         'unrecognized observation override')
    return dict(receipt=raw.decode(), station=identity)


def retire_station(tx):
    with observation_lock():
        owner = tx.get('services', {}).get(UNITS[1], {}).get('observation')
        replacements = observation_replacements(owner)
        # Retire the old unit before redirecting its override. A daemon reload
        # during a retry must never pair it with an absent package executable.
        retire_predecessor(tx['predecessor'])
        for path, before, after in replacements:
            if before != after:
                need(contents(path) == before, 'observation changed during retirement')
                write(path, after, stat.S_IMODE(path.stat().st_mode))


def observation_replacements(owner):
    original = owner['receipt'] if owner else None
    if original is None:
        need(not os.path.lexists(OBSERVATION), 'unexpected observation override')
        return ()
    need(observation_install() == owner['station'], 'Insights installation changed')
    record = json.loads(original)
    old = record['drop'].encode()
    new = old.replace(b'ExecStart=/usr/local/bin/', b'ExecStart=/usr/bin/', 1)
    record.update(drop=new.decode(), argv=['/usr/bin/wsprrypi', *record['argv'][1:]])
    updated = json_bytes(record)
    # The transaction stores the original bytes before services stop.
    # Accept only the three prefixes of this ordered, durable replacement.
    pair = contents(OBSERVATION), contents(ACTIVATION)
    need(pair in ((old,original.encode()), (new,original.encode()), (new,updated)),
         'observation ownership changed during retirement')
    return ((OBSERVATION, pair[0], new), (ACTIVATION, pair[1], updated))


def legacy_services():
    result = {}
    for unit in UNITS:
        fragment = run('systemctl','show',unit,'--property=FragmentPath','--value')
        if unit == UNITS[2] and not fragment:
            need(not unit_state(unit, OLD_BINARY) and not os.path.lexists(OLD_UNITS/'multi-user.target.wants'/unit),
                 'unowned web service')
            continue
        need(fragment == str(OLD_UNITS/unit), f'unrecognized predecessor fragment for {unit}')
        enabled = subprocess.run(['systemctl','is-enabled',unit],capture_output=True,text=True).stdout.strip()
        need(enabled in ('enabled','disabled'), f'unrecognized service policy for {unit}')
        link = OLD_UNITS/'multi-user.target.wants'/unit
        need((link.is_symlink() and link.resolve() == OLD_UNITS/unit) if enabled == 'enabled'
             else not os.path.lexists(link), f'custom enablement for {unit}')
        if unit_state(unit, OLD_BINARY):
            verify_running_image(unit, OLD_BINARY)
        result[unit] = {'enabled':enabled, 'arguments':service_arguments(unit, OLD_BINARY)}
    with observation_lock():
        observed = observation_owner(result[UNITS[1]]['arguments'])
    if observed is not None:
        result[UNITS[1]]['observation'] = observed
    return result


def retire_predecessor(manifest):
    verify_dormant_logging(manifest)
    for path in predecessor_files(manifest):
        destination = retained(path)
        if os.path.lexists(path):
            verify_file(path)
            need(file_digest(path) == manifest[str(path)] and not os.path.lexists(destination),
                 f'predecessor changed: {path}')
            path.rename(destination)
            sync(path.parent)
        verify_file(destination)
        need(file_digest(destination) == manifest[str(path)], f'retained predecessor changed: {path}')
    subprocess.run(['systemctl','daemon-reload'],check=True)


def adopt_services(tx):
    # The installer uses local unit fragments. Retarget only the standard
    # enablement links that were identified before stopping the services.
    if str(SCRIPT_LOG[0]) in tx['predecessor']:
        log = SCRIPT_LOG[0].name
        # Bookworm systemd may report the merged-/usr alias. Never accept a
        # local override, even when it symlinks to the vendor fragment.
        fragment = run('systemctl','show',log,'--property=FragmentPath','--value')
        verify_file(VENDOR/log)
        need(fragment in (str(VENDOR/log), '/lib/systemd/system/'+log)
             and Path(fragment).resolve() == VENDOR/log
             and run('systemctl','show',log,'--property=UnitFileState','--value') == 'disabled'
             and not unit_state(log, Path('/usr/bin/wsprrypi-log')), 'packaged logging service differs')
    services = tx['services'].copy()
    if CORE in tx['targets'] and WEB not in tx['targets'] and UNITS[2] in services:
        need(services.pop(UNITS[2])['enabled'] == 'disabled' and UNITS[2] not in tx['active']
             and not run('systemctl', 'show', UNITS[2], '--property=FragmentPath', '--value')
             and not os.path.lexists(OLD_UNITS/'multi-user.target.wants'/UNITS[2]),
             'headless browser service changed during takeover')
    for unit, previous in services.items():
        enabled = previous['enabled']
        vendor = VENDOR/unit
        verify_file(vendor)
        owner = (WEB if unit == UNITS[2] else CORE) if CORE in tx['targets'] else 'wsprrypi'
        need(run('dpkg-query','-S',vendor) == f'{owner}: {vendor}', f'unowned package unit: {unit}')
        link = OLD_UNITS/'multi-user.target.wants'/unit
        if enabled == 'enabled':
            need(link.is_symlink(), f'enablement changed: {unit}')
            target = link.resolve()
            if target != vendor:
                need(target == OLD_UNITS/unit, f'custom enablement: {unit}')
                with tempfile.TemporaryDirectory(dir=link.parent) as staging:
                    replacement = Path(staging)/'link'
                    replacement.symlink_to(vendor)
                    os.replace(replacement,link)
                sync(link.parent)
        else:
            need(not os.path.lexists(link), f'disabled service changed: {unit}')
    subprocess.run(['systemctl','daemon-reload'],check=True)
    for unit, expected in services.items():
        fragment = run('systemctl','show',unit,'--property=FragmentPath','--value')
        need(Path(fragment).resolve() == VENDOR/unit, f'local service shadows {unit}')
        actual = subprocess.run(['systemctl','is-enabled',unit],capture_output=True,text=True).stdout.strip()
        need(actual == expected['enabled'], f'package service enablement differs: {unit}')
        need(service_arguments(unit, Path('/usr/bin/wsprrypi')) == expected['arguments'],
             f'package service arguments changed: {unit}')
        unit_state(unit)


ARCHIVE_KEY = Path('/usr/share/keyrings/wsprrypi-archive-keyring.gpg')
PRODUCTION_REPO = 'https://apt.wsprrypi.net'
PRODUCTION_PRIMARY = '4AF5999703D84086E3881119F1FC18BB1890DC46'
PUBLIC_SHA256 = 'f3813b0f31b426fca8364a88105c65997789d88dd0e302df1096681e9b34ca95'
BOOTSTRAP_SHA256 = 'ed3c3d2b304ff90f3a0d2cdfbda5b731229273be95282846d36671c933be8fec'
CHANNELS = {'stable': (), 'testing': ('testing',), 'development': ('testing','development')}


def install_archive_key(path, digest, public, fingerprint):
    # Both pins come from the independently authenticated bootstrap. Never
    # execute the downloaded pathname after verification (replacement race).
    data = path.read_bytes()
    need(hashlib.sha256(data).hexdigest() == digest, 'bootstrap archive digest mismatch')
    with tempfile.TemporaryDirectory() as work:
        archive = Path(work)/'trust.deb'
        archive.write_bytes(data)
        need(run('dpkg-deb','-f',archive,'Package') == 'wsprrypi-archive-keyring' and
             run('dpkg-deb','-f',archive,'Architecture') == 'all', 'wrong keyring package')
        stage = Path(work)/'stage'
        subprocess.run(['dpkg-deb','-x',archive,stage],check=True)
        need((stage/ARCHIVE_KEY.relative_to('/')).read_bytes() == public, 'bootstrap key mismatch')
        if not os.path.lexists(ARCHIVE_KEY):
            # A missing payload does not prove this is a first installation.
            # Never restore retired trust over a newer package record.
            query = subprocess.run(['dpkg-query', '-W', '-f=${Version}', 'wsprrypi-archive-keyring'],
                                   capture_output=True, text=True)
            need(query.returncode == 1 or (query.returncode == 0 and
                 subprocess.run(['dpkg', '--compare-versions', query.stdout, 'le',
                                 run('dpkg-deb', '-f', archive, 'Version')]).returncode == 0),
                 'cannot replace newer archive keyring')
            subprocess.run(['dpkg','-i',archive],check=True)
        # A later authenticated archive-keyring upgrade may have removed the
        # bootstrap signer. Never replace it with the older trust on a repeat.
        installed = contents(ARCHIVE_KEY)
        version = run('dpkg-query','-W','-f=${Version}','wsprrypi-archive-keyring')
        if fingerprint == PRODUCTION_PRIMARY:
            need(subprocess.run(['dpkg', '--compare-versions', version, 'ge',
                                 run('dpkg-deb', '-f', archive, 'Version')]).returncode == 0,
                 'obsolete production keyring package')
        if installed != public:
            need(subprocess.run(['dpkg','--compare-versions',version,'gt',
                                 run('dpkg-deb','-f',archive,'Version')]).returncode == 0,
                 'unexpected archive keyring replacement')
            rows = run('gpg','--homedir',work,'--batch','--no-options','--with-colons',
                       '--show-keys',ARCHIVE_KEY).splitlines()
            need([rows[i+1].split(':')[9] for i,r in enumerate(rows) if r.startswith('pub:')]
                 == [fingerprint] and not run('dpkg','--verify','wsprrypi-archive-keyring'),
                 'installed archive identity changed')
        need(run('dpkg-query','-S',ARCHIVE_KEY) == f'wsprrypi-archive-keyring: {ARCHIVE_KEY}' and
             run('dpkg-query','-W','-f=${Status}','wsprrypi-archive-keyring') == 'install ok installed',
             'unexpected archive keyring state')


def enrollment(repo, key, fingerprint, web=None, rp1=None, predecessor=None,
               archive=None, digest=None, channel=None, insights_channel=None):
    suite, arch = platform()
    if offline_image():
        need(predecessor is None and not os.path.lexists('/usr/bin/wsprrypi'), 'offline enrollment requires a fresh station')
    existing = json.loads(contents(CONFIG)) if os.path.lexists(CONFIG) else {}
    if predecessor is None:
        predecessor = existing.get('predecessor')
    if predecessor is not None and not takeover_complete(predecessor):
        verify_script_station(predecessor)
        if not os.path.lexists('/var/lib/wsprrypi/rp1-apt-takeover.json'):
            need(b'/var/lib/wsprrypi/rp1-apt-takeover.json' in contents(OLD_BINARY),
                 'reviewed script-installed WsprryPi lacks the persistent driver takeover inhibit')
    else:
        application_ownership()
    url = urlsplit(repo)
    need(re.fullmatch(r'[A-Za-z0-9:/._~%-]+', repo) and url.scheme in ('https','file') and
         ((url.scheme == 'https' and url.hostname) or (url.scheme == 'file' and not url.netloc and url.path.startswith('/'))),
         'expected an HTTPS repository or an absolute local repository URI')
    repo = repo.rstrip('/')
    # Never accept operator-supplied trust for the public archive. Reject
    # alternate ports, paths, and spellings rather than treating them as fixtures.
    production = repo == PRODUCTION_REPO
    if production:
        need(archive is not None, 'production keyring package required')
        need(fingerprint is None or fingerprint.upper() == PRODUCTION_PRIMARY,
             'production fingerprint override')
        need(digest is None or digest == BOOTSTRAP_SHA256, 'production package override')
        fingerprint, digest = PRODUCTION_PRIMARY, BOOTSTRAP_SHA256
        if key is None:
            key = Path(__file__).with_name('apt')/ARCHIVE_KEY.name
    else:
        need((url.hostname or '').rstrip('.') != urlsplit(PRODUCTION_REPO).hostname and '%' not in url.netloc,
             'noncanonical production repository')
        need(key is not None and fingerprint, 'explicit trust required for other repositories')
    fingerprint = fingerprint.upper()
    need(re.fullmatch('[A-F0-9]{40}|[A-F0-9]{64}', fingerprint), 'invalid primary fingerprint')
    scoped = archive is not None
    need(scoped == bool(digest) and (scoped or not (channel or insights_channel)), 'incomplete archive bootstrap')
    if scoped:
        need(url.scheme == 'https', 'archive enrollment requires HTTPS')
        need(not existing or ('channel' in existing and existing['fingerprint'] == fingerprint
             and existing['repo'] == repo), 'conflicting repository trust')
        need(existing or not os.path.lexists(SOURCE), 'unmanaged repository source')
        need(not PENDING.exists() and not RESUME.exists(), 'package recovery pending')
    public = key.read_bytes()
    if production:
        need(hashlib.sha256(public).hexdigest() == PUBLIC_SHA256, 'production keyring mismatch')
    with tempfile.TemporaryDirectory() as home:
        gpg = ['gpg','--homedir',home,'--batch','--no-options']
        subprocess.run([*gpg,'--import'], input=public, check=True)
        listing = run(*gpg,'--with-colons','--fingerprint','--list-keys').splitlines()
        if scoped:
            need(sum(line.startswith('sub:') and line.split(':')[1] not in ('r','e','d')
                     and 's' in line.split(':')[11] for line in listing) >= 2,
                 'two certified signing keys required')
            need(not run(*gpg,'--with-colons','--list-secret-keys'), 'public bootstrap required')
        primary = [listing[i+1].split(':')[9] for i,line in enumerate(listing) if line.startswith('pub:') and listing[i+1].startswith('fpr:')]
        need(primary == [fingerprint], 'repository primary key fingerprint mismatch')
        keyring = subprocess.check_output([*gpg,'--export',fingerprint])
    components = ['main']
    if scoped:
        channel = channel or existing.get('channel', 'stable')
        insights_channel = insights_channel or existing.get('insights_channel', 'stable')
        components.extend(CHANNELS[channel])
        components.extend('insights-' + c for c in CHANNELS[insights_channel])

    source = f'Types: deb\nURIs: {repo}\nSuites: {suite}\nComponents: {" ".join(components)}\nArchitectures: {arch}\nSigned-By: {ARCHIVE_KEY if scoped else KEY}\n'
    program = f'/usr/bin/python3 -EsB {TOOL}'
    files = {TOOL: Path(__file__).read_bytes(), KEY:keyring,
             APT:f'DPkg::Pre-Install-Pkgs {{ "{program} before"; }};\nDPkg::Post-Invoke {{ "{program} finish"; }};\n'.encode(),
             DPKG:f'pre-invoke={program} dpkg-before\nstatus-logger={program} status\npost-invoke={program} dpkg-finish\n'.encode()}
    bootstrap = Path(__file__).with_name(FIRST_TOOL.name)
    if scoped and bootstrap.exists():
        data = bootstrap.read_bytes()
        need(hashlib.sha256(data).hexdigest() == FIRST_SHA, 'unexpected RP1 first-install tool')
        files[FIRST_TOOL] = data
    if scoped:
        del files[KEY]
    if not existing or str(OLD_UNITS/REBOOT_UNIT) in existing.get('files', {}):
        entry = Path(__file__)
        coordinator_source = COORDINATOR if entry == TOOL else entry.with_name('runtime_reconcile.py')
        if predecessor is not None or str(COORDINATOR) in existing.get('files', {}):
            files[COORDINATOR] = coordinator_source.read_bytes()
            worker = str(RUNTIME/'runtime_reconcile.py')
            if predecessor and worker not in predecessor:
                reader = STATE_READER if entry == TOOL else entry.with_name('route_application.py')
                files[STATE_READER] = reader.read_bytes()
            if predecessor and worker in predecessor and not takeover_complete(predecessor):
                need(hashlib.sha256(files[COORDINATOR]).hexdigest() == predecessor[worker],
                     'enrollment coordinator differs from reviewed script update')
        files[OLD_UNITS/REBOOT_UNIT] = f"""[Unit]
Description=Verify pending Wsprry Pi driver recovery
ConditionPathExists=|{RESUME_RECORD}
ConditionPathExists=|{RETIRED}/{RESUME_RECORD.name}
After=wsprrypi.service wsprrypi-maintenance.service
[Service]
Type=oneshot
ExecStart={program} boot-finish
TimeoutStartSec=300
""".encode()
        files[OLD_UNITS/'multi-user.target.d/93-wsprrypi-apt.conf'] = f'[Unit]\nWants={REBOOT_UNIT}\n'.encode()
    for unit in UNITS:
        files[Path('/etc/systemd/system')/(unit+'.d')/'93-wsprrypi-package.conf'] = f'[Unit]\nConditionPathExists=!{PENDING}\n'.encode()
    maintenance = Path('/etc/systemd/system/wsprrypi-maintenance.service.d/93-wsprrypi-package.conf')
    files[maintenance] += f'ConditionPathExists=!{SKIP_MAINTENANCE}\n'.encode()
    service = Path('/etc/systemd/system/wsprrypi.service.d/93-wsprrypi-package.conf')
    files[service] += f'[Service]\nEnvironmentFile=-{IDLE_ENV}\n'.encode()
    config = dict(repo=repo, suite=suite, arch=arch, fingerprint=fingerprint, machine=Path('/etc/machine-id').read_text().strip())
    need(re.fullmatch('[0-9a-f]{32}',config['machine']), 'station lacks a machine identity')
    # Only enrollment records these choices. Provisioning consumes them when
    # the application package is introduced.
    if predecessor is not None or 'predecessor' in existing:
        config['predecessor'] = predecessor if predecessor is not None else existing['predecessor']
    installed = predecessor is not None or Path('/usr/bin/wsprrypi').exists()
    config['web'] = web or existing.get('web') or ('preserve' if installed else 'enabled')
    config['rp1'] = rp1 or existing.get('rp1') or ('preserve' if installed else 'auto')
    if scoped:
        config.update(channel=channel, insights_channel=insights_channel)
    config['files'] = {str(path): hashlib.sha256(data).hexdigest()
                       for path, data in {**files, SOURCE: source.encode()}.items()}
    files[CONFIG] = json_bytes(config)
    files[SOURCE] = source.encode()
    if scoped:
        install_archive_key(archive, digest, public, fingerprint)
    with lock():
        need(existing == (json.loads(contents(CONFIG)) if os.path.lexists(CONFIG) else {}),
             'concurrent enrollment change')
        need(not PENDING.exists() and not RESUME.exists(), 'package recovery pending')
        changing = scoped and 'channel' in existing and config != existing
        if changing:
            for field in ('repo','machine','suite','arch','fingerprint','rp1','web','predecessor'):
                need(config.get(field) == existing.get(field), 'only channel changes allowed')
            if os.path.lexists(SOURCE):
                verify_enrollment(existing)
            else:
                verify_enrollment(dict(existing, files={p:v for p,v in existing['files'].items()
                                                        if p != str(SOURCE)}))
        for path,data in files.items():
            if changing and path in (CONFIG,SOURCE):
                continue
            if os.path.lexists(path):
                mode = 0o600 if path == CONFIG else 0o644
                need(contents(path) == data and stat.S_IMODE(path.stat().st_mode) == mode,
                     f'conflicting enrollment file {path}')
        if changing:
            # Removing the verified old source first makes both crash windows
            # recoverable. An absent source cannot expose the new selection.
            if SOURCE.exists():
                SOURCE.unlink()
                sync(SOURCE.parent)
        # Activate the source last. An interrupted enrollment can repeat the same inputs.
        for path,data in files.items():
            if path == SOURCE and not offline_image():
                subprocess.run(['systemctl','daemon-reload'], check=True)
            if not path.exists() or (changing and path in (CONFIG,SOURCE)):
                write(path, data, 0o600 if path == CONFIG else 0o644)


def candidates(lines):
    targets = {}
    for name in lines:
        path = Path(name.removesuffix('\n'))
        need(path.is_absolute() and '..' not in path.parts and '\n' not in str(path)
             and path.is_file(), 'invalid APT archive stream')
        package = run('dpkg-deb','-f',path,'Package')
        if package in NAMES:
            need(package not in targets, 'duplicate protected package')
            sha = file_digest(path)
            targets[package] = dict(version=run('dpkg-deb','-f',path,'Version'), arch=run('dpkg-deb','-f',path,'Architecture'), sha=sha)
    return targets


def verify_enrollment(config):
    if os.path.lexists(CONFIG):
        need(not CONFIG.stat().st_mode & 0o077, 'private enrollment required')
    need(config['machine'] == Path('/etc/machine-id').read_text().strip(), 'station identity changed')
    for filename, expected in config['files'].items():
        path = Path(filename)
        verify_file(path)
        need(file_digest(path) == expected and stat.S_IMODE(path.stat().st_mode) == 0o644,
             f'enrollment file changed: {path}')


def authenticate(targets, config):
    verify_enrollment(config)
    prefix = config['repo'].replace('file:///', 'file:/') + '/dists/' + config['suite'] + '/'
    components = ('main', *CHANNELS[config.get('channel','stable')])
    authorized = {prefix + c + '/binary-' + config['arch'] + '/Packages' for c in components}
    indexes = run('apt-get','indextargets','--format','$(URI) $(FILENAME) $(TRUSTED)','Identifier: Packages')
    allowed = set()
    for line in indexes.splitlines():
        uri, filename, trusted = line.rsplit(' ',2)
        if trusted != 'yes' or uri not in authorized:
            continue
        data = run('/usr/lib/apt/apt-helper','cat-file',filename)
        for paragraph in data.split('\n\n'):
            fields = dict(line.split(': ',1) for line in paragraph.splitlines() if ': ' in line and not line.startswith(' '))
            name = fields.get('Package')
            if name in targets and (fields.get('Version'),fields.get('Architecture'),fields.get('SHA256')) == tuple(targets[name][k] for k in ('version','arch','sha')):
                allowed.add(name)
    need(allowed == set(targets), 'archive is absent from the enrolled authenticated package index')


def unit_state(unit, executable=Path('/usr/bin/wsprrypi')):
    if offline_image():
        return False
    result = subprocess.run(['systemctl','show',unit,'--property=LoadState,ActiveState,ExecStart'], capture_output=True, text=True)
    props = dict(line.split('=',1) for line in result.stdout.splitlines())
    need(result.returncode == 0 or (result.returncode == 4 and props.get('LoadState') == 'not-found'), f'cannot inspect {unit}')
    need(props['LoadState'] in ('not-found','loaded','masked') and props['ActiveState'] in ('inactive','failed','active'),
         f'unsettled service {unit}')
    need(props['ActiveState'] != 'active' or props['LoadState'] == 'loaded', f'cannot restore active {unit}')
    if props['LoadState'] == 'loaded':
        command = re.findall(r'(?:^|\{ )path=([^ ;]+) ; argv\[\]=(.+?) ;', props.get('ExecStart',''))
        need(len(command) == 1 and command[0][0] == str(executable), f'unowned service command for {unit}')
        argv = command[0][1].split()
        need(argv and argv[0] == str(executable) and '--controller-only' not in argv,
             f'unrecognized station role for {unit}')
        if unit == 'wsprrypi-log.service':
            need(argv[1:] == ['--policy','/var/lib/wsprrypi-logging/policy.json'], 'foreign logging policy')
        if unit == UNITS[0]:
            need(argv[1:] == ['--maintenance-worker','--role','pi'], 'unrecognized maintenance role')
        if unit == UNITS[2]:
            need(argv[1:] == ['--web-service'], 'unrecognized web service role')
    return props['ActiveState'] == 'active'


def confirm_maintenance_idle(executable=Path('/usr/bin/wsprrypi'), *, wait=False):
    verify_file(executable)
    deadline = time.monotonic() + 10
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired('package-idle', 10)
        try:
            # A Type=simple worker may not yet have opened its socket. Avoid
            # reporting a transient probe as an operator-facing failure.
            response = subprocess.check_output([executable,'--maintenance','package-idle'],
                                               stderr=subprocess.PIPE if wait else None,
                                               text=True, timeout=min(remaining, 5))
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if not wait or time.monotonic() >= deadline:
                raise
            time.sleep(min(0.2, max(0, deadline - time.monotonic())))
            continue
        need(time.monotonic() < deadline, 'maintenance idle check expired')
        ack = json.loads(response)
        need(isinstance(ack, dict) and set(ack) == {'schema','idle'}
             and ack['schema'] == 'wsprrypi-package-idle/1' and ack['idle'] is True,
             'maintenance owner did not confirm idle')
        return


def check_maintenance(active, executable=Path('/usr/bin/wsprrypi')):
    if active:
        confirm_maintenance_idle(executable)
    elif MAINT.exists():
        fd = os.open(MAINT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            registry = MAINT/'jobs.json'
            if registry.exists():
                value = json.loads(contents(registry))
                need(value['schema']=='recovery-jobs/1' and value['role']=='pi' and value['active'] is None,
                     'unfinished maintenance job')
                need(set(value['jobs']) == {p.name for p in (MAINT/'jobs').iterdir()}, 'interrupted job admission')
                for job in value['jobs']:
                    need(re.fullmatch('[0-9a-f]{32}',job), 'invalid job identity')
                    state = json.loads(contents(MAINT/'jobs'/job/'job.json'))
                    need(state['state'] in ('ready','completed','failed') and
                         not (state['state']=='failed' and state.get('confirmation_sha256')), 'unfinished recovery')
            else:
                need(not (MAINT/'jobs').exists() or not any((MAINT/'jobs').iterdir()), 'unknown maintenance state')
            need(not (MAINT/'pruning.json').exists(), 'maintenance prune pending')
        finally:
            os.close(fd)


def station_runtime():
    packaged = Path('/usr/lib/wsprrypi')
    if os.path.lexists(packaged/'route_application.py'):
        need(not os.path.lexists(RUNTIME/'route_application.py'), 'conflicting station companions')
        return packaged
    return RUNTIME


def driver_runtime():
    # The enrolled coordinator owns APT sequencing. The installed application
    # owns its service and verifies the running executable and startup worker.
    runtime = station_runtime()
    for name in ('runtime_reconcile.py', 'route_application.py', 'rp1_gpclk_dkms_install.py'):
        verify_file(runtime/name)
    if runtime == Path('/usr/lib/wsprrypi'):
        return package_runtime()
    sys.path[:0] = [str(COORDINATOR.parent), str(runtime)]
    import rp1_coordinator as coordinator
    import runtime_reconcile as installed
    return coordinator, installed.Linux()


def joint_custody_runtime(config, tx):
    # During first takeover neither application may be installed. Use the
    # enrolled coordinator only for its lock and transaction witnesses.
    if 'predecessor' not in tx:
        return driver_runtime()
    manifest = config['predecessor']
    need(tx['predecessor'] == manifest and str(COORDINATOR) in config['files'],
         'joint coordinator or predecessor differs')
    companion = RUNTIME/'route_application.py'
    source = retained(companion) if os.path.lexists(retained(companion)) else companion
    need(source == companion or not os.path.lexists(companion), 'conflicting retired companion')
    data = contents(source)
    need(hashlib.sha256(data).hexdigest() == manifest.get(str(companion)),
         'joint companion differs from reviewed installer')
    verify_file(RUNTIME/'rp1_gpclk_dkms_install.py')
    with tempfile.TemporaryDirectory(dir=ROOT) as scratch:
        (Path(scratch)/companion.name).write_bytes(data)
        sys.path[:0] = [scratch, str(COORDINATOR.parent), str(RUNTIME)]
        try:
            import rp1_coordinator as coordinator
        finally:
            del sys.path[:3]
    return coordinator, coordinator.Linux()


def prepare_driver_plan(state, version):
    match = DRIVER_RELEASE.fullmatch(version)
    need(match, 'provider candidate has no supported release tag')
    helper = station_runtime()/'rp1_gpclk_dkms_install.py'
    verify_file(helper)
    subprocess.run(['/usr/bin/python3','-EsB',str(helper),'prepare','--state-dir',str(state),
                    '--source','release:v'+match[1],'--wsprry-source','release','--install','true'], check=True)


def driver_record():
    if RESUME_RECORD.exists():
        def unique_fields(items):
            result = dict(items)
            need(len(result) == len(items), 'ambiguous handback record')
            return result

        record = json.loads(contents(RESUME_RECORD), object_pairs_hook=unique_fields)
        if record.get('driver'):
            return record
    return None


def require_active_driver_policy(config):
    need(suite_arch() == (config['suite'], config['arch']), 'station suite or architecture changed since enrollment')
    need(config['rp1'] in ('auto','preserve') and
         not os.path.lexists('/etc/rp1-gpclk-dkms/disable-dkms') and
         os.environ.get('SYSTEMD_OFFLINE') != '1' and
         (config['suite'], config['arch']) != ('bookworm', 'armhf'),
         'inactive driver policy cannot take over an owned RP1 runtime')


def driver_unstarted(coordinator):
    if coordinator.takeover_phase() == 'complete':
        rp1_selection(completed=True)
        return True
    return (coordinator.takeover_phase() is None and not os.path.lexists(coordinator.PACKAGE_INTENT)
            and not os.path.lexists('/var/lib/rp1-gpclk-dkms/apt-handoff.json'))


def discard_driver_review(tx):
    state = Path(tx['state'])
    need(tx['phase'] in ('checking','releasing') and 'attempt' not in tx and
         state.parent == ROOT and state.name.startswith('rp1-plan-'), 'cannot retire unknown driver review')
    # Keep the journal until its scratch data is gone. A retry can finish
    # removal if the previous process stopped partway through the tree.
    if os.path.lexists(state):
        shutil.rmtree(state)
    os.rename(RESUME, RETIRED)
    sync(ROOT)
    clean_retired()


def finish_driver_draft(coordinator, tx):
    if not os.path.lexists(DRIVER_DRAFT):
        return
    token = json.loads(contents(DRIVER_DRAFT))
    need(isinstance(token,str) and re.fullmatch('[a-f0-9]{32}', token), 'invalid driver preparation record')
    state = ROOT/('rp1-plan-'+token)
    stage = ROOT/('driver-admission-'+token)
    if tx is None:
        need(driver_unstarted(coordinator), 'driver preparation conflicts with existing ownership')
        for path in (state, stage):
            if os.path.lexists(path):
                shutil.rmtree(path)
    else:
        need(tx['state'] == str(state) and not os.path.lexists(stage), 'published driver review differs')
    DRIVER_DRAFT.unlink()
    sync(ROOT)


def joint_marker(tx):
    marker = dict(driverState=tx['state'])
    if CORE in tx['targets']:
        # The split preinst requires a held, named archive set. The driver's
        # progress and release witness remain solely in RESUME_RECORD.
        marker.update(phase='held', targets=tx['targets'])
    return marker


def joint_application(targets):
    return CORE in targets or 'wsprrypi' in targets


def verify_joint_packages(tx):
    for name, item in tx['targets'].items():
        if name == DRIVER:
            continue
        status = run('dpkg-query','-W','-f=${Status} ${Version} ${Architecture}',name)
        need(status == f"install ok installed {item['version']} {item['arch']}", 'configured application differs: '+name)


def joint_fence(tx):
    need(json.loads(contents(PENDING)) == joint_marker(tx) and
         not any(unit_state(u) for u in UNITS), 'combined transaction lost custody')


def verify_held_attempt(coordinator, tx):
    attempt = tx['attempt']
    need(attempt['digest'] == tx['intent']['digest'] and
         attempt['archiveSha256'] == tx['targets'][DRIVER]['sha'] and
         tx['intent']['state'] == tx['state'], 'driver attempt differs from admitted transaction')
    for path in (coordinator.PACKAGE_ATTEMPT, coordinator.PACKAGE_SEEN):
        need(json.loads(contents(path)) == attempt, 'driver archive witness differs')


def resume_joint(coordinator, tx, targets):
    # APT may omit an already unpacked member or retry just one of two
    # archives. Never issue another retirement for the remaining package.
    joint_fence(tx)
    verify_held_attempt(coordinator, tx)
    need(coordinator.takeover_phase() == 'package' and
         json.loads(contents(coordinator.PACKAGE_INTENT)) == tx['intent'],
         'joint recovery lost provider custody')
    need(all(tx['targets'].get(name) == candidate for name, candidate in targets.items())
         and set(tx['targets']) - set(targets) <= set(tx['unpacked']),
         'different or missing joint archive during recovery')
    for stage in ('unpacked', 'configured'):
        tx[stage] = [name for name in tx[stage] if name not in targets]
    write(RESUME_RECORD, json_bytes(tx))


def verify_takeover_profile(targets, manifest):
    if CORE not in targets:
        need(set(targets) - {DRIVER} == {'wsprrypi'} and targets['wsprrypi']['arch'] != 'all',
             'missing application successor')
        return
    # The script installer ships a dormant browser unit even with --no-web.
    # Retire that reviewed file but never infer web enrollment from it alone.
    web = str(PREDECESSOR[-1]) in manifest
    if web and '--no-web' in service_arguments(UNITS[1], OLD_BINARY).split():
        need(run('systemctl', 'show', UNITS[2], '--property=UnitFileState', '--value') == 'disabled'
             and not unit_state(UNITS[2], OLD_BINARY)
             and run('systemctl', 'show', UNITS[2], '--property=DropInPaths', '--value')
             in ('', str(OLD_UNITS/(UNITS[2]+'.d')/'93-wsprrypi-package.conf')),
             'headless station has a conflicting browser service')
        web = False
    expected = set(APPLICATION) if web else {CORE}
    need(set(targets) - {DRIVER} == expected, 'takeover must preserve installed profile')
    verify_file(AUTHORITY)
    for path in ('/usr/local/etc/wsprrypi.ini', '/etc/wsprrypi/apache-proxy.conf',
                 '/etc/apache2/conf-available/wsprrypi.conf', '/usr/lib/wsprrypi/provision.py'):
        need(not os.path.lexists(path), f'unresolved installation conflict: {path}')


def check_joint_holds(targets):
    # A cached APT selection can predate a new administrator hold.
    for name in targets:
        status = subprocess.run(['dpkg-query', '-W', '-f=${db:Status-Want}', name],
                                capture_output=True, text=True)
        need((status.returncode == 1 and not status.stdout) or
             (status.returncode == 0 and status.stdout in ('install', 'hold', 'deinstall', 'purge', 'unknown')),
             'cannot verify package selection: '+name)
        need(status.stdout != 'hold', 'administrator hold prevents replacing '+name)


def driver_before(config, targets, archives, tx):
    if tx is None and joint_application(targets):
        check_joint_holds(targets)
    legacy = bool(config.get('predecessor') and not takeover_complete(config['predecessor']))
    binary = OLD_BINARY if legacy else Path('/usr/bin/wsprrypi')
    if tx and joint_application(tx['targets']) and tx['phase'] in ('retiring','held'):
        need(legacy == tx['legacy'] and (not legacy or len(archives) == len(targets)) and
             (not legacy or tx.get('predecessor') == config['predecessor']), 'joint predecessor changed')
        require_active_driver_policy(config)
        coordinator, system = joint_custody_runtime(config, tx)
        with system.lock(wait=True):
            if tx['phase'] == 'retiring':
                need(tx['targets'] == targets and len(archives) == len(targets)
                     and json.loads(contents(PENDING)) == joint_marker(tx),
                     'joint retirement changed')
                verify_held_attempt(coordinator, tx)
                need(coordinator.takeover_phase() == 'package' and
                     json.loads(contents(coordinator.PACKAGE_INTENT)) == tx['intent'] and
                     not any(unit_state(unit, OLD_BINARY) for unit in UNITS),
                     'joint retirement lost custody')
                retire_station(tx)
                tx['phase'] = 'held'
            resume_joint(coordinator, tx, targets)
        return
    if legacy:
        need(set(targets) in ({DRIVER}, {DRIVER, 'wsprrypi'}, {DRIVER, CORE}, {DRIVER, *APPLICATION}) and len(archives) == len(targets),
             'first managed driver installation requires the isolated reviewed archive set')
        if joint_application(targets):
            verify_takeover_profile(targets, config['predecessor'])
        verify_script_station(config['predecessor'])
        services = legacy_services()
    else:
        need(str(COORDINATOR) in config['files'] or station_runtime() == Path('/usr/lib/wsprrypi'), 'missing enrolled station coordinator')
        application_ownership()
        need(binary.exists(), 'missing managed application')
    if tx:
        need(tx.get('legacy', True) == legacy, 'application custody changed')
    coordinator, system = driver_runtime()
    with system.lock(wait=True):
        clean_retired()
        finish_driver_draft(coordinator, tx)
        if tx is not None and driver_unstarted(coordinator):
            # A killed hook may have published its review without acquiring
            # station ownership. Replan against the current signed archive.
            discard_driver_review(tx)
            tx = None
        require_active_driver_policy(config)
        if tx is None:
            need(not any(p.exists() for p in (PENDING, RESUME, RETIRED)), 'station handback pending')
            need(driver_unstarted(coordinator), 'station already has a driver handoff or unresolved intent')
            system.verify_takeover_installation()
            installer_driver_version(system.ownership())
            coordinator.require_isolated_dpkg()
            settings = system.configuration()
            need(settings['backend'] == 'rp1-gpclk' and settings['route'] in ('gpio4','gpio20'),
                 'driver takeover requires a configured RP1 route')
            token = uuid.uuid4().hex
            state = ROOT/('rp1-plan-'+token)
            staging = ROOT/('driver-admission-'+token)
            need(not any(os.path.lexists(p) for p in (state, staging)), 'driver preparation paths already exist')
            # Journal private scratch paths before downloading. A killed planner
            # never fences station jobs and the next attempt reclaims only its draft.
            write(DRIVER_DRAFT,json_bytes(token))
            try:
                state.mkdir(mode=0o700)
                prepare_driver_plan(state, targets[DRIVER]['version'])
                client = json.loads(contents(state/'client.json'))
                coordinator.verify_package_candidate(state, client['planSha256'], targets[DRIVER]['sha'])
                tx = dict(driver=True, legacy=legacy, state=str(state), targets=targets, phase='checking',
                          previous=(json.loads(contents(coordinator.PACKAGE_COMPLETE))
                                    if coordinator.takeover_phase() == 'complete' else None),
                          active=[u for u in UNITS if unit_state(u, binary)],
                          station=coordinator.capture_driver_intent(system, settings),
                          unpacked=[], configured=[])
                if joint_application(targets):
                    require_joint_policy(tx, stopping=True)
                if legacy and joint_application(targets):
                    tx.update(predecessor=config['predecessor'], services=services)
                staging.mkdir(mode=0o700)
                write(staging/RESUME_RECORD.name, json_bytes(tx))
                os.rename(staging, RESUME)
                sync(ROOT)
            finally:
                finish_driver_draft(coordinator, driver_record())
        need(tx['targets'] == targets, 'different driver archive during recovery')
        need(not tx['configured'], 'driver is configured; finish handback with dpkg --configure -a')
        state = Path(tx['state'])
        # Held retries already have a durable archive acknowledgement. Keep it
        # intact through provider revalidation, including a second interruption.
        held = tx['phase'] == 'held'
        if held:
            verify_held_attempt(coordinator, tx)
            need(coordinator.takeover_phase() == 'package' and
                 json.loads(contents(coordinator.PACKAGE_INTENT)) == tx['intent'],
                 'driver recovery lost provider custody')
        try:
            if tx['phase'] == 'checking':
                check_maintenance(unit_state(UNITS[0], binary), binary)
            if 'station' in tx and driver_unstarted(coordinator):
                need(tx['station'] == coordinator.capture_driver_intent(system, system.configuration()),
                     'station changed before release')
            if not held:
                tx.update(phase='releasing', unpacked=[], configured=[])
                write(RESUME_RECORD, json_bytes(tx))
            archive_sha = targets[DRIVER]['sha']
            def record_idle():
                station = tx.get('station') or {}
                if station.get('schedule') is None or 'suspended' in tx:
                    return
                idle = coordinator.observe_schedule(system, system.configuration())
                tx['suspended'] = idle if coordinator.suppressed_schedule(station, idle) else None
                write(RESUME_RECORD, json_bytes(tx))

            intent, release = coordinator.prepare_package(system, state, coordinator.package_provider, archive_sha,
                                                          previous=tx.get('previous'), on_idle=record_idle)
        except Exception:
            # The station lock excludes concurrent takeover. Before the first
            # durable intent there is no ownership to recover and a corrected
            # candidate can be admitted. After intent, preserve all evidence.
            if driver_unstarted(coordinator):
                discard_driver_review(tx)
            raise
        need(release is not None and release[1] == archive_sha, 'driver release differs from the admitted archive')
        if held:
            need(intent == tx['intent'], 'driver retry changed provider intent')
            verify_held_attempt(coordinator, tx)
            attempt = tx['attempt']
            tx['unpacked'] = []
        else:
            attempt = coordinator.begin_attempt(system, intent, archive_sha)
        # Bind the complete protected stream a second time before dpkg. Only
        # the driver archive is a witness for the RP1 owner's native attempt.
        need(candidates(archives) == targets, 'protected APT archive changed during release')
        driver_paths = [line for line in archives if file_digest(Path(line.rstrip('\n'))) == archive_sha]
        coordinator.package_archives(system, driver_paths)
        if joint_application(targets):
            require_joint_policy(tx, stopping=True)
            if os.path.lexists(PENDING):
                need(json.loads(contents(PENDING)) == joint_marker(tx), 'different package hold')
            else:
                write(PENDING, json_bytes(joint_marker(tx)))
            for unit in reversed(UNITS):
                if unit_state(unit, binary):
                    need(unit in tx['active'], 'unexpected active service: '+unit)
                    subprocess.run(['systemctl','stop',unit], check=True)
            need(not any(unit_state(u, binary) for u in UNITS), 'combined upgrade failed to stop services')
        if 'predecessor' in tx:
            # Journal the native witness before the first installer fragment
            # moves. A killed rename sequence resumes under the same fence.
            tx.update(phase='retiring', intent=intent, attempt=attempt)
            write(RESUME_RECORD, json_bytes(tx))
            retire_station(tx)
        tx.update(phase='held', intent=intent, attempt=attempt)
        write(RESUME_RECORD, json_bytes(tx))


def report_route_failure(coordinator):
    # Never publish the privileged transaction or raw provider diagnostics.
    try:
        write(coordinator.ROUTE_NOTICE, b'route-review\n', 0o644)
    except (ValueError, OSError):
        print('Could not publish the route warning to the Web UI.', file=sys.stderr)
    print('Wsprry Pi driver installed. Automatic route restoration could not be verified. '
          'Transmission remains disabled. Review Setup > Transmitter.', file=sys.stderr)


def finish_route(coordinator, system, tx):
    # Native installation has finished. Never treat a legacy hold or a
    # deliberately neutral predecessor as permission to assign a GPIO.
    station = tx.get('station')
    if not station or station['route'] is None or station['service']['ActiveState'] != 'active':
        return
    need(coordinator.takeover_phase() == 'selection', 'route recovery lost station inhibition')
    if tx.get('restoring'):
        # A crash after route-ensure may have lost the live acknowledgement.
        # Do not issue a second mutation or accept a stale result.
        report_route_failure(coordinator)
        return
    tx['restoring'] = True
    write(RESUME_RECORD, json_bytes(tx))
    try:
        coordinator.restore_driver_locked(system, station)
    except (coordinator.installer.ContractError, subprocess.SubprocessError, ValueError, OSError):
        need(coordinator.takeover_phase() == 'selection', 'station inhibition was lost during restoration')
        report_route_failure(coordinator)
        return
    if tx.get('suspended') is None:
        print('Wsprry Pi driver installed. Route restored. Transmission is disabled.', file=sys.stderr)


def submit_schedule(coordinator, tx, grant):
    tx['resumeSchedule'] = grant
    payload = json_bytes(tx)
    write(RESUME_RECORD, payload)
    result = subprocess.run([str(coordinator.companion.BINARY), '--resume-scheduling',
                             hashlib.sha256(payload).hexdigest()], stdin=subprocess.DEVNULL,
                            capture_output=True, check=True, timeout=15)
    reply = coordinator.strict_json(result.stdout)
    need(isinstance(reply, dict) and set(reply) == {'scheduled'} and reply['scheduled'] is True,
         'scheduler did not acknowledge handback')


def package_runtime():
    runtime = station_runtime()
    need(runtime == Path('/usr/lib/wsprrypi'), 'package runtime missing')
    for name in ('runtime_reconcile.py', 'route_application.py', 'rp1_gpclk_dkms_install.py'):
        verify_file(runtime/name)
    sys.path.insert(0, str(runtime))
    import runtime_reconcile as coordinator
    need(coordinator.companion.BINARY == Path('/usr/bin/wsprrypi'), 'incorrect package companion')
    return coordinator, coordinator.Linux()


def package_observation(system):
    value = system.scheduling_intent()
    fields = {'schema', 'station', 'process', 'generation', 'configuration', 'settings', 'recurrence',
              'backend', 'route', 'transmit', 'effective', 'suppressedFrom'}
    need(isinstance(value, dict) and set(value) == fields and value['schema'] == 'scheduling-intent/1'
         and value['backend'] in ('gpio', 'si5351', 'rp1-gpclk')
         and value['route'] in (None, 'gpio4', 'gpio20')
         and type(value['transmit']) is bool and type(value['effective']) is bool
         and (not value['effective'] or value['transmit']), 'invalid package schedule')
    for key in ('process', 'station'):
        need(isinstance(value[key], str) and re.fullmatch('[0-9a-f]{32}', value[key]), 'invalid schedule owner')
    for key in ('generation', 'configuration', 'settings', 'recurrence', 'suppressedFrom'):
        revision = value[key]
        if key == 'suppressedFrom' and revision is None:
            continue
        need(isinstance(revision, str) and re.fullmatch('[1-9][0-9]{0,19}', revision)
             and int(revision) < 2**64, 'invalid schedule revision')
    return value


def capture_package_schedule(tx):
    coordinator, system = package_runtime()
    pid = system.service_pid()
    if system.installation_editing_state() != 'ready':
        return
    schedule = package_observation(system)
    if not schedule['effective']:
        return
    if DRIVER in tx.get('targets', {}):
        need(CORE in tx['targets'] and schedule['backend'] != 'rp1-gpclk' and inactive_provider(), 'provider state requires review')
    service = system.service()
    need(service['ActiveState'] == 'active' and pid > 1 and pid == system.service_pid(),
         'scheduler changed before package stop')
    tx.update(packageSchedule=True, station=dict(schedule=schedule, boot=system.boot(),
              service=service, route=schedule['route'], transmit=True))


def package_grant(coordinator, system, station):
    original = station['schedule']
    pid = system.service_pid()
    idle = package_observation(system)
    need(station['boot'] == system.boot() and system.service() == station['service']
         and station['service']['ActiveState'] == 'active'
         and station['service']['UnitFileState'] not in ('masked', 'masked-runtime')
         and original['effective'] and not idle['transmit'] and not idle['effective']
         and idle['process'] != original['process']
         and all(idle[k] == original[k] for k in ('station', 'backend', 'route'))
         and idle['suppressedFrom'] == original['generation']
         and int(idle['generation']) == int(original['generation']) + 1,
         'package scheduling intent superseded')
    need(coordinator.takeover_phase() in (None, 'complete'), 'driver recovery pending')
    if idle['backend'] == 'rp1-gpclk':
        route = idle['route']
        need(route in ('gpio4', 'gpio20'), 'missing RP1 route')
        observed = coordinator.bound_inspection(system, system.ownership(), [
            '--requested-route', route, '--configured-route', route, '--persisted-route', route])
        need(observed['result'] == 'exact_ready' and all(observed['routes'][key] == route
             for key in ('active', 'requested', 'configured', 'persisted')), 'RP1 route changed')
    need(pid > 1 and system.service_pid() == pid and package_observation(system) == idle,
         'scheduler changed during package handback')
    return idle, dict(pid=pid, **{k:idle[k] for k in ('process', 'configuration', 'settings', 'recurrence')})


def finish_package_schedule(tx):
    # Never replay an ambiguous submission. The daemon checks the private
    # record again under its configuration lock, including concurrent Stop.
    if 'resumeSchedule' in tx:
        return
    coordinator, system = package_runtime()
    try:
        system.installation_editing_state()
        with system.lock(wait=True):
            idle, grant = package_grant(coordinator, system, tx['station'])
            if DRIVER in tx.get('targets', {}):
                # The daemon grants application scheduling only. Retain the
                # separately verified passive dependency in the durable record.
                need(idle['backend'] != 'rp1-gpclk' and inactive_provider() and
                     set(tx['configured']) == set(tx['unpacked']) == set(tx['targets']) and
                     CORE in tx['targets'], 'inactive dependency not verified')
                tx = dict(tx, inactiveProvider=tx['targets'][DRIVER],
                          targets={k:v for k,v in tx['targets'].items() if k != DRIVER},
                          configured=[k for k in tx['configured'] if k != DRIVER],
                          unpacked=[k for k in tx['unpacked'] if k != DRIVER])
            tx.update(suspended=idle, restoring=True)
            submit_schedule(coordinator, tx, grant)
            current = package_observation(system)
            need(current['effective'] and current['process'] == grant['process']
                 and system.service_pid() == grant['pid'] and current['station'] == idle['station']
                 and int(current['generation']) == int(idle['generation']) + 1,
                 'schedule handback superseded')
    except (coordinator.installer.ContractError, subprocess.SubprocessError, ValueError, OSError):
        print('Upgrade installed. Scheduling could not be confirmed. Check Operation before enabling.', file=sys.stderr)
        return
    print('Upgrade installed. Scheduling resumed for the next eligible slot.', file=sys.stderr)


def finish_schedule(coordinator, system, tx):
    # A durable grant precedes the one local submission. Never resubmit on
    # unknown outcome, including process death after the owner's commit.
    application = tx.get('applicationMigration') is True and 'driver' not in tx
    if ('resumeSchedule' in tx or (not application and
            (tx.get('suspended') is None or coordinator.takeover_phase() != 'complete'))):
        return
    try:
        need(application or (tx.get('driver') is True and tx.get('restoring') is True), 'missing driver handback')
        station = tx.get('station')
        need(isinstance(station, dict) and station.get('route') in ('gpio4','gpio20'), 'missing station')
        if application:
            previous = tx['installer_provider']
            need(set(tx['targets']) in ({'wsprrypi'}, {CORE}, set(APPLICATION)) and 'predecessor' in tx and
                 previous['settings']['transmit'] is True and previous['route'] == station['route'] and
                 coordinator.takeover_phase() is None and system.boot() == station['boot'],
                 'installer schedule custody changed')
            settings = dict(previous['settings'], transmit=False)
            idle = coordinator.observe_schedule(system, settings)
            need(coordinator.suppressed_schedule(station, idle), 'no installer scheduling suppression')
            tx.update(suspended=idle, restoring=True)
            write(RESUME_RECORD, json_bytes(tx))
        else:
            rp1_selection(completed=True)
        grant = coordinator.schedule_grant(system, station, tx['suspended'])
        if application:
            need(grant['process'] == idle['process'] and
                 installer_provider_state(previous['policy']) == dict(previous, settings=settings) and
                 system.service_pid() == grant['pid'], 'installer provider changed during handback')
        else:
            coordinator.verify_completed_route(system, station['route'], ready_pid=grant['pid'])
        submit_schedule(coordinator, tx, grant)
        coordinator.verify_schedule_commit(system, station, tx['suspended'], grant)
    except (coordinator.installer.ContractError, subprocess.SubprocessError, ValueError, OSError):
        print('Upgrade installed. Scheduling could not be confirmed. Check Operation before enabling.', file=sys.stderr)
        return
    print('Upgrade installed. Scheduling resumed for the next eligible slot.', file=sys.stderr)


def complete_migration(tx):
    for path in predecessor_files(tx['predecessor']):
        old = retained(path)
        if os.path.lexists(old):
            verify_file(old)
            need(file_digest(old) == tx['predecessor'][str(path)], f'retained file changed: {old}')
            old.unlink()
            sync(old.parent)
    write(ROOT/'rp1-application-takeover.json', json_bytes(tx['predecessor']))


def require_joint_policy(tx, *, stopping=False):
    for unit in tx['active']:
        if stopping:
            need(service_permitted(unit, 'stop'), 'service stop denied: '+unit)
        need(service_permitted(unit, 'start'), 'service start denied: '+unit)


def finish_joint_services(tx):
    verify_joint_packages(tx)
    require_joint_policy(tx)
    if PENDING.exists():
        need(json.loads(contents(PENDING)) == joint_marker(tx), 'combined custody changed')
        write(IDLE_ENV, b'WSPRRYPI_UPGRADE_IDLE=1\n')
        if UNITS[0] not in tx['active']:
            write(SKIP_MAINTENANCE, b'1\n')
        subprocess.run(['systemctl','daemon-reload'], check=True)
        # Activate the new proxy rules before releasing recovery custody.
        if WEB in tx['targets'] and UNITS[2] in tx['active']:
            reload_apache()
        PENDING.unlink()
        sync(ROOT)
    for unit in tx['active']:
        if not unit_state(unit):
            need(service_permitted(unit, 'start'), 'service start denied: '+unit)
            subprocess.run(['systemctl','start',unit], check=True)
        verify_running_image(unit, Path('/usr/bin/wsprrypi'), starting=True)
    if UNITS[0] in tx['active']:
        confirm_maintenance_idle(wait=True)


def needs_module_reboot():
    # Linux cannot reverse modules_disabled=1 during this boot. A missing
    # binding, a failed route, or another package's marker proves nothing.
    switch = Path('/proc/sys/kernel/modules_disabled')
    return (switch.exists() and switch.read_bytes() == b'1\n' and
            any(not (Path('/sys/module')/name).exists()
                for name in ('rp1_route_controller', 'rp1_gpclk_dkms')))


def append_marker(path, line, *, create_only=False):
    safe_parent(path)
    flags = os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags, 0o644), 'a+b') as stream:
        info = os.fstat(stream.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1 and
             not info.st_mode & 0o022, 'unsafe reboot marker')
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        data = stream.read(1048577)
        need(len(data) <= 1048576, 'oversized reboot marker')
        if not (create_only and data) and line not in data.splitlines():
            stream.write((b'\n' if data and not data.endswith(b'\n') else b'') + line + b'\n')
            stream.flush()
            os.fsync(stream.fileno())


def report_recovery(message):
    print(message, file=sys.stderr)
    # APT captures stderr. The boot service already sends it to the journal.
    stream = os.fstat(2)
    if os.environ.get('JOURNAL_STREAM') != f'{stream.st_dev}:{stream.st_ino}':
        syslog.syslog(syslog.LOG_NOTICE, message)


def reboot_pending(system, tx):
    boot = system.boot()
    previous = tx.get('moduleRebootBoot')
    if previous != boot and not needs_module_reboot():
        return False
    if previous != boot:
        tx['moduleRebootBoot'] = boot
        write(RESUME_RECORD, json_bytes(tx))
    report_recovery('Wsprry Pi driver installed. This kernel cannot load the required RP1 module. '
                    'Transmission is off. An administrator must reboot with module loading available. '
                    'Wsprry Pi will retry automatically after reboot.')
    for path, line in ((REBOOT_NOTICE, b'module-loading-disabled'),
                       (REBOOT_MARKER, b'*** System restart required ***'),
                       (REBOOT_PACKAGES, DRIVER.encode())):
        try:
            if path == REBOOT_NOTICE:
                write(path, line + b'\n', 0o644)
            else:
                append_marker(path, line, create_only=path == REBOOT_MARKER)
        except (ValueError, OSError):
            report_recovery(f'Could not publish reboot notice at {path}.')
    return True


def driver_finish(tx):
    if tx['phase'] != 'held':
        return
    target = tx['targets'][DRIVER]
    status = run('dpkg-query','-W','-f=${Status} ${Version} ${Architecture}',DRIVER)
    installed = status == f"install ok installed {target['version']} {target['arch']}"
    if set(tx['configured']) != set(tx['targets']):
        for name in set(tx['targets']) - set(tx['configured']):
            item = tx['targets'][name]
            query = subprocess.run(['dpkg-query','-W','-f=${Status} ${Version} ${Architecture}',name],
                                   text=True, capture_output=True)
            # dpkg reports the outgoing package as unpacked before it runs
            # the incoming preinst. Rollback is not a successor witness.
            if name in tx['unpacked'] and query.returncode == 0 and query.stdout not in {
                    f"install ok {state} {item['version']} {item['arch']}" for state in
                    ('unpacked', 'half-configured', 'triggers-awaited', 'triggers-pending', 'installed')}:
                tx['unpacked'].remove(name)
                write(RESUME_RECORD, json_bytes(tx))
            need(query.stdout != f"install ok installed {item['version']} {item['arch']}",
                 f"missing {name} completion evidence; retry with apt --reinstall install {name}={item['version']}")
        return
    config = json.loads(contents(CONFIG))
    verify_enrollment(config)
    require_active_driver_policy(config)
    if tx.get('legacy', True) and not joint_application(tx['targets']):
        verify_script_station(config['predecessor'])
        legacy_services()
    else:
        application_ownership()
    need(installed, 'configured driver differs')
    if joint_application(tx['targets']):
        verify_joint_packages(tx)
    coordinator, system = driver_runtime()
    if joint_application(tx['targets']):
        # Starting the daemon can itself acquire the reconciliation lock.
        # Check custody before releasing the fence, then recheck under lock.
        verify_held_attempt(coordinator, tx)
        need(json.loads(contents(coordinator.PACKAGE_INTENT)) == tx['intent'],
             'combined handback lost provider intent')
        if PENDING.exists():
            joint_fence(tx)
            need(coordinator.takeover_phase() == 'package', 'combined handback lost package hold')
            tx['starting'] = True
            write(RESUME_RECORD, json_bytes(tx))
        else:
            need(tx.get('starting') is True, 'combined handback lost service fence')
        if 'predecessor' in tx:
            need(tx['predecessor'] == config['predecessor'], 'joint installer manifest changed')
            adopt_services(tx)
        finish_joint_services(tx)
        if UNITS[1] in tx['active']:
            # Type=simple is active before the daemon accepts observations.
            # Wait outside the route lock so startup can acquire it.
            system.installation_editing_state(allow_starting=True)
    with system.lock(wait=True):
        verify_held_attempt(coordinator, tx)
        write(coordinator.PACKAGE_APPLIED, json_bytes(tx['attempt']))
        if coordinator.takeover_phase() == 'package':
            coordinator.package_idle(system, tx['intent']['digest'], applied=True)
            if reboot_pending(system, tx):
                return
        coordinator.finish_package(system, Path(tx['state']), coordinator.package_provider, tx['intent'])
        if coordinator.takeover_phase() == 'complete':
            need(tx.get('restoring') is True, 'unexpected completed handback')
            rp1_selection(completed=True)
            if 'resumeSchedule' not in tx:
                coordinator.verify_completed_route(system, tx['station']['route'])
                if tx.get('suspended') is not None:
                    print('Scheduling handback interrupted. Check Operation before enabling.', file=sys.stderr)
            else:
                print('Scheduling handback already attempted. Check Operation for current status.', file=sys.stderr)
        else:
            rp1_selection()
            if not tx.get('restoring'):
                coordinator.verify_takeover_selection(system)
            finish_route(coordinator, system, tx)
            # Only this fresh route acknowledgement can mint a grant. Recovery
            # of an already completed route must never replay authorization.
            finish_schedule(coordinator, system, tx)
        if 'predecessor' in tx:
            complete_migration(tx)
        if joint_application(tx['targets']):
            record_packages(tx['targets'])
        os.rename(RESUME, RETIRED)
        sync(ROOT)
        clean_retired()


APPLICATION_RECEIPT = ROOT/'configured-application.json'


def running_matches(unit):
    pid = run('systemctl','show',unit,'--property=MainPID','--value')
    if not pid.isascii() or not pid.isdecimal() or int(pid) <= 1:
        return False
    try:
        # dpkg replaces the inode even for a byte-identical reinstall.
        return file_digest(Path('/proc')/pid/'exe') == file_digest(Path('/usr/bin/wsprrypi'))
    except FileNotFoundError:
        return False


SPLIT_RECEIPT = ROOT/'configured-packages.json'


def split_packages(targets):
    return (bool(targets) and set(targets) <= {CORE, WEB, 'wsprrypi'} and
            ('wsprrypi' not in targets or targets['wsprrypi']['arch'] == 'all'))


def inactive_provider():
    preflight = Path('/usr/libexec/rp1-gpclk-dkms/package_preflight.py')
    if (os.path.lexists('/var/lib/rp1-gpclk-dkms/provider-installation.json') or
            not os.path.lexists(preflight)):
        return False
    verify_file(preflight)
    return run('/usr/bin/python3', '-I', str(preflight), 'policy') == 'inactive'


def station_set(targets):
    # An inactive dependency can accompany a split station package set.
    return split_packages(targets) or (DRIVER in targets and inactive_provider() and
            (len(targets) == 1 or split_packages({k:v for k,v in targets.items() if k != DRIVER})))


def current_libraries(unit):
    # An earlier dependency update may already have replaced a loaded DSO.
    pid = run('systemctl', 'show', unit, '--property=MainPID', '--value')
    if not pid.isdecimal() or int(pid) <= 1:
        return False
    try:
        for line in (Path('/proc')/pid/'maps').read_text().splitlines():
            parts = line.split(None, 5)
            if len(parts) != 6 or 'x' not in parts[1] or not parts[5].startswith('/'):
                continue
            path = parts[5]
            if path.removesuffix(' (deleted)') == '/usr/bin/wsprrypi':
                continue  # running_matches compares executable bytes
            info = os.stat(path)
            if (info.st_ino != int(parts[4]) or
                    (os.major(info.st_dev), os.minor(info.st_dev)) != tuple(int(x, 16) for x in parts[3].split(':'))):
                return False
    except OSError:
        return False
    return True


def record_packages(targets):
    packages = {k:v for k,v in targets.items() if k != DRIVER}
    if WEB in packages:
        verify_file(PROXY)
        write(PROXY_RECEIPT, json_bytes(file_digest(PROXY)))
    if split_packages(packages) or (set(targets) == {DRIVER} and CORE in split_receipt()):
        receipt = {**split_receipt(), **packages}
        if DRIVER in targets:
            if inactive_provider():
                receipt[DRIVER] = targets[DRIVER]
            else:
                receipt.pop(DRIVER, None)
        write(SPLIT_RECEIPT, json_bytes(receipt))
    elif 'wsprrypi' in packages:
        write(APPLICATION_RECEIPT, json_bytes(packages['wsprrypi']))


def split_receipt():
    return json.loads(contents(SPLIT_RECEIPT)) if SPLIT_RECEIPT.exists() else {}


def identical_application(targets, active, *, configuring=False):
    split = station_set(targets)
    if set(targets) == {DRIVER}:
        # No application files are changing. Only a policy-confirmed inactive
        # provider can leave the station running. Recheck at each dpkg boundary.
        return split and all(running_matches(unit) and current_libraries(unit) for unit in active)
    if split:
        receipt = split_receipt()
        if any(receipt.get(name) != item for name, item in targets.items()):
            return False
    elif (set(targets) != {'wsprrypi'} or not APPLICATION_RECEIPT.exists() or
          contents(APPLICATION_RECEIPT) != json_bytes(targets['wsprrypi'])):
        return False
    allowed = {'install ok installed'}
    if configuring:
        allowed.update(('install ok unpacked', 'install ok half-configured'))
    for name, item in targets.items():
        try:
            status = run('dpkg-query','-W','-f=${Status} ${Version} ${Architecture}',name)
        except subprocess.CalledProcessError as error:
            if error.returncode == 1:
                return False  # Removed packages may still have a receipt.
            raise
        if status not in {f"{state} {item['version']} {item['arch']}" for state in allowed}:
            return False
    return all(running_matches(unit) and (not split or current_libraries(unit)) for unit in active)


def verify_station_hold(tx):
    kept = tx.get('unchanged', [])
    need(tx['phase'] == 'held' and [u for u in UNITS if unit_state(u)] == kept,
         'station hold lost')
    if kept:
        need(not tx['active'] and identical_application(tx['targets'], kept, configuring=True),
             'unchanged application no longer matches the running services')


def check_provider_transition(candidate):
    previous = subprocess.run(['dpkg-query','-W','-f=${Status}\n${Version}\n',DRIVER],
                              capture_output=True, text=True)
    need(previous.returncode in (0, 1), 'provider inventory failed')
    if previous.returncode == 1 or (previous.stdout == 'unknown ok not-installed\n\n' and not previous.stderr):
        return
    fields = previous.stdout.splitlines()
    need(len(fields) == 2 and fields[1].strip(), 'ambiguous provider inventory')
    status, version = fields
    need(status.endswith(' ok config-files') or
         not (re.match(r'^(?:[0-9]+:)?1[.]',version) and re.match(r'^(?:[0-9]+:)?2[.]',candidate)),
         'finish recovery and remove RP1 1.x through its original owner first')


def initial_provider_allowed(tx):
    # Reinstalling a retained station is not fresh provisioning. Recheck
    # the saved service authority before both admission and acceptance.
    return tx.get('newStation') is True or (
        tx.get('returningStation') is True and CORE in tx['targets']
        and DRIVER in tx['targets'] and CORE in removed_services())


def first_provider_command(action, tx, config):
    first = tx['firstProvider']
    need(initial_provider_allowed(tx) and re.fullmatch(r'first-[0-9a-f]{32}', first['directory'])
         and config['files'].get(str(FIRST_TOOL)) == FIRST_SHA
         and file_digest(FIRST_TOOL) == FIRST_SHA, 'unverified RP1 first-install tool')
    require_active_driver_policy(config)
    subprocess.run(['/usr/bin/python3', '-IB', FIRST_TOOL, action, ROOT/first['directory'],
                    first['plan'], tx['targets'][DRIVER]['sha']], check=True)


def first_provider_board(config):
    return (config['rp1'] != 'disabled' and not offline_image() and
            Path('/proc/device-tree/model').read_bytes().startswith(
                (b'Raspberry Pi 5', b'Raspberry Pi Compute Module 5')))


def eligible_provider(work, targets, lines):
    policy = incoming_provider_policy(work, targets, lines)
    verify_file(policy)
    result = run('/usr/bin/python3', '-IB', policy, 'policy')
    need(result in ('eligible', 'inactive'), 'unexpected first-install driver policy')
    return result == 'eligible'


def missing_provider_packages(packages):
    missing = []
    for package in packages:
        status = subprocess.run(['dpkg-query', '-W', '-f=${db:Status-Status}', package],
                                capture_output=True, text=True)
        need(status.returncode in (0, 1), 'cannot query prerequisite '+package)
        if status.returncode or status.stdout != 'installed':
            missing.append(package)
    return missing


def verify_build_tree(release):
    headers = Path('/usr/src')/('linux-headers-'+release)
    build = Path('/lib/modules')/release/'build'
    need(build.resolve() == headers.resolve() and (build/'Makefile').is_file(),
         'missing matching RP1 kernel build tree for '+release)


def bootstrap_provider(config):
    # Download only. The actual station transaction repeats authentication
    # and policy against the archives APT ultimately selects.
    with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
        work = Path(temporary)
        subprocess.run(['apt-get', 'download', DRIVER], cwd=work, check=True)
        lines = [str(path) for path in work.glob('*.deb')]
        targets = candidates(lines)
        need(set(targets) == {DRIVER}, 'missing RP1 policy archive')
        authenticate(targets, config)
        if not eligible_provider(work, targets, lines):
            return
    require_active_driver_policy(config)
    need(config['files'].get(str(FIRST_TOOL)) == FIRST_SHA and file_digest(FIRST_TOOL) == FIRST_SHA,
         're-enroll with the verified RP1 apt_first_install.py helper')
    need(not any(os.path.lexists(path) for path in (
        '/usr/libexec/rp1-gpclk-dkms/package_preflight.py',
        '/var/lib/rp1-gpclk-dkms/provider-installation.json',
        '/var/lib/rp1-gpclk-dkms/apt-handoff.json'))
        and not any(Path('/var/lib/wsprrypi').glob('rp1-apt-*.json')),
        'existing provider or unfinished RP1 recovery requires review')
    # Match the installer build requirements plus Git for release preparation.
    release = os.uname().release
    need(re.fullmatch(r'[0-9A-Za-z][0-9A-Za-z.+:~-]*', release), 'invalid running kernel release')
    packages = ('build-essential', 'dkms', 'device-tree-compiler', 'kmod', 'git', 'linux-headers-'+release)
    # Trixie armhf headers pull in versioned GCC, but RP1 invokes the unversioned driver.
    if config['arch'] == 'armhf':
        packages += ('gcc-aarch64-linux-gnu',)
    try:
        missing = missing_provider_packages(packages)
        if missing:
            subprocess.run(['apt-get', '-y', '--no-remove', 'install', *missing], check=True)
            remaining = missing_provider_packages(packages)
            need(not remaining, 'unconfigured RP1 prerequisites: '+', '.join(remaining))
        if config['arch'] == 'armhf':
            need(shutil.which('aarch64-linux-gnu-gcc'), 'missing aarch64-linux-gnu-gcc for RP1')
        verify_build_tree(release)
        subprocess.run(['dkms', 'status', '-m', DRIVER], check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise ValueError('DKMS prerequisite or inventory failed before station install: '+str(error)) from error


def check_bootstrap_station(config, profile):
    need(platform() == (config['suite'], config['arch']), 'station platform changed')
    need(not (config.get('predecessor') or installed_application() or removed_services()
              or PENDING.exists() or RESUME.exists()), 'fresh station required')
    application_ownership()
    check_fresh_station(config, developer_packages(profile))


def fresh_install(profile):
    # Explicit top-level operation only. Never hold the hook lock across APT.
    need(not os.environ.get('DPKG_FRONTEND_LOCKED') and not os.environ.get('DPKG_MAINTSCRIPT_PACKAGE'),
         'fresh install must run outside package transactions')
    config = json.loads(contents(CONFIG))
    verify_enrollment(config)
    check_bootstrap_station(config, profile)
    if first_provider_board(config):
        bootstrap_provider(config)
        need(json.loads(contents(CONFIG)) == config, 'enrollment changed during bootstrap')
        verify_enrollment(config)
        check_bootstrap_station(config, profile)
    subprocess.run(['apt-get', '-y', '--no-remove', 'install',
                    'wsprrypi' if profile == 'full' else CORE], check=True)


def prepare_first_provider(tx, config, lines):
    # Only a signed joint install with an absent provider may create ownership.
    if not initial_provider_allowed(tx) or not first_provider_board(config):
        return
    targets = tx['targets']
    if DRIVER not in targets:
        need(inactive_provider(), 'fresh RP1 requires a new provider in the same transaction')
        return
    with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
        if not eligible_provider(Path(temporary), targets, lines):
            return
    need(not os.path.lexists('/usr/libexec/rp1-gpclk-dkms/package_preflight.py'),
         'existing provider requires review')
    need(not any(Path('/var/lib/wsprrypi').glob('rp1-apt-*.json')),
         'complete RP1 retirement or recovery before reinstalling')
    require_active_driver_policy(config)
    need(config['files'].get(str(FIRST_TOOL)) == FIRST_SHA, 'enroll the RP1 first-install tool')
    state = ROOT/('first-'+uuid.uuid4().hex)
    state.mkdir(mode=0o700)
    try:
        # Use the incoming authenticated core, never a stale installer helper.
        archive = state/'core.deb'
        matches = [Path(line.rstrip('\n')) for line in lines
                   if file_digest(Path(line.rstrip('\n'))) == targets[CORE]['sha']]
        need(len(matches) == 1, 'missing first-install core archive')
        shutil.copyfile(matches[0], archive)
        need(file_digest(archive) == targets[CORE]['sha'], 'core archive changed')
        subprocess.run(['dpkg-deb','-x',archive,state/'core'], check=True)
        helper = state/'core/usr/lib/wsprrypi/rp1_gpclk_dkms_install.py'
        verify_file(helper)
        version = DRIVER_RELEASE.fullmatch(targets[DRIVER]['version'])
        need(version, 'unsupported initial RP1 release')
        subprocess.run(['/usr/bin/python3','-EsB',helper,'prepare','--state-dir',state,
                        '--source','release:v'+version[1],'--wsprry-source','release','--install','true'],check=True)
        tx['firstProvider'] = dict(directory=state.name,plan=json.loads(contents(state/'client.json'))['planSha256'])
        first_provider_command('admit', tx, config)
    except BaseException:
        shutil.rmtree(state)
        raise


def before(lines):
    lines = list(lines)
    targets = candidates(lines)
    if not targets:
        if not driver_record():
            return
        with lock():
            tx = driver_record()
            if tx:
                need((not lines or ('moduleRebootBoot' in tx and set(tx['configured']) == set(tx['targets'])))
                     and tx['phase'] == 'held' and set(tx['unpacked']) == set(tx['targets']),
                     'driver transaction requires its reviewed archive')
                verify_enrollment(json.loads(contents(CONFIG)))
        return
    with lock(), contextlib.ExitStack() as stack:
        config = json.loads(contents(CONFIG))
        authenticate(targets, config)
        validate_application_set(targets)
        if offline_image():
            need(CORE in targets and not config.get('predecessor') and
                 (PENDING.exists() or not os.path.lexists('/usr/bin/wsprrypi')),
                 'offline package transactions require a fresh station')
        if DRIVER in targets:
            check_provider_transition(targets[DRIVER]['version'])
        if CORE in targets and DRIVER in targets:
            version = targets[DRIVER]['version']
            need(all(subprocess.run(['dpkg','--compare-versions',version,op,bound]).returncode == 0
                     for op,bound in [('ge','2.0.1-1'),('lt','3~')]), 'incompatible station provider')
        driver = driver_record()
        need(not driver or 'moduleRebootBoot' not in driver, 'station driver recovery pending after reboot')
        if DRIVER in targets and not driver and os.path.lexists('/var/lib/rp1-gpclk-dkms/provider-installation.json'):
            try:
                receipt = json.loads(contents(Path('/var/lib/rp1-gpclk-dkms/provider-installation.json')))
            except ValueError as error:
                raise ValueError('invalid managed RP1 provider receipt') from error
            need(isinstance(receipt, dict) and receipt.get('client') == 'WsprryPi/WsprryPi' and
                 isinstance(receipt.get('runtime'), dict), 'unrecognized managed RP1 provider')
        incoming = None if driver else incoming_inactive_preflight(config, targets, lines, stack)
        if driver or (DRIVER in targets and incoming is None and (
                (config.get('predecessor') and not takeover_complete(config['predecessor'])) or
                os.path.lexists('/var/lib/rp1-gpclk-dkms/provider-installation.json'))):
            need(WEB not in targets or CORE in targets, 'combined web change requires matching core')
            need('wsprrypi' not in targets or CORE in targets or targets['wsprrypi']['arch'] != 'all',
                 'combined metapackage change requires matching core')
            driver_before(config, targets, lines, driver)
            return
        if PENDING.exists():
            tx = json.loads(contents(PENDING))
            need(tx.get('phase') != 'removing', 'finish removal first')
            need(all(tx['targets'].get(k)==v for k,v in targets.items()), 'different archives during interrupted upgrade')
        else:
            legacy = config.get('predecessor')
            if legacy is not None and takeover_complete(legacy):
                legacy = None
            if legacy is None and {CORE, WEB}.intersection(targets):
                need(not os.path.lexists('/usr/local/lib/wsprrypi/route_application.py'),
                     'script companion requires owner transition')
                need(not os.path.lexists('/var/lib/wsprrypi-controller-install'), 'controller station')
                if CORE in targets and not os.path.lexists('/usr/bin/wsprrypi'):
                    if CORE not in removed_services():
                        check_fresh_station(config, targets)
            if legacy is not None:
                verify_takeover_profile(targets, legacy)
                installer_provider = None
                if os.path.lexists('/var/lib/rp1-gpclk-dkms/apt-handoff.json'):
                    completed_route = verify_predecessor(legacy)
                else:
                    verify_script_station(legacy)
                    if str(RUNTIME/'runtime_reconcile.py') not in legacy:
                        scheduled = False
                        installer_provider = legacy_board_state(config['rp1'], incoming)
                    else:
                        coordinator, system = driver_runtime()
                        with system.lock(wait=True):
                            system.verify_takeover_installation()
                            scheduled = system.configuration()['transmit'] is True
                            installer_provider = installer_provider_state(config['rp1'], scheduled=scheduled)
                            if scheduled:
                                station = coordinator.capture_driver_intent(system, installer_provider['settings'])
                                need(station['schedule'] and station['schedule']['effective'] is True,
                                     'missing effective installer schedule')
                    completed_route = None
                if completed_route is not None or (installer_provider and installer_provider.get('route')):
                    require_active_driver_policy(config)
            else:
                application_ownership()
            # APT can configure previously unpacked packages without passing
            # their archive to this hook. Refuse a new grant in that state.
            states = run('dpkg-query','-W','-f=${binary:Package}\t${db:Status-Status}\t${db:Status-Eflag}\n')
            for line in states.splitlines():
                package, status, error = line.split('\t')
                need(status in ('installed','config-files','not-installed') and error=='ok',
                     f'outstanding dpkg work for {package}')
            if 'rp1-gpclk-dkms' in targets:
                preflight = Path('/usr/libexec/rp1-gpclk-dkms/package_preflight.py')
                if os.path.lexists(preflight):
                    verify_file(preflight)
                    result = json.loads(run('/usr/bin/python3','-I',str(preflight),'remove'))
                    need(result.get('status') == 'permitted', 'provider refuses external replacement')
            need(not RESUME.exists(), 'service restoration pending')
            executable = OLD_BINARY if legacy is not None else Path('/usr/bin/wsprrypi')
            tx = dict(targets=targets, phase='checking', active=[u for u in UNITS if unit_state(u, executable)], unpacked=[], configured=[])
            if legacy is None and CORE in targets and not os.path.lexists(executable):
                if CORE in removed_services():
                    tx['returningStation'] = True
                else:
                    tx['newStation'] = True
                prepare_first_provider(tx, config, lines)
            if legacy is not None:
                tx.update(predecessor=legacy, services=legacy_services(), completed_route=completed_route)
                if installer_provider is not None:
                    tx['installer_provider'] = installer_provider
                    if scheduled:
                        need(UNITS[1] in tx['active'], 'scheduled daemon stopped')
                        tx.update(applicationMigration=True, station=station)
            write(PENDING,json_bytes(tx))
        executable = OLD_BINARY if 'predecessor' in tx else Path('/usr/bin/wsprrypi')
        if tx['phase'] == 'checking':
            try:
                if 'predecessor' in tx:
                    confirm_selection_under_lock(tx, incoming)
                check_maintenance(unit_state(UNITS[0], executable), executable)
                unchanged = ('predecessor' not in tx and len(lines) == len(targets) and
                             identical_application(tx['targets'], tx['active']))
                if not unchanged and station_set(tx['targets']):
                    for unit in tx['active']:
                        need(service_permitted(unit, 'stop') and service_permitted(unit, 'start'),
                             f'host service policy prevents safe replacement of {unit}')
                if (not unchanged and 'predecessor' not in tx and station_set(tx['targets'])
                        and UNITS[1] in tx['active']):
                    capture_package_schedule(tx)
            except BaseException:
                PENDING.unlink()
                sync(ROOT)
                raise
            if unchanged:
                tx['unchanged'], tx['active'] = tx['active'], []
                tx['phase'] = 'held'
            else:
                tx['phase']='stopping'
            write(PENDING,json_bytes(tx))
        if tx['phase']=='stopping':
            for unit in reversed(UNITS):
                if unit_state(unit, executable):
                    subprocess.run(['systemctl','stop',unit],check=True)
            need(not any(unit_state(u, executable) for u in UNITS), 'station services still active')
            tx['phase']='retiring' if 'predecessor' in tx else 'held'
            write(PENDING,json_bytes(tx))
        if tx['phase']=='retiring':
            retire_station(tx)
            tx['phase']='held'
            write(PENDING,json_bytes(tx))
        verify_station_hold(tx)
        # New archive admission invalidates observations from an earlier unpack,
        # including an identical-version reinstall after a partial transaction.
        for stage in ('unpacked', 'configured'):
            tx[stage] = [name for name in tx[stage] if name not in targets]
        write(PENDING, json_bytes(tx))


def dpkg_before():
    # APT can run several dpkg processes, and a direct configure retry has
    # no APT archive callback. Recheck the live hold at both boundaries.
    if driver_record():
        with lock():
            tx = driver_record()
            config = json.loads(contents(CONFIG))
            verify_enrollment(config)
            require_active_driver_policy(config)
            need(tx and tx['phase'] == 'held', 'driver release incomplete')
            action = os.environ.get('DPKG_HOOK_ACTION')
            need(action == 'configure' or (action in ('unpack','install','triggers-only') and
                 os.environ.get('DPKG_FRONTEND_LOCKED') == 'true'), 'driver recovery requires APT or dpkg configuration')
            if joint_application(tx['targets']) and PENDING.exists():
                coordinator, _ = joint_custody_runtime(config, tx)
                joint_fence(tx)
                verify_held_attempt(coordinator, tx)
                need(coordinator.takeover_phase() == 'package' and
                     json.loads(contents(coordinator.PACKAGE_INTENT)) == tx['intent'],
                     'combined transaction lost provider custody')
                return
            coordinator, system = driver_runtime()
            verify_held_attempt(coordinator, tx)
            need(json.loads(contents(coordinator.PACKAGE_INTENT)) == tx['intent'],
                 'driver recovery lost provider custody')
            if 'moduleRebootBoot' in tx:
                # The station transaction is configured. Other packages may
                # now span separate unpack and configure calls under APT.
                need(set(tx['configured']) == set(tx['targets']), 'station configuration incomplete')
                coordinator.package_idle(system, tx['intent']['digest'], applied=True)
                return
            if tx.get('legacy', True):
                coordinator.require_isolated_dpkg()
            if coordinator.takeover_phase() in ('selection', 'complete'):
                need(set(tx['configured']) == set(tx['targets']) and action == 'configure', 'driver handback awaits final verification')
                if not tx.get('restoring'):
                    coordinator.verify_takeover_selection(system)
            else:
                coordinator.package_idle(system, tx['intent']['digest'])
        return
    if not PENDING.exists():
        return
    with lock():
        if PENDING.exists():
            tx = json.loads(contents(PENDING))
            need(not offline_image() or tx.get('newStation'), 'offline retry requires a fresh image')
            verify_enrollment(json.loads(contents(CONFIG)))
            if tx not in [dict(phase='removing', package=p) for p in (CORE, WEB, None)]:
                verify_station_hold(tx)


def progress(stream):
    # dpkg may start several processes per APT transaction. Only a matching
    # processing event from this invocation can acknowledge a status change.
    processing = {}
    for line in stream:
        parts = line.rstrip('\n').split(': ',2)
        if len(parts)!=3 or not (PENDING.exists() or RESUME_RECORD.exists()):
            continue
        kind, middle, last = parts
        if kind=='processing':
            processing[last.split(':')[0]] = middle
            continue
        if kind!='status':
            continue
        name = middle.split(':')[0]
        stage = {'unpacked':'unpacked','installed':'configured'}.get(last)
        # An upgrade can temporarily report the predecessor as unpacked,
        # then return to installed without ever configuring the successor.
        rollback = processing.get(name) in ('install','upgrade') and last in ('half-installed','installed','not-installed')
        if not rollback and (not stage or processing.get(name) not in (('install','upgrade') if stage=='unpacked' else ('configure',))):
            continue
        with lock():
            record = RESUME_RECORD if driver_record() else PENDING
            if not record.exists():
                continue
            tx = json.loads(contents(record))
            if tx['phase']!='held' or name not in tx['targets'] or (stage=='configured' and name not in tx['unpacked']):
                continue
            if rollback:
                if name in tx['unpacked']:
                    tx['unpacked'].remove(name)
                    if name in tx['configured']:
                        tx['configured'].remove(name)
                    write(record,json_bytes(tx))
                continue
            if stage=='unpacked' and name in tx['configured']:
                tx['configured'].remove(name)
            if name not in tx[stage]:
                tx[stage].append(name)
            write(record,json_bytes(tx))
    # The post-invoke hook owns service handback after dpkg has exited its work.


def clean_retired():
    if os.path.lexists(RETIRED):
        safe_parent(RETIRED/RESUME_RECORD.name)
        need({entry.name for entry in RETIRED.iterdir()} <= {IDLE_ENV.name, SKIP_MAINTENANCE.name, RESUME_RECORD.name},
             'unexpected files in retired package handback')
        if (RETIRED/RESUME_RECORD.name).exists() and 'moduleRebootBoot' in json.loads(contents(RETIRED/RESUME_RECORD.name)):
            if REBOOT_NOTICE.exists():
                verify_file(REBOOT_NOTICE)
                REBOOT_NOTICE.unlink()
                sync(REBOOT_NOTICE.parent)
            report_recovery('Wsprry Pi driver recovery finished. ' +
                            ('Check the transmitter route in Setup.' if (REBOOT_NOTICE.parent/'route').exists()
                             else 'Provider verification completed.'))
        for entry in (IDLE_ENV, SKIP_MAINTENANCE, RESUME_RECORD):
            (RETIRED/entry.name).unlink(missing_ok=True)
        RETIRED.rmdir()
        sync(ROOT)


def finish(*, boot_only=False):
    if not any(path.exists() for path in (PENDING, RESUME, RETIRED)):
        return
    with lock():
        clean_retired()
        driver = driver_record()
        if boot_only and not (driver and 'moduleRebootBoot' in driver):
            return
        if driver:
            if 'moduleRebootBoot' in driver and not boot_only:
                if driver['moduleRebootBoot'] == Path('/proc/sys/kernel/random/boot_id').read_text().strip():
                    reboot_pending(driver_runtime()[1], driver)
                return
            try:
                driver_finish(driver)
            except Exception:
                if boot_only:
                    write(REBOOT_NOTICE, b'provider-unverified\n', 0o644)
                    report_recovery('Wsprry Pi could not verify RP1 recovery after reboot. Check the service log.')
                raise
            return
        pending = PENDING.exists()
        if not pending and not RESUME.exists():
            return
        tx = json.loads(contents(PENDING if pending else RESUME_RECORD))
        if 'inactiveProvider' in tx:
            # Recovery after submission must also revalidate the driver package.
            need(not pending and 'resumeSchedule' in tx and tx.get('packageSchedule') is True
                 and DRIVER not in tx['targets'] and CORE in tx['targets'] and inactive_provider(),
                 'unexpected passive provider handback')
            tx['targets'][DRIVER] = tx.pop('inactiveProvider')
            tx['configured'].append(DRIVER)
            tx['unpacked'].append(DRIVER)
        need(not offline_image() or tx.get('newStation'), 'offline completion requires a fresh image')
        if tx['phase'] != 'held':
            return
        if set(tx['configured']) != set(tx['targets']):
            # A crash can separate native dpkg state from its status logger.
            # The installed version alone cannot prove an identical reinstall.
            missing = sorted(set(tx['targets']) - set(tx['configured']))
            installed = all(subprocess.run(
                ['dpkg-query','-W','-f=${Status} ${Version} ${Architecture}',name],
                capture_output=True,text=True).stdout ==
                f"install ok installed {tx['targets'][name]['version']} {tx['targets'][name]['arch']}"
                for name in missing)
            need(not installed, 'missing dpkg completion evidence; retry the reviewed archives with apt-get --reinstall install ' +
                 ' '.join(f"{name}={tx['targets'][name]['version']}" for name in missing))
            return
        verify_enrollment(json.loads(contents(CONFIG)))
        for name, item in tx['targets'].items():
            value = run('dpkg-query','-W','-f=${Status} ${Version} ${Architecture}',name)
            need(value == f"install ok installed {item['version']} {item['arch']}",
                 f'configured package changed during handback: {name}')
        application_ownership()
        if pending and 'firstProvider' in tx:
            first_provider_command('accept', tx, json.loads(contents(CONFIG)))
        if 'unchanged' in tx:
            verify_station_hold(tx)
        if 'predecessor' in tx:
            if pending or not tx.get('applicationMigration'):
                confirm_selection_under_lock(tx)
            adopt_services(tx)
        if 'wsprrypi' in tx['targets'] or tx['active']:
            need(Path('/usr/bin/wsprrypi').is_file(), 'configured station executable missing')
        for unit in tx['active']:
            unit_state(unit)
        if UNITS[1] in tx['active']:
            write(IDLE_ENV, b'WSPRRYPI_UPGRADE_IDLE=1\n')
            if UNITS[0] not in tx['active']:
                # Starting the backend pulls its Wants= maintenance dependency.
                write(SKIP_MAINTENANCE, b'1\n')
        if pending:
            if WEB in tx['targets'] and UNITS[2] in tx['active']:
                reload_apache()
            write(RESUME_RECORD,json_bytes(tx))
            PENDING.unlink()
            sync(ROOT)
        if os.path.lexists(REMOVED):
            restore_removed(tx)
        if tx.get('newStation'):
            subprocess.run(['/usr/bin/python3', '-EsB', '/usr/lib/wsprrypi/provision.py', 'start'], check=True)
        for unit in tx['active']:
            if not unit_state(unit):
                if station_set(tx['targets']):
                    need(service_permitted(unit, 'start'), f'host service policy prevents restart of {unit}')
                subprocess.run(['systemctl','start',unit],check=True)
            need(unit_state(unit), f'service did not become active: {unit}')
            verify_running_image(unit, Path('/usr/bin/wsprrypi'), starting=True)
        if UNITS[0] in tx['active']:
            confirm_maintenance_idle(wait=True)
        if SKIP_MAINTENANCE.exists():
            need(not unit_state(UNITS[0]), 'previously inactive maintenance service started')
        if tx.get('packageSchedule') is True:
            finish_package_schedule(tx)
        if tx.get('applicationMigration') is True:
            coordinator, system = driver_runtime()
            system.installation_editing_state()
            with system.lock(wait=True):
                finish_schedule(coordinator, system, tx)
        if 'predecessor' in tx:
            complete_migration(tx)
        # Publish handback once. A crash cannot expose jobs with stale service
        # policy or lose idle startup while a restart is still outstanding.
        # Fresh installs can also carry the inactive RP1 dependency.
        record_packages(tx['targets'])
        os.rename(RESUME, RETIRED)
        sync(ROOT)
        clean_retired()


APPLICATION = (CORE, WEB, 'wsprrypi')
# A same-second selection change can leave APT's on-disk package cache
# apparently current. Always read dpkg selections afresh around hold changes.
MARK = ('apt-mark', '-o', 'Dir::Cache::pkgcache=', '-o', 'Dir::Cache::srcpkgcache=')
HOLD_RECORD = ROOT/'developer-holds.json'


def developer_packages(profile):
    need(profile in ('core','full'), 'invalid developer profile')
    return APPLICATION if profile == 'full' else (CORE,)


def installed_application():
    versions = {}
    for name in APPLICATION:
        result = subprocess.run(['dpkg-query', '-W', '-f=${db:Status-Status} ${Version}', name],
                                capture_output=True, text=True)
        need(result.returncode in (0, 1), 'cannot query '+name)
        if result.returncode == 1:
            continue
        status, version = result.stdout.split()
        if status == 'installed':
            versions[name] = version
        else:
            need(status in ('config-files', 'not-installed'), 'unfinished package: '+name)
    return versions


def developer_state(*, removing=False):
    config = json.loads(contents(CONFIG))
    verify_enrollment(config)
    blocked = (RESUME, DRIVER_DRAFT) if removing else (PENDING, RESUME, DRIVER_DRAFT)
    need(not any(os.path.lexists(p) for p in blocked), 'finish package recovery first')
    return config


def hold_identity():
    # dpkg does not record who set a hold. Even an unhold/re-hold of the
    # same version must invalidate permission to release it automatically.
    info = Path('/var/lib/dpkg/status').stat()
    return [info.st_dev, info.st_ino, info.st_ctime_ns, file_digest(CONFIG)]


def change_developer_holds(profile, version, release=False):
    packages = developer_packages(profile)
    with lock():
        developer_state()
        expected = dict.fromkeys(packages, version)
        need(installed_application() == expected, 'installed application set or version changed')
        receipt = split_receipt()
        need(all(receipt.get(name, {}).get('version') == version for name in expected),
             'missing local package admission receipt')
        held = set(run(*MARK, 'showhold').splitlines())
        if release:
            record = json.loads(contents(HOLD_RECORD))
            owned = record['owned']
            need(record['installed'] == expected and record['identity'] == hold_identity() and
                 isinstance(owned, list) and owned and set(owned) <= set(packages) & held,
                 'hold ownership changed, leaving holds intact')
            subprocess.run([*MARK, 'unhold', *owned], check=True)
            need(set(run(*MARK, 'showhold').splitlines()) == held - set(owned),
                 'unexpected hold change')
            HOLD_RECORD.unlink()
            sync(ROOT)
            return
        need(not os.path.lexists(HOLD_RECORD), 'review existing developer holds first')
        owned = sorted(set(packages) - held)
        if not owned:
            return
        # An interrupted or competing selection change must never create
        # authority to undo an administrator's hold.
        result = subprocess.run([*MARK, 'hold', *owned], check=True,
                                env={**os.environ, 'LC_ALL':'C'}, text=True, stdout=subprocess.PIPE)
        print(result.stdout, end='')
        need(set(result.stdout.splitlines()) == {name+' set on hold.' for name in owned},
             'uncertain hold ownership, review selections manually')
        identity = hold_identity()
        need(set(run(*MARK, 'showhold').splitlines()) == held | set(owned),
             'hold selections changed, review selections manually')
        need(installed_application() == expected, 'application changed while setting holds')
        need(hold_identity() == identity, 'dpkg status or enrollment changed while setting holds')
        write(HOLD_RECORD, json_bytes(dict(installed=expected, owned=owned, identity=identity)))


REMOVED = ROOT/'removed-services.json'
PROXY_RECEIPT = ROOT/'managed-proxy.json'
PROXY = Path('/etc/wsprrypi/apache-proxy.conf')
AUTHORITY = Path('/var/lib/wsprrypi/application-state/authority.json')


def removed_services():
    if not os.path.lexists(REMOVED):
        return {}
    value = json.loads(contents(REMOVED))
    need(value and set(value) <= {CORE, WEB}, 'invalid removal record')
    for name, record in value.items():
        expected = set((*UNITS[:2], 'wsprrypi-log.service') if name == CORE else UNITS[2:])
        need(all(set(x) == {'enabled','active'} and all(type(flag) is bool for flag in x.values())
                 for x in record['services'].values()), 'invalid saved service policy')
        need(set(record['services']) == expected and record['authority'] == file_digest(AUTHORITY),
             'retained station changed')
    return value


def removal_preflight():
    developer_state(removing=True)
    setup = Path('/var/lib/wsprrypi/hardware-setup.json')
    if os.path.lexists(setup):
        need(json.loads(contents(setup)) == {'phase':'complete'}, 'finish station provisioning first')
    for path in (RETIRED, HOLD_RECORD, REBOOT_NOTICE, Path('/var/lib/wsprrypi/rp1-apt-takeover.json')):
        need(not os.path.lexists(path), 'resolve holds or recovery before removal')


@contextlib.contextmanager
def removal_barrier(package=None):
    marker = json_bytes(dict(phase='removing', package=package))
    retry = os.path.lexists(PENDING)
    if retry:
        need(contents(PENDING) == marker, 'finish package recovery first')
    removal_preflight()
    if not retry:
        write(PENDING, marker)
    started = False
    try:
        if unit_state(UNITS[0]):
            confirm_maintenance_idle(wait=True)
        else:
            check_maintenance(False)
        if package:
            remove_check(package, preview=True)
            if package == CORE:
                need(not os.path.lexists(VENDOR/UNITS[2]), 'remove station web first')
        started = True
        yield
    finally:
        # A retry must never open a startup window. Only postrm can
        # release the durable marker after prerm begins teardown.
        if not (package and (started or retry)):
            PENDING.unlink()
            sync(ROOT)


def enablement(unit):
    link = OLD_UNITS/'multi-user.target.wants'/unit
    if os.path.lexists(link):
        need(link.is_symlink() and link.resolve() == VENDOR/unit, 'foreign enablement: '+unit)
        return link
    return None


def require_retired_runtime():
    # Removing core would strand the provider's authenticated companion.
    record = Path('/var/lib/rp1-gpclk-dkms/provider-installation.json')
    message = 'retire the RP1 runtime through its owner before removing wsprrypi-core'
    need(not os.path.lexists('/etc/rp1-gpclk-dkms/runtime-controller.json'), message)
    if os.path.lexists(record):
        ownership = json.loads(contents(record))
        need(isinstance(ownership, dict) and 'runtime' not in ownership, message)


def remove_check(name, *, preview=False, prepare_rp1=False):
    need(not prepare_rp1 or (preview and name == CORE), 'invalid RP1 removal preview')
    if name == CORE and not prepare_rp1:
        require_retired_runtime()
    verify_file(AUTHORITY)
    removed = removed_services()
    units = UNITS[:2] if name == CORE else UNITS[2:]
    services = {}
    for unit in units:
        active = unit_state(unit)
        if active:
            need(running_matches(unit), 'running image changed: '+unit)
            need(service_permitted(unit, 'stop'), 'service stop denied: '+unit)
        fragment = run('systemctl', 'show', unit, '--property=FragmentPath', '--value')
        need(fragment == '/dev/null' or Path(fragment).resolve() == VENDOR/unit, 'foreign unit: '+unit)
        services[unit] = dict(enabled=bool(enablement(unit)), active=active)
    if name == CORE:
        extra = 'wsprrypi-log.service'
        need(run('systemctl','show','wsprrypi-rp1-reconcile.service','--property=ActiveState','--value')
             in ('inactive','failed'), 'finish RP1 reconciliation first')
        active = unit_state(extra, Path('/usr/bin/wsprrypi-log'))
        fragment = run('systemctl','show',extra,'--property=FragmentPath','--value')
        need(fragment == '/dev/null' or Path(fragment).resolve() == VENDOR/extra, 'foreign log service')
        if active:
            verify_running_image(extra, Path('/usr/bin/wsprrypi-log'))
            need(service_permitted(extra,'stop'), 'logging stop denied')
        services[extra] = dict(enabled=bool(enablement(extra)), active=active)
        units = (*units, extra)
    if name == WEB:
        link = Path('/etc/apache2/conf-enabled/wsprrypi.conf')
        if os.path.lexists(link):
            need(link.is_symlink() and link.resolve() == Path('/etc/apache2/conf-available/wsprrypi.conf'),
                 'foreign Apache integration')
        verify_file(PROXY)
        if os.path.lexists(link) and subprocess.run(['systemctl','is-active','--quiet','apache2.service']).returncode == 0:
            need(service_permitted('apache2.service','reload'), 'Apache reload denied')
            subprocess.run(['apache2ctl','configtest'], check=True)
        need(file_digest(PROXY) == json.loads(contents(PROXY_RECEIPT)), 'foreign proxy')
    elif not preview:
        need(not os.path.lexists(VENDOR/UNITS[2]), 'remove station web first')
    if preview:
        return services
    # Save the original service choices before any stop, including on retry.
    removed.setdefault(name, dict(authority=file_digest(AUTHORITY), services=services))
    write(REMOVED, json_bytes(removed))
    for unit in reversed(units):
        if services[unit]['active']:
            subprocess.run(['systemctl','stop',unit], check=True)
        need(not unit_state(unit, service_binary(unit)), 'service still running: '+unit)
        link = enablement(unit)
        if link:
            link.unlink()
            sync(link.parent)
    if name == CORE:
        check_maintenance(False)
    elif os.path.lexists(link := Path('/etc/apache2/conf-enabled/wsprrypi.conf')):
        link.unlink()
        sync(link.parent)
        reload_apache()


def reload_apache():
    if subprocess.run(['systemctl','is-active','--quiet','apache2.service']).returncode == 0:
        need(service_permitted('apache2.service','reload'), 'Apache reload denied')
        subprocess.run(['apache2ctl','configtest'], check=True)
        subprocess.run(['systemctl','reload','apache2.service'], check=True)


def prepare_station_retirement(services):
    # RP1 restores a previously running application after releasing its route.
    # Stop it first under the station startup barrier, retaining reinstall policy.
    need(not os.path.lexists(RESUME), 'finish station handback before RP1 retirement')
    verify_enrollment(json.loads(contents(CONFIG)))
    need(contents(PENDING) == json_bytes(dict(phase='removing', package=None)),
         'station removal barrier missing')
    helper = Path('/usr/lib/wsprrypi/rp1_gpclk_dkms_install.py')
    checksums = run('dpkg-query','--control-show',CORE,'md5sums')
    for path in (helper, helper.with_name('rp1-provider-requirements.json')):
        verify_application_member(path, checksums, CORE)
    _, system = package_runtime()
    need(system.configuration()['transmit'] is False, 'disable transmission before RP1 removal')
    daemon = UNITS[1]
    if services[daemon]['active']:
        removed = removed_services()
        if CORE not in removed:
            removed[CORE] = dict(authority=file_digest(AUTHORITY), services=services)
            write(REMOVED, json_bytes(removed))
        subprocess.run(['systemctl','stop',daemon], check=True)
    need(not unit_state(daemon), 'daemon still active before RP1 retirement')
    return helper


def retire_station_runtime(helper):
    # The RP1 client rejects any pending APT marker. Keep the station lock
    # across both phases, but end the stop barrier before calling the owner.
    daemon = UNITS[1]
    need(not unit_state(daemon), 'daemon active before RP1 retirement')
    subprocess.run(['/usr/bin/python3','-EsB',str(helper),'prepare-runtime-removal'], check=True)
    need(not unit_state(daemon), 'daemon restarted during RP1 retirement')
    require_retired_runtime()


def remove_station(web_only, *, prepare_rp1=False):
    need(not (web_only and prepare_rp1), 'RP1 retirement requires full station removal')
    installed = installed_application()
    need(CORE in installed and (not web_only or WEB in installed), 'profile not installed')
    selected = [p for p in APPLICATION if p in installed and (not web_only or p != CORE)]
    need(not set(installed).intersection(run(*MARK, 'showhold').splitlines()), 'review package holds first')
    command = ['apt-get', '-y', 'remove', *selected]
    plan = run('env','LC_ALL=C', *command[:1], '-s', *command[1:])
    removals = re.findall(r'^Remv (\S+)', plan, re.M)
    need(set(removals) == set(selected) and not re.search(r'^Inst ', plan, re.M), 'unexpected APT transaction')
    with lock():
        with removal_barrier():
            need(installed_application() == installed, 'station changed during removal planning')
            application_ownership()
            if WEB in installed:
                remove_check(WEB, preview=True)
            if not web_only:
                services = remove_check(CORE, preview=True, prepare_rp1=prepare_rp1)
                if prepare_rp1:
                    helper = prepare_station_retirement(services)
        if prepare_rp1:
            retire_station_runtime(helper)
    if web_only:
        subprocess.run(['apt-mark','manual',CORE], check=True)
    subprocess.run(command, check=True)


def removal_hook(action, name):
    expected = 'prerm' if action == 'remove-check' else 'postrm'
    need(os.environ.get('DPKG_MAINTSCRIPT_NAME') == expected and
         os.environ.get('DPKG_MAINTSCRIPT_PACKAGE') == name, 'expected package maintainer script')
    with lock():
        if action == 'remove-check':
            with removal_barrier(name):
                remove_check(name)
            return
        if action == 'remove-finish':
            # Debian may retry postrm after a signal. Never clear another
            # operation's hold, even if a removal receipt is still present.
            need(name in removed_services(), 'missing retained service choices')
            if os.path.lexists(PENDING):
                need(contents(PENDING) == json_bytes(dict(phase='removing', package=name)), 'different transaction pending')
                PENDING.unlink()
                sync(ROOT)
            packages = split_receipt()
            for package in (name,'wsprrypi'):
                packages.pop(package, None)
            if name == CORE:
                packages.pop(DRIVER, None)
            if packages:
                write(SPLIT_RECEIPT, json_bytes(packages))
            else:
                SPLIT_RECEIPT.unlink(missing_ok=True)
        if action == 'purge-finish':
            developer_state()
            if name == WEB and os.path.lexists(PROXY):
                verify_file(PROXY)
                need(file_digest(PROXY) == json.loads(contents(PROXY_RECEIPT)), 'foreign proxy')
                PROXY.unlink()
                PROXY_RECEIPT.unlink(missing_ok=True)
            if name == CORE:
                progress = Path('/var/lib/wsprrypi/hardware-setup.json')
                if os.path.lexists(progress) and json.loads(contents(progress)) == {'phase':'complete'}:
                    progress.unlink()
        subprocess.run(['systemctl','daemon-reload'], check=True)


def service_binary(unit):
    return Path('/usr/bin/wsprrypi-log' if unit == 'wsprrypi-log.service' else '/usr/bin/wsprrypi')


def restore_returning_route(tx, services):
    # A same-boot reinstall can reuse a completed reboot checkpoint. Only
    # the provider's new neutral installation can authorize this handback.
    if not (tx.get('returningStation') and 'firstProvider' in tx
            and services[UNITS[1]]['active'] and unit_state(UNITS[1])):
        return
    coordinator, system = package_runtime()
    if system.backend(wait_for_backend=True) != 'rp1-gpclk':
        return
    if system.installation_editing_state() not in ('ready', 'output_recovery'):
        return
    journal = system.activation_journal('activation.json')
    if (journal and journal.get('phase') == 'complete-neutral'
            and journal['plan']['bootId'] == system.boot()
            and coordinator.initial_route_pending(system, journal, system.ownership()['runtime'])):
        print(coordinator.restore_installation(system))


def restore_removed(tx):
    removed = removed_services()
    for name in (CORE, WEB):
        if name not in removed or name not in tx['targets']:
            continue
        for unit, policy in removed[name]['services'].items():
            if run('systemctl','show',unit,'--property=LoadState','--value') == 'masked':
                continue
            if policy['enabled'] and not enablement(unit):
                subprocess.run(['systemctl','enable',unit], check=True)
            if policy['active'] and service_permitted(unit,'start') and not unit_state(unit, service_binary(unit)):
                subprocess.run(['systemctl','start',unit], check=True)
                verify_running_image(unit, service_binary(unit), starting=True)
        if name == CORE:
            restore_returning_route(tx, removed[name]['services'])
        if name == WEB:
            reload_apache()
        del removed[name]
    if removed:
        write(REMOVED, json_bytes(removed))
    elif REMOVED.exists():
        REMOVED.unlink()
        sync(ROOT)


def official_version(local, version, suite):
    # Stay on the same release channel. Channel selection belongs to enrollment.
    suffix = r'\+' + re.escape(suite)
    base = r'[0-9]+\.[0-9]+\.[0-9]+(?:~(rc|beta|dev)[.][0-9.]+)?-[0-9]+'
    origin = re.fullmatch(base + suffix + r'\.local[0-9]+', local)
    # The archive can append a positive suite revision, e.g. +bookworm.1.
    target = re.fullmatch(base + suffix + r'(?:\.[1-9][0-9]*)?', version)
    need(origin and target and bool(origin[1]) == bool(target[1]), 'different release channel or suite')
    need(subprocess.run(['dpkg','--compare-versions',version,'gt',local]).returncode == 0,
         'official return cannot downgrade')


def check_successor(binary, work):
    # Native admission may write. Give it an isolated online SQLite snapshot
    # including committed WAL frames, never the running station's data files.
    import sqlite3
    source = AUTHORITY.parent
    snapshot = work/'snapshot'
    snapshot.mkdir(mode=0o700)
    authority = contents(AUTHORITY)
    (snapshot/AUTHORITY.name).write_bytes(authority)
    for path in source.glob('source-*'):
        (snapshot/path.name).write_bytes(contents(path))
    databases = list(source.glob('generation-*/state.sqlite3'))
    need(databases, 'missing application database')
    for db in databases:
        verify_file(db)
        directory = snapshot/db.parent.name
        directory.mkdir(mode=0o700)
        for path in db.parent.iterdir():
            if path.name.startswith('state.sqlite3'):
                continue
            if path.name == 'configuration.pi-recurrence-progress':
                safe_parent(path/'entry')
                (directory/path.name).mkdir(mode=0o700)
                for entry in path.iterdir():
                    (directory/path.name/entry.name).write_bytes(contents(entry))
            else:
                (directory/path.name).write_bytes(contents(path))
        (directory/db.name).touch(mode=0o600)
        with contextlib.closing(sqlite3.connect(db.as_uri()+'?mode=ro', uri=True)) as live, \
                contextlib.closing(sqlite3.connect(directory/db.name)) as copy:
            live.backup(copy)
            need(copy.execute('PRAGMA integrity_check').fetchall() == [('ok',)], 'invalid application database')
    for path in snapshot.rglob('*'):
        if path.is_file():
            path.chmod(0o600)
    need(contents(AUTHORITY) == authority, 'station changed during verification')
    # The admission singleton binds a local port. Isolate that port as
    # well as the database, keeping the real daemon and its schedule live.
    subprocess.run(['systemd-run','--quiet','--wait','--pipe','--collect',
                    '-p','PrivateNetwork=yes','-p','PrivateDevices=yes','-p','ProtectSystem=strict',
                    '-p','BindPaths='+str(snapshot)+':'+str(source),
                    '-p','ReadWritePaths='+str(source), binary, '--check-state',
                    '--state-directory', source], timeout=120, check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)


def official_return(profile, version):
    config = developer_state()
    packages = developer_packages(profile)
    installed = installed_application()
    need(set(installed) == set(packages) and len(set(installed.values())) == 1, 'preserve installed package set')
    local = installed[CORE]
    official_version(local, version, config['suite'])
    application_ownership()
    held = set(run(*MARK, 'showhold').splitlines()) & set(packages)
    if held or os.path.lexists(HOLD_RECORD):
        need(os.path.lexists(HOLD_RECORD), 'administrator hold, leaving selections unchanged')
        record = json.loads(contents(HOLD_RECORD))
        need(held and record['identity'] == hold_identity() and record['installed'] == installed
             and set(record['owned']) == held, 'administrator or uncertain hold')
    specs = [p+'='+version for p in packages]
    options = ['--no-install-recommends','--no-remove']
    plan = run('env','LC_ALL=C','apt-get','-s',*options,'install',*specs)
    need(set(re.findall(r'^Inst (\S+)', plan, re.M)) == set(packages) and
         not re.search(r'^Remv ',plan,re.M), 'unexpected resolver plan')
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        work = Path(tmp)
        subprocess.run(['apt-get','download',*specs], cwd=tmp, check=True)
        archives = sorted(work.glob('*.deb'))
        targets = candidates(map(str, archives))
        need(set(targets) == set(packages) and all(i['version'] == version for i in targets.values()),
             'missing exact application set')
        validate_application_set(targets)
        authenticate(targets, config)
        core, = [p for p in archives if file_digest(p) == targets[CORE]['sha']]
        subprocess.run(['dpkg-deb','-x',core,work/'candidate'], check=True)
        check_successor(work/'candidate/usr/bin/wsprrypi', work)
        need(installed_application() == installed and developer_state() == config, 'station changed')
        if held:
            change_developer_holds(profile, local, release=True)
        try:
            subprocess.run(['apt-get','-y',*options,'-o','APT::Get::allow-change-held-packages=false',
                            'install',*archives], check=True)
        except subprocess.CalledProcessError:
            if held and installed_application() == installed:
                change_developer_holds(profile, local)
            raise
    developer_state()
    need(installed_application() == dict.fromkeys(packages, version), 'official return incomplete')


def developer_action(action, profile, version, hold=False):
    if action == 'developer-return':
        return official_return(profile, version)
    config = developer_state()
    suite = config['suite']
    need(re.fullmatch(r'[0-9][a-zA-Z0-9.+:~-]*\+' + re.escape(suite) + r'\.local[0-9]+', version),
         'expected an exact local version for '+suite)
    if action == 'developer-install':
        packages = developer_packages(profile)
        installed = installed_application()
        need(not os.path.lexists(HOLD_RECORD), 'review existing developer holds first')
        if installed:
            need(set(installed) == set(packages), 'preserve the installed profile')
            held = set(run(*MARK, 'showhold').splitlines())
            for name, current in installed.items():
                need(current == version or name not in held, 'administrator hold prevents replacing '+name)
                need(subprocess.run(['dpkg','--compare-versions',version,'ge',current]).returncode == 0,
                     'local installation cannot downgrade')
        else:
            need(config['web'] == ('enabled' if profile == 'full' else 'disabled'),
                 'preserve the enrolled profile')
        # Use normal authenticated enrollment and its transaction hooks.
        # Never pass an override for held packages or permit removal.
        subprocess.run(['apt-get', '-y', '--no-install-recommends', '--no-remove',
                        '-o', 'APT::Get::allow-change-held-packages=false', 'install',
                        *(p+'='+version for p in packages)], check=True)
        developer_state()
        need(installed_application() == dict.fromkeys(packages, version), 'installation incomplete')
        if not hold:
            return
    change_developer_holds(profile, version, release=action == 'developer-unhold')


def main():
    need(os.geteuid()==0,'root required')
    parser=argparse.ArgumentParser()
    commands=parser.add_subparsers(dest='action', required=True)
    commands.add_parser('fresh-install').add_argument('--profile', choices=('core','full'), required=True)
    enroll=commands.add_parser('enroll')
    enroll.add_argument('--repo', required=True)
    enroll.add_argument('--key', type=Path)
    enroll.add_argument('--fingerprint')
    enroll.add_argument('--rp1-predecessor-manifest',type=Path,help='root-owned reviewed SHA-256 manifest for the installer binary and service fragments')
    enroll.add_argument('--archive-keyring',type=Path)
    enroll.add_argument('--archive-sha256')
    enroll.add_argument('--channel',choices=CHANNELS)
    enroll.add_argument('--insights-channel',choices=CHANNELS)
    enroll.add_argument('--web', choices=('enabled','disabled','preserve'))
    enroll.add_argument('--rp1', choices=('auto','disabled','preserve'))
    for name in ('before','status','finish','boot-finish','dpkg-before','dpkg-finish'):
        commands.add_parser(name)
    for action in ('developer-install', 'developer-hold', 'developer-unhold', 'developer-return'):
        developer = commands.add_parser(action)
        developer.add_argument('--profile', choices=('core', 'full'), required=True)
        developer.add_argument('--version', required=True)
        if action == 'developer-install':
            developer.add_argument('--hold', action='store_true')
    commands.add_parser('remove-web')
    commands.add_parser('remove-station').add_argument('--prepare-rp1', action='store_true')
    hooks = ('remove-check', 'remove-finish', 'purge-finish')
    for action in hooks:
        commands.add_parser(action).add_argument('package', choices=(CORE, WEB))
    args=parser.parse_args()
    if args.action == 'fresh-install':
        return fresh_install(args.profile)
    if args.action in ('remove-web','remove-station'):
        return remove_station(args.action == 'remove-web', prepare_rp1=getattr(args, 'prepare_rp1', False))
    if args.action in hooks:
        return removal_hook(args.action, args.package)
    if args.action.startswith('developer-'):
        return developer_action(args.action, args.profile, args.version, getattr(args, 'hold', False))
    if args.action=='enroll':
        enrollment(args.repo,args.key,args.fingerprint,args.web,args.rp1,
                   json.loads(contents(args.rp1_predecessor_manifest)) if args.rp1_predecessor_manifest else None,
                   args.archive_keyring,args.archive_sha256,args.channel,args.insights_channel)
    elif args.action=='before':
        before(sys.stdin)
    elif args.action=='dpkg-before':
        dpkg_before()
    elif args.action=='status':
        progress(sys.stdin)
    elif args.action == 'boot-finish':
        finish(boot_only=True)
    elif args.action == 'finish' or not os.environ.get('DPKG_FRONTEND_LOCKED'):
        finish()


if __name__=='__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit('WsprryPi package transaction refused: '+str(error))
