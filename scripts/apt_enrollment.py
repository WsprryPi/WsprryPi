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
import stat
import shutil
import subprocess
import sys
import tempfile
import time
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
DRIVER_DRAFT = ROOT/'driver-preparation.json'
COORDINATOR = Path('/usr/local/lib/wsprrypi-apt/rp1_coordinator.py')
RUNTIME = Path('/usr/local/lib/wsprrypi')
CONFIG = ROOT/'enrollment.json'
TOOL = Path('/usr/local/lib/wsprrypi-apt/enrollment.py')
KEY = Path('/etc/apt/keyrings/wsprrypi.gpg')
SOURCE = Path('/etc/apt/sources.list.d/wsprrypi.sources')
APT = Path('/etc/apt/apt.conf.d/92wsprrypi-admission')
DPKG = Path('/etc/dpkg/dpkg.cfg.d/92wsprrypi-admission')
UNITS = ('wsprrypi-maintenance.service', 'wsprrypi.service', 'wsprrypi-web.service')
OLD_BINARY = Path('/usr/local/bin/wsprrypi')
OLD_UNITS = Path('/etc/systemd/system')
VENDOR = Path('/usr/lib/systemd/system')
PREDECESSOR = (OLD_BINARY, *(OLD_UNITS/unit for unit in UNITS))
NAMES = {'wsprrypi', 'rp1-gpclk-dkms'}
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


def platform():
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


def verify_application_member(path, checksums):
    verify_file(path)
    owner = run('dpkg-query','-S',path)
    need(owner in (f'wsprrypi: {path}', f'wsprrypi:{run("dpkg","--print-architecture")}: {path}'),
         f'package ownership unresolved for {path}')
    expected = [line.split()[0] for line in checksums.splitlines()
                if line.split(maxsplit=1)[-1] == str(path).lstrip('/')]
    need(expected == [file_digest(path, 'md5')], f'installed file differs from its package: {path}')


def application_ownership():
    # Script-managed prerelease installations have a separate one-time handoff.
    # Ordinary enrollment may claim only fresh paths or the application package.
    installed = subprocess.run(['dpkg-query','-W','-f=${db:Status-Status}','wsprrypi'],
                               capture_output=True, text=True)
    need(installed.returncode in (0,1), 'cannot inspect application package status')
    if installed.stdout == 'installed':
        binary = Path('/usr/bin/wsprrypi')
        verify_file(binary)
        need(os.access(binary, os.X_OK), 'installed station binary is not executable')
    checksums = run('dpkg-query','--control-show','wsprrypi','md5sums') if installed.stdout == 'installed' else ''
    members = {line.split(maxsplit=1)[-1] for line in checksums.splitlines()}
    for path in (OLD_BINARY, OLD_BINARY.with_name('wsprrypi_debug'), Path('/usr/bin/wsprrypi'),
                 *(VENDOR/unit for unit in UNITS)):
        if os.path.lexists(path) or str(path).lstrip('/') in members:
            verify_application_member(path, checksums)


def rp1_selection():
    station = Path('/var/lib/wsprrypi')
    ticket = json.loads(contents(Path('/var/lib/rp1-gpclk-dkms/apt-handoff.json')))
    receipt = json.loads(contents(Path('/var/lib/rp1-gpclk-dkms/provider-installation.json')))
    runtime = json.dumps(receipt.pop('runtime'),sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
    need(ticket.get('successor') == receipt and ticket.get('runtimeSha256') == hashlib.sha256(runtime).hexdigest()
         and run('dpkg-query','-W','-f=${Status} ${Version}','rp1-gpclk-dkms') ==
         'install ok installed ' + receipt['manifest']['debianVersion'], 'released provider identity changed')
    intent = json.loads(contents(station/'rp1-apt-package-complete.json'))
    need(ticket['phase'] == 'complete' and intent == {'state':ticket['state'], 'digest':ticket['plan']}
         and json.loads(contents(station/'rp1-apt-takeover.json')) == 'selection'
         and not os.path.lexists(station/'rp1-apt-handback.json'), 'RP1 takeover requires completed release and pending selection')


def confirm_selection_under_lock():
    # PENDING already denies new switches. Wait for any previously admitted
    # selection using the same lock as the confirmed operator worker.
    fd = os.open('/run/lock/wsprrypi-rp1-reconcile.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        need(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600
             and info.st_nlink == 1, 'unsafe RP1 reconciliation lock')
        fcntl.flock(fd, fcntl.LOCK_EX)
        rp1_selection()
        helper = Path('/usr/local/lib/wsprrypi/runtime_reconcile.py')
        verify_file(helper)
        need(run('/usr/bin/python3','-EsB',str(helper),'verify-takeover-selection') == 'neutral',
             'station did not confirm neutral RP1 hardware')
    finally:
        os.close(fd)


def verify_predecessor(manifest):
    rp1_selection()
    verify_script_station(manifest)


def verify_script_station(manifest):
    need(isinstance(manifest,dict) and set(manifest) == {str(p) for p in PREDECESSOR},
         'expected exact installer binary and three service identities')
    for path in PREDECESSOR:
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


def legacy_services():
    result = {}
    for unit in UNITS:
        fragment = run('systemctl','show',unit,'--property=FragmentPath','--value')
        need(fragment == str(OLD_UNITS/unit), f'unrecognized predecessor fragment for {unit}')
        enabled = subprocess.run(['systemctl','is-enabled',unit],capture_output=True,text=True).stdout.strip()
        need(enabled in ('enabled','disabled'), f'unrecognized service policy for {unit}')
        link = OLD_UNITS/'multi-user.target.wants'/unit
        need((link.is_symlink() and link.resolve() == OLD_UNITS/unit) if enabled == 'enabled'
             else not os.path.lexists(link), f'custom enablement for {unit}')
        if unit_state(unit, OLD_BINARY):
            verify_running_image(unit, OLD_BINARY)
        result[unit] = {'enabled':enabled, 'arguments':service_arguments(unit, OLD_BINARY)}
    return result


def retire_predecessor(manifest):
    for path in PREDECESSOR:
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
    for unit, previous in tx['services'].items():
        enabled = previous['enabled']
        vendor = VENDOR/unit
        verify_file(vendor)
        need(run('dpkg-query','-S',vendor) == f'wsprrypi: {vendor}', f'unowned package unit: {unit}')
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
    for unit, expected in tx['services'].items():
        fragment = run('systemctl','show',unit,'--property=FragmentPath','--value')
        need(Path(fragment).resolve() == VENDOR/unit, f'local service shadows {unit}')
        actual = subprocess.run(['systemctl','is-enabled',unit],capture_output=True,text=True).stdout.strip()
        need(actual == expected['enabled'], f'package service enablement differs: {unit}')
        need(service_arguments(unit, Path('/usr/bin/wsprrypi')) == expected['arguments'],
             f'package service arguments changed: {unit}')
        unit_state(unit)


def enrollment(repo, key, fingerprint, web=None, rp1=None, predecessor=None):
    suite, arch = platform()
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
    fingerprint = fingerprint.upper()
    need(re.fullmatch('[A-F0-9]{40}|[A-F0-9]{64}', fingerprint), 'invalid primary fingerprint')
    with tempfile.TemporaryDirectory() as home:
        gpg = ['gpg','--homedir',home,'--batch','--no-options']
        subprocess.run([*gpg,'--import',str(key)], check=True)
        listing = run(*gpg,'--with-colons','--fingerprint','--list-keys').splitlines()
        primary = [listing[i+1].split(':')[9] for i,line in enumerate(listing) if line.startswith('pub:') and listing[i+1].startswith('fpr:')]
        need(primary == [fingerprint], 'repository primary key fingerprint mismatch')
        keyring = subprocess.check_output([*gpg,'--export',fingerprint])
    source = f'Types: deb\nURIs: {repo}\nSuites: {suite}\nComponents: main\nArchitectures: {arch}\nSigned-By: {KEY}\n'
    program = f'/usr/bin/python3 -EsB {TOOL}'
    files = {TOOL: Path(__file__).read_bytes(), KEY:keyring,
             APT:f'DPkg::Pre-Install-Pkgs {{ "{program} before"; }};\nDPkg::Post-Invoke {{ "{program} finish"; }};\n'.encode(),
             DPKG:f'pre-invoke={program} dpkg-before\nstatus-logger={program} status\npost-invoke={program} dpkg-finish\n'.encode()}
    if predecessor is not None:
        entry = Path(__file__)
        coordinator_source = COORDINATOR if entry == TOOL else entry.with_name('runtime_reconcile.py')
        files[COORDINATOR] = coordinator_source.read_bytes()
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
    config['files'] = {str(path): hashlib.sha256(data).hexdigest()
                       for path, data in {**files, SOURCE: source.encode()}.items()}
    files[CONFIG] = json_bytes(config)
    files[SOURCE] = source.encode()
    with lock():
        need(not PENDING.exists() and not RESUME.exists(), 'package recovery pending')
        for path,data in files.items():
            if os.path.lexists(path):
                mode = 0o600 if path == CONFIG else 0o644
                need(contents(path) == data and stat.S_IMODE(path.stat().st_mode) == mode,
                     f'conflicting enrollment file {path}')
        # Activate the source last. An interrupted enrollment can repeat the same inputs.
        for path,data in files.items():
            if path == SOURCE:
                subprocess.run(['systemctl','daemon-reload'], check=True)
            if not path.exists():
                write(path, data, 0o600 if path == CONFIG else 0o644)


def candidates(lines):
    targets = {}
    for name in lines:
        path = Path(name.rstrip('\n'))
        need(path.is_absolute(), 'invalid APT archive stream')
        package = run('dpkg-deb','-f',path,'Package')
        if package in NAMES:
            need(package not in targets, 'duplicate protected package')
            sha = file_digest(path)
            targets[package] = dict(version=run('dpkg-deb','-f',path,'Version'), arch=run('dpkg-deb','-f',path,'Architecture'), sha=sha)
    return targets


def verify_enrollment(config):
    need(config['machine'] == Path('/etc/machine-id').read_text().strip(), 'station identity changed')
    for filename, expected in config['files'].items():
        path = Path(filename)
        verify_file(path)
        need(file_digest(path) == expected and stat.S_IMODE(path.stat().st_mode) == 0o644,
             f'enrollment file changed: {path}')


def authenticate(targets, config):
    verify_enrollment(config)
    prefix = config['repo'].replace('file:///', 'file:/') + '/dists/' + config['suite'] + '/main/binary-'
    indexes = run('apt-get','indextargets','--format','$(URI) $(FILENAME) $(TRUSTED)','Identifier: Packages')
    allowed = set()
    for line in indexes.splitlines():
        uri, filename, trusted = line.rsplit(' ',2)
        if trusted != 'yes' or uri != prefix + config['arch'] + '/Packages':
            continue
        data = run('/usr/lib/apt/apt-helper','cat-file',filename)
        for paragraph in data.split('\n\n'):
            fields = dict(line.split(': ',1) for line in paragraph.splitlines() if ': ' in line and not line.startswith(' '))
            name = fields.get('Package')
            if name in targets and (fields.get('Version'),fields.get('Architecture'),fields.get('SHA256')) == tuple(targets[name][k] for k in ('version','arch','sha')):
                allowed.add(name)
    need(allowed == set(targets), 'archive is absent from the enrolled authenticated package index')


def unit_state(unit, executable=Path('/usr/bin/wsprrypi')):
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
        if unit == UNITS[0]:
            need(argv[1:] == ['--maintenance-worker','--role','pi'], 'unrecognized maintenance role')
        if unit == UNITS[2]:
            need(argv[1:] == ['--web-service'], 'unrecognized web service role')
    return props['ActiveState'] == 'active'


def confirm_maintenance_idle(executable=Path('/usr/bin/wsprrypi'), *, wait=False):
    verify_file(executable)
    deadline = time.monotonic() + 10
    while True:
        try:
            response = subprocess.check_output([executable,'--maintenance','package-idle'], text=True, timeout=5)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if not wait or time.monotonic() >= deadline:
                raise
            time.sleep(0.2)
            continue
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


def driver_runtime():
    # The enrolled coordinator owns APT sequencing. The installed application
    # owns its service and verifies the running executable and startup worker.
    for name in ('runtime_reconcile.py', 'route_application.py', 'rp1_gpclk_dkms_install.py'):
        verify_file(RUNTIME/name)
    sys.path[:0] = [str(COORDINATOR.parent), str(RUNTIME)]
    import rp1_coordinator as coordinator
    import runtime_reconcile as installed
    return coordinator, installed.Linux()


def prepare_driver_plan(state, version):
    match = re.fullmatch(r'(\d+\.\d+\.\d+)-[0-9]+', version)
    need(match, 'provider candidate has no supported release tag')
    helper = RUNTIME/'rp1_gpclk_dkms_install.py'
    verify_file(helper)
    subprocess.run(['/usr/bin/python3','-EsB',str(helper),'prepare','--state-dir',str(state),
                    '--source','release:v'+match[1],'--wsprry-source','release','--install','true'], check=True)


def driver_record():
    if RESUME_RECORD.exists():
        record = json.loads(contents(RESUME_RECORD))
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


def driver_before(config, targets, archives, tx):
    need(set(targets) == {DRIVER} and len(archives) == 1, 'first managed driver installation requires an isolated archive')
    verify_script_station(config['predecessor'])
    legacy_services()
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
            need(system.ownership() is not None, 'script station has no attributable RP1 runtime')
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
                tx = dict(driver=True, state=str(state), targets=targets, phase='checking', unpacked=[], configured=[])
                staging.mkdir(mode=0o700)
                write(staging/RESUME_RECORD.name, json_bytes(tx))
                os.rename(staging, RESUME)
                sync(ROOT)
            finally:
                finish_driver_draft(coordinator, driver_record())
        need(tx['targets'] == targets, 'different driver archive during recovery')
        need(not tx['configured'], 'driver is configured; finish handback with dpkg --configure -a')
        state = Path(tx['state'])
        try:
            if tx['phase'] == 'checking':
                check_maintenance(unit_state(UNITS[0], OLD_BINARY), OLD_BINARY)
            tx.update(phase='releasing', unpacked=[], configured=[])
            write(RESUME_RECORD, json_bytes(tx))
            archive_sha = targets[DRIVER]['sha']
            intent, release = coordinator.prepare_package(system, state, coordinator.package_provider, archive_sha)
        except Exception:
            # The station lock excludes concurrent takeover. Before the first
            # durable intent there is no ownership to recover and a corrected
            # candidate can be admitted. After intent, preserve all evidence.
            if driver_unstarted(coordinator):
                discard_driver_review(tx)
            raise
        need(release is not None and release[1] == archive_sha, 'driver release differs from the admitted archive')
        attempt = coordinator.begin_attempt(system, intent, archive_sha)
        coordinator.package_archives(system, archives)
        tx.update(phase='held', intent=intent, attempt=attempt)
        write(RESUME_RECORD, json_bytes(tx))


def driver_finish(tx):
    if tx['phase'] != 'held':
        return
    target = tx['targets'][DRIVER]
    status = run('dpkg-query','-W','-f=${Status} ${Version} ${Architecture}',DRIVER)
    installed = status == f"install ok installed {target['version']} {target['arch']}"
    if tx['configured'] != [DRIVER]:
        need(not installed, 'missing driver completion evidence; retry the reviewed archive with apt --reinstall install '+DRIVER)
        return
    config = json.loads(contents(CONFIG))
    verify_enrollment(config)
    require_active_driver_policy(config)
    verify_script_station(config['predecessor'])
    legacy_services()
    need(installed, 'configured driver differs')
    coordinator, system = driver_runtime()
    with system.lock(wait=True):
        attempt = tx['attempt']
        for path in (coordinator.PACKAGE_ATTEMPT, coordinator.PACKAGE_SEEN):
            need(json.loads(contents(path)) == attempt, 'driver archive witness differs')
        write(coordinator.PACKAGE_APPLIED, json_bytes(attempt))
        coordinator.finish_package(system, Path(tx['state']), coordinator.package_provider, tx['intent'])
        rp1_selection()
        coordinator.verify_takeover_selection(system)
        os.rename(RESUME, RETIRED)
        sync(ROOT)
        clean_retired()


def before(lines):
    lines = list(lines)
    targets = candidates(lines)
    if not targets:
        if not driver_record():
            return
        with lock():
            tx = driver_record()
            if tx:
                need(not lines and tx['phase'] == 'held' and tx['unpacked'] == [DRIVER],
                     'driver transaction requires its reviewed archive')
                verify_enrollment(json.loads(contents(CONFIG)))
        return
    with lock():
        config = json.loads(contents(CONFIG))
        authenticate(targets, config)
        driver = driver_record()
        if driver or (DRIVER in targets and config.get('predecessor') and not takeover_complete(config['predecessor'])):
            driver_before(config, targets, lines, driver)
            return
        if 'rp1-gpclk-dkms' in targets:
            need(not os.path.lexists('/var/lib/rp1-gpclk-dkms/provider-installation.json'),
                 'managed RP1 provider must complete its owning release before unpack')
        if PENDING.exists():
            tx = json.loads(contents(PENDING))
            need(all(tx['targets'].get(k)==v for k,v in targets.items()), 'different archives during interrupted upgrade')
        else:
            legacy = config.get('predecessor')
            if legacy is not None and takeover_complete(legacy):
                legacy = None
            if legacy is not None:
                need(set(targets) == {'wsprrypi'}, 'complete provider release before application takeover')
                verify_predecessor(legacy)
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
            if legacy is not None:
                tx.update(predecessor=legacy, services=legacy_services())
            write(PENDING,json_bytes(tx))
        executable = OLD_BINARY if 'predecessor' in tx else Path('/usr/bin/wsprrypi')
        if tx['phase'] == 'checking':
            try:
                if 'predecessor' in tx:
                    confirm_selection_under_lock()
                check_maintenance(unit_state(UNITS[0], executable), executable)
            except BaseException:
                PENDING.unlink()
                sync(ROOT)
                raise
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
            retire_predecessor(tx['predecessor'])
            tx['phase']='held'
            write(PENDING,json_bytes(tx))
        need(tx['phase']=='held' and not any(unit_state(u) for u in UNITS), 'station hold lost')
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
            coordinator, system = driver_runtime()
            coordinator.require_isolated_dpkg()
            if coordinator.takeover_phase() == 'selection':
                need(tx['configured'] == [DRIVER] and action == 'configure', 'driver handback awaits final verification')
                coordinator.verify_takeover_selection(system)
            else:
                coordinator.package_idle(system, tx['intent']['digest'])
        return
    if not PENDING.exists():
        return
    with lock():
        if PENDING.exists():
            tx = json.loads(contents(PENDING))
            verify_enrollment(json.loads(contents(CONFIG)))
            need(tx['phase'] == 'held' and not any(unit_state(u) for u in UNITS),
                 'dpkg requires a held, inactive station')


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
        if not stage or processing.get(name) not in (('install','upgrade') if stage=='unpacked' else ('configure',)):
            continue
        with lock():
            record = RESUME_RECORD if driver_record() else PENDING
            if not record.exists():
                continue
            tx = json.loads(contents(record))
            if name not in tx['targets'] or tx['phase']!='held' or (stage=='configured' and name not in tx['unpacked']):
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
        for entry in (IDLE_ENV, SKIP_MAINTENANCE, RESUME_RECORD):
            (RETIRED/entry.name).unlink(missing_ok=True)
        RETIRED.rmdir()
        sync(ROOT)


def finish():
    if not any(path.exists() for path in (PENDING, RESUME, RETIRED)):
        return
    with lock():
        clean_retired()
        driver = driver_record()
        if driver:
            driver_finish(driver)
            return
        pending = PENDING.exists()
        if not pending and not RESUME.exists():
            return
        tx = json.loads(contents(PENDING if pending else RESUME_RECORD))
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
        if 'predecessor' in tx:
            confirm_selection_under_lock()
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
            write(RESUME_RECORD,json_bytes(tx))
            PENDING.unlink()
            sync(ROOT)
        for unit in tx['active']:
            if not unit_state(unit):
                subprocess.run(['systemctl','start',unit],check=True)
            need(unit_state(unit), f'service did not become active: {unit}')
            if 'predecessor' in tx:
                verify_running_image(unit, Path('/usr/bin/wsprrypi'), starting=True)
        if UNITS[0] in tx['active']:
            confirm_maintenance_idle(wait=True)
        if SKIP_MAINTENANCE.exists():
            need(not unit_state(UNITS[0]), 'previously inactive maintenance service started')
        if 'predecessor' in tx:
            for path in PREDECESSOR:
                old = retained(path)
                if os.path.lexists(old):
                    verify_file(old)
                    need(file_digest(old) == tx['predecessor'][str(path)], f'retained file changed: {old}')
                    old.unlink()
                    sync(old.parent)
            write(ROOT/'rp1-application-takeover.json', json_bytes(tx['predecessor']))
        # Publish handback once. A crash cannot expose jobs with stale service
        # policy or lose idle startup while a restart is still outstanding.
        os.rename(RESUME, RETIRED)
        sync(ROOT)
        clean_retired()


def main():
    need(os.geteuid()==0,'root required')
    parser=argparse.ArgumentParser()
    commands=parser.add_subparsers(dest='action', required=True)
    enroll=commands.add_parser('enroll')
    enroll.add_argument('--repo', required=True)
    enroll.add_argument('--key', type=Path, required=True)
    enroll.add_argument('--fingerprint', required=True)
    enroll.add_argument('--rp1-predecessor-manifest',type=Path,help='root-owned reviewed SHA-256 manifest for the installer binary and service fragments')
    enroll.add_argument('--web', choices=('enabled','disabled','preserve'))
    enroll.add_argument('--rp1', choices=('auto','disabled','preserve'))
    for name in ('before','status','finish','dpkg-before','dpkg-finish'):
        commands.add_parser(name)
    args=parser.parse_args()
    if args.action=='enroll':
        enrollment(args.repo,args.key,args.fingerprint,args.web,args.rp1,
                   json.loads(contents(args.rp1_predecessor_manifest)) if args.rp1_predecessor_manifest else None)
    elif args.action=='before':
        before(sys.stdin)
    elif args.action=='dpkg-before':
        dpkg_before()
    elif args.action=='status':
        progress(sys.stdin)
    elif args.action == 'finish' or not os.environ.get('DPKG_FRONTEND_LOCKED'):
        finish()


if __name__=='__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit('WsprryPi package transaction refused: '+str(error))
