#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Application-owned, idle-only RP1 reboot reconciliation through public plans.

The worker runs in its own systemd service because provider activation stops and
restarts WsprryPi. Provider journals prove history, never persisted route policy.
"""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import uuid

import route_application as companion
import rp1_gpclk_dkms_install as installer

OWNERSHIP = Path('/var/lib/rp1-gpclk-dkms/provider-installation.json')
CHECKPOINT = Path('/var/lib/wsprrypi/rp1-runtime-reconcile.json')
HOLD = CHECKPOINT.with_name('rp1-apt-takeover.json')
HANDED_BACK = CHECKPOINT.with_name('rp1-apt-handback.json')
ENVIRONMENT = Path('/run/wsprrypi-rp1/startup.env')
LOCK = Path('/run/lock/wsprrypi-rp1-reconcile.lock')
EXTERNAL_SELECTION = CHECKPOINT.with_name('si5351-selection.json')
BINDING = Path('/etc/rp1-gpclk-dkms/runtime-controller.json')
SCHEMA = 'wsprrypi-rp1-reboot-reconcile-v1'
require = installer.require


class ReconciliationBusy(Exception):
    """Another application-owned reconciliation already holds the lock."""


def strict_json(data):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, 'duplicate JSON key')
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=pairs)


def validate_checkpoint(value):
    require(isinstance(value, dict) and set(value) ==
        {'schema', 'bootId', 'bindingSha256', 'route', 'activationPlanSha256', 'phase'},
        'invalid reboot reconciliation checkpoint')
    require(value['schema'] == SCHEMA and value['phase'] in ('pending', 'complete'),
            'unsupported reboot reconciliation checkpoint')
    uuid.UUID(value['bootId'])
    require(value['route'] in (None, 'gpio4', 'gpio20'), 'invalid saved reboot route')
    for name in ('bindingSha256', 'activationPlanSha256'):
        require(isinstance(value[name], str) and installer.SHA256.fullmatch(value[name]),
                'invalid reboot checkpoint identity')
    return value


class Linux:
    def __init__(self):
        self.runner = installer.Runner(False)

    def inspect_service_command(self):
        companion.inspect_service_command()

    def backend(self, *, wait_for_backend=False):
        return companion.state(wait_for_backend=wait_for_backend)['backend']

    def installation_editing_state(self, *, allow_starting=False):
        # Type=simple can be active before the local administrator socket opens.
        deadline = time.monotonic() + 10
        while True:
            remaining = deadline - time.monotonic()
            require(remaining > 0, 'application setup state unavailable')
            result = subprocess.run([str(companion.BINARY), '--settings', 'read'],
                                    stdin=subprocess.DEVNULL, capture_output=True,
                                    timeout=min(5, remaining), check=False)
            if result.returncode != 3:
                result.check_returncode()
                view = strict_json(result.stdout)
                require(isinstance(view, dict) and view.get('schema') == 'advanced-settings/1' and view.get('role') == 'pi',
                        'unexpected application settings readback')
                state = view.get('editing')
                if allow_starting and state == 'starting':
                    return state
                if state != 'starting':
                    require(state in ('ready', 'output_recovery', 'setup_required', 'stopping',
                                      'storage_recovery', 'configuration_recovery'),
                            'unexpected application editing state')
                    return state
            time.sleep(0.25)

    def bootstrap_capable(self):
        companion.inspect_service()
        require(b'WSPRRYPI_RP1_REBOOT_IDLE' in companion.trusted(companion.BINARY)[0],
                'application lacks separate reboot-idle startup support')

    def ownership(self):
        if not OWNERSHIP.exists() and not OWNERSHIP.is_symlink():
            return None
        captured = strict_json(companion.trusted(OWNERSHIP)[0])
        require(isinstance(captured, dict), 'provider ownership is not an object')
        repository = captured.get('repository')
        require(repository == installer.REPOSITORY,
                'provider ownership repository is not allowlisted')
        # Startup follows existing ownership, never installer defaults or
        # repository discovery. Keep the installer invocation's authority intact.
        record, unused, reason = installer.load_ownership_record(OWNERSHIP, repository=repository)
        require(record is not None, 'cannot prove provider ownership: '+str(reason))
        require(record == captured, 'provider ownership changed during startup inspection')
        if 'runtime' not in record:
            return None
        identity=installer.provider_identity()
        installer.validate_consumer_provider({
            'identity': identity,
            'channel': record['channel'], 'version': record.get('productVersion'),
            'manifest': record.get('manifest'),
        }, repository=repository)
        raw, unused = companion.trusted(BINDING)
        binding = strict_json(raw)
        runtime = record['runtime']
        require(binding.get('uapiSha256')==identity['uapiSha256'], 'runtime UAPI differs from consumer requirements')
        require(installer.sha256_bytes(raw) == runtime['bindingSha256'] and
                binding['sourceCommit'] == runtime['sourceCommit'] and
                binding['productVersion'] == runtime['productVersion'] and
                binding['artifactSetSha256'] == runtime['artifactSetSha256'] and
                binding['kernel'] == os.uname().release,
                'runtime binding differs from application ownership')
        # Authenticate code and imports before invoking the privileged facade.
        for path, expected in {**binding['files'], **binding['externalFiles']}.items():
            require(installer.sha256_bytes(companion.trusted(Path(path))[0]) == expected,
                    'bound runtime file changed: '+path)
        return record

    def boot(self):
        return Path('/proc/sys/kernel/random/boot_id').read_text().strip()

    def activation_journal(self, name='activation.json'):
        try:
            raw = companion.trusted(Path('/var/lib/rp1-gpclk-dkms/runtime-admin') / name)[0]
        except FileNotFoundError:
            return None
        return strict_json(raw)

    def configuration(self):
        value = companion.state()
        return {key: value[key] for key in ('backend', 'route', 'transmit')}

    def checkpoint(self):
        try:
            raw, info = companion.trusted(CHECKPOINT)
        except FileNotFoundError:
            return None
        require(stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
                'unsafe reboot checkpoint')
        return validate_checkpoint(strict_json(raw))

    def save(self, value):
        self.checkpoint()  # Refuse to replace foreign or malformed evidence.
        installer.secure_record_parent(CHECKPOINT)
        installer.atomic_json(CHECKPOINT, validate_checkpoint(value))

    def call(self, operation, arguments=()):
        value = installer.runtime_call(self.runner, installer.RUNTIME_PROVIDER,
            operation, arguments, {'activation_required', 'neutral_ready', 'exact_ready',
                                  'recovery_required', 'conflict'})
        require(value.get('contract') == installer.RUNTIME_READINESS_CONTRACT,
                'provider readiness contract differs')
        return value

    def verify_takeover_installation(self):
        self.bootstrap_capable()
        require(os.fsencode(HOLD) in companion.trusted(companion.BINARY)[0],
                'installed executable lacks the persistent RP1 takeover inhibit')
        pid = self.service_pid()
        if pid:
            require(pid > 1 and os.path.samefile(f'/proc/{pid}/exe', companion.BINARY),
                    'running service still uses a different executable')
        installed = Path('/usr/local/lib/wsprrypi/runtime_reconcile.py')
        require(companion.trusted(installed)[0] == companion.trusted(Path(__file__).resolve())[0],
                'installed startup worker differs from takeover worker')
        pre = subprocess.check_output(['/usr/bin/systemctl', 'show', 'wsprrypi.service',
            '--property=ExecStartPre', '--value'], text=True, timeout=10)
        require('argv[]=/usr/bin/python3 ' + str(installed) + ' prepare ;' in pre,
                'installed service does not run the takeover-aware startup worker')

    def quiesce_for_takeover(self):
        self.bootstrap_capable()
        service = self.service()
        require(service['ActiveState'] == 'active' and service['LoadState'] == 'loaded' and
                service['UnitFileState'] not in ('masked', 'masked-runtime'),
                'refusing to change stopped or masked service policy')
        # ExecStartPre reads the durable hold. The restarted daemon observes its
        # existing idle startup contract and releases the old process's lease.
        subprocess.run(['/usr/bin/systemctl', 'try-restart', 'wsprrypi.service'], check=True, timeout=90)
        self.backend(wait_for_backend=True)

    def release_route(self, route):
        subprocess.run(['/usr/bin/python3', '-EsB', '/usr/lib/rp1-gpclk-dkms/runtime_route_client.py',
                        'remove', route, '--execute'], check=True, timeout=90)

    def service_pid(self):
        return int(subprocess.check_output(
            ['/usr/bin/systemctl', 'show', 'wsprrypi.service', '--property=MainPID', '--value'],
            text=True, timeout=10))

    def service(self):
        raw = subprocess.check_output(['/usr/bin/systemctl', 'show', 'wsprrypi.service',
            '--property=ActiveState,LoadState,UnitFileState'], text=True, timeout=10)
        return dict(line.split('=', 1) for line in raw.splitlines())

    def environment(self, idle):
        # systemd creates this root-owned RuntimeDirectory before ExecStartPre.
        companion.trusted(Path(__file__))
        installer.secure_record_parent(ENVIRONMENT)
        if ENVIRONMENT.exists() or ENVIRONMENT.is_symlink():
            companion.trusted(ENVIRONMENT)
        fd, name = tempfile.mkstemp(prefix='.startup-', dir=ENVIRONMENT.parent)
        try:
            with os.fdopen(fd, 'wb') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(b'WSPRRYPI_RP1_REBOOT_IDLE=1\n' if idle else b'')
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, ENVIRONMENT)
        finally:
            if os.path.exists(name): os.unlink(name)

    @contextlib.contextmanager
    def lock(self, wait=False, existing_only=False):
        flags = os.O_NOFOLLOW | os.O_NONBLOCK | (os.O_RDONLY if existing_only else os.O_RDWR | os.O_CREAT)
        try:
            fd = os.open(LOCK, flags, 0o600)
        except FileNotFoundError:
            if not existing_only:
                raise
            yield
            return
        try:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and
                    stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1,
                    f'{LOCK}: unsafe reconciliation lock')
            deadline = time.monotonic() + (30 if wait else 0)
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise ReconciliationBusy() from None
                    time.sleep(0.1)
            yield
        finally:
            os.close(fd)


def takeover_phase():
    for path, allowed in ((HOLD, ('maintenance', 'package', 'selection')), (HANDED_BACK, ('selection',))):
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        raw, info = companion.trusted(path)
        phase = strict_json(raw)
        require(info.st_nlink == 1 and stat.S_IMODE(info.st_mode) == 0o600 and phase in allowed,
                'invalid RP1 takeover record')
        return phase if path == HOLD else 'complete'
    return None


def require_neutral(system, record):
    observed = bound_inspection(system, record)
    safety = observed['safety']
    require(observed['result'] == 'neutral_ready' and observed['routes']['active'] is None and
            all(safety[key] is False for key in ('owner', 'lease', 'endpointOpen', 'operationalReady')) and
            all(safety[key] == 'quiescent' for key in ('clock', 'gpio', 'dma')) and
            observed['manager']['query']['state']['outputEnabled'] is False,
            'takeover requires verified neutral RP1 provider')


def verify_takeover_selection(system):
    config = system.configuration()
    require(takeover_phase() == 'selection' and config['backend'] == 'rp1-gpclk' and
            config['route'] in ('gpio4', 'gpio20') and config['transmit'] is False,
            'package takeover requires pending selection with transmission disabled')
    require_neutral(system, system.ownership())


def activate_takeover_neutral(system, record):
    inspected = bound_inspection(system, record)
    if inspected.get('result') == 'activation_required':
        require(system.configuration()['transmit'] is False, 'takeover activation requires disabled output')
        service = system.service()
        require(service['LoadState'] == 'loaded' and service['ActiveState'] == 'active' and
                service['UnitFileState'] not in ('masked', 'masked-runtime'),
                'takeover activation preserves stopped or masked service')
        plan = system.call('activation-plan')['activationPlan']
        body = {key: value for key, value in plan.items() if key != 'planSha256'}
        require(plan['bootId'] == system.boot() and plan['bindingSha256'] == record['runtime']['bindingSha256']
                and plan['planSha256'] == installer.sha256_bytes(installer.canonical(body)),
                'invalid takeover activation plan')
        response = system.call('activation-ensure', ['--plan-sha256', plan['planSha256']])
        require(response['response']['status'] in ('activated-neutral', 'idempotent-no-change'),
                'takeover activation failed')
    require_neutral(system, record)


def takeover(system, action):
    with system.lock(wait=True):
        return takeover_locked(system, action)


def takeover_locked(system, action, *, package_intent=None):
    phase = takeover_phase()
    require(action != 'takeover-ready' or phase != 'maintenance' or not os.path.lexists(PACKAGE_INTENT),
            'pending native transaction owns operator handback')
    require(phase != 'package', 'resume the pending native provider package handoff')
    if phase == 'complete':
        return 'takeover already completed'
    config = system.configuration()
    require(config['backend'] == 'rp1-gpclk' and config['route'] in ('gpio4', 'gpio20'),
            'takeover requires an RP1 station')
    system.verify_takeover_installation()
    record = system.ownership()
    require(record is not None, 'takeover requires owned RP1 runtime')
    if package_intent is not None:
        if os.path.lexists(PACKAGE_INTENT):
            require(strict_json(companion.trusted(PACKAGE_INTENT)[0]) == package_intent, 'another candidate is pending')
        else:
            installer.secure_record_parent(PACKAGE_INTENT)
            installer.atomic_json(PACKAGE_INTENT, package_intent)
    if phase is None:
        require(action == 'takeover-begin', 'takeover has not begun')
        installer.secure_record_parent(HOLD)
        installer.atomic_json(HOLD, 'maintenance')
        phase = 'maintenance'
    if config['transmit'] and action == 'takeover-begin' and phase == 'maintenance':
        system.quiesce_for_takeover()
    require(system.configuration() == dict(config, transmit=False),
            'takeover requires owned provider and disabled transmission')
    if action == 'takeover-begin' and phase == 'maintenance':
        before = bound_inspection(system, record, ['--requested-route', config['route'],
            '--configured-route', config['route'], '--persisted-route', config['route']])
        require(before['result'] in ('exact_ready', 'neutral_ready', 'activation_required'),
                'takeover refuses ambiguous provider state')
        active = before['routes']['active']
        if active is not None:
            require(active == config['route'], 'unexpected active RP1 route')
            system.release_route(active)
    activate_takeover_neutral(system, record)
    if action == 'takeover-ready' and phase == 'maintenance':
        installer.atomic_json(HOLD, 'selection')
    return 'RP1 neutral; transmission inhibited'


PACKAGE_INTENT = HOLD.with_name('rp1-apt-package.json')


PACKAGE_COMPLETE = HOLD.with_name('rp1-apt-package-complete.json')
PACKAGE_ATTEMPT = HOLD.with_name('rp1-apt-attempt.json')
PACKAGE_SEEN = HOLD.with_name('rp1-apt-seen.json')
PACKAGE_APPLIED = HOLD.with_name('rp1-apt-applied.json')


def require_isolated_dpkg():
    # APT can configure already-unpacked packages without passing a .deb for
    # them to Pre-Install-Pkgs. Check here and again inside APT's lock.
    listing = subprocess.check_output(['/usr/bin/dpkg-query', '-W',
        '-f=${Package}\t${db:Status-Status}\t${db:Status-Eflag}\n'], text=True)
    for entry in listing.splitlines():
        name, status, error = entry.split('\t')
        if name != 'rp1-gpclk-dkms':
            require(status in ('not-installed', 'config-files', 'installed') and error == 'ok',
                    'unrelated dpkg work is pending for ' + name)


def package_archives(system, stream):
    require_isolated_dpkg()
    attempt = strict_json(companion.trusted(PACKAGE_ATTEMPT)[0])
    package_idle(system, attempt['digest'])
    archives = [Path(line.rstrip('\n')) for line in stream]
    require(len(archives) == 1 and archives[0].is_absolute() and
            installer.sha256_file(archives[0]) == attempt['archiveSha256'],
            'APT would pass an unreviewed archive set to dpkg')
    installer.atomic_json(PACKAGE_SEEN, attempt)


def native_attempt_completed(digest, archive_sha=None):
    try:
        attempt = strict_json(companion.trusted(PACKAGE_ATTEMPT)[0])
        seen = strict_json(companion.trusted(PACKAGE_SEEN)[0])
        applied = strict_json(companion.trusted(PACKAGE_APPLIED)[0])
    except FileNotFoundError:
        return False
    return (attempt['digest'] == digest and (archive_sha is None or attempt['archiveSha256'] == archive_sha)
            and attempt == seen == applied)


def package_idle(system, digest, applied=False):
    require(takeover_phase() == 'package' and strict_json(companion.trusted(PACKAGE_INTENT)[0])['digest'] == digest,
            'native transaction does not own station inhibition')
    if applied:
        require(native_attempt_completed(digest),
                'native package installation has not completed')
    system.verify_takeover_installation()
    config = system.configuration()
    require(config['backend'] == 'rp1-gpclk' and config['transmit'] is False,
            'station must remain idle for native provider maintenance')


def verify_package_candidate(state, digest, expected_sha):
    plan = strict_json(companion.trusted(state / 'plan.json')[0])
    require(installer.sha256_bytes(installer.canonical(plan)) == digest and
            plan['resolved']['manifest']['package']['sha256'] == expected_sha,
            'APT candidate differs from the reviewed provider release')


def prepare_package(system, state, provider, expected_sha=None):
    # Called under the station reconciliation lock.
    phase = takeover_phase()
    client = strict_json(companion.trusted(state / 'client.json')[0])
    digest = client['planSha256']
    require(client['skip'] is False and len(digest) == 64 and all(c in '0123456789abcdef' for c in digest),
            'provider release requires a prepared station plan')
    intent = {'state': str(state), 'digest': digest}
    if phase in ('selection', 'complete'):
        require(strict_json(companion.trusted(PACKAGE_COMPLETE)[0]) == intent,
                'selection belongs to a different handoff')
        return intent, None
    require_isolated_dpkg()
    check = provider('apt-check', state, digest)
    require(check.get('planSha256') == digest and check.get('handoffContract') == 'rp1-native-apt-v1',
            'provider lacks the reviewed native handoff capability')
    if expected_sha is not None:
        verify_package_candidate(state, digest, expected_sha)
    if phase != 'package':
        takeover_locked(system, 'takeover-begin', package_intent=intent)
        installer.atomic_json(HOLD, 'package')
    require(strict_json(companion.trusted(PACKAGE_INTENT)[0]) == intent, 'package retry changed the reviewed plan')
    package_idle(system, digest)
    released = provider('apt-release', state, digest)
    require(released['planSha256'] == digest, 'provider package plan changed')
    if released['phase'] == 'released':
        archive = Path(released['archive'])
        require(archive.parent == state and installer.sha256_bytes(companion.trusted(archive)[0]) ==
                released['archiveSha256'], 'provider archive changed after release')
        return intent, (archive, released['archiveSha256'])
    require(released['phase'] in ('accepting', 'activating', 'complete'), 'provider release incomplete')
    return intent, None


def begin_attempt(system, intent, archive_sha):
    package_idle(system, intent['digest'])
    attempt = {'digest': intent['digest'], 'archiveSha256': archive_sha, 'nonce': str(uuid.uuid4())}
    installer.atomic_json(PACKAGE_ATTEMPT, attempt)
    return attempt


def finish_package(system, state, provider, intent):
    digest = intent['digest']
    if takeover_phase() in ('selection', 'complete'):
        require(strict_json(companion.trusted(PACKAGE_COMPLETE)[0]) == intent, 'different handback completed')
        return 'one-time provider package handoff already completed'
    package_idle(system, digest, applied=True)
    accepted = provider('apt-accept', state, digest)
    require(accepted['planSha256'] == digest and accepted['phase'] == 'complete', 'native provider acceptance incomplete')
    record = system.ownership()
    require(record is not None, 'successor provider runtime unavailable')
    activate_takeover_neutral(system, record)
    package_idle(system, digest)
    installer.atomic_json(PACKAGE_COMPLETE, intent)
    installer.atomic_json(HOLD, 'selection')
    return 'provider package verified; RP1 awaits operator selection'


def takeover_package(system, state, provider, install):
    with system.lock(wait=True):
        intent, release = prepare_package(system, state, provider)
        if release is not None:
            archive, archive_sha = release
            if not native_attempt_completed(intent['digest'], archive_sha):
                attempt = begin_attempt(system, intent, archive_sha)
                install(archive)
                require(strict_json(companion.trusted(PACKAGE_SEEN)[0]) == attempt,
                        'APT completed without passing the reviewed archive to dpkg')
                installer.atomic_json(PACKAGE_APPLIED, attempt)
        return finish_package(system, state, provider, intent)


def native_install(archive):
    # Resolve only the explicitly reviewed local .deb. Enrollment has supplied
    # its dependencies. The normal system APT and dpkg locks remain effective.
    with tempfile.TemporaryDirectory(prefix='wsprrypi-handoff-') as scratch:
        empty = Path(scratch)
        sources = empty / 'sources.list'
        sources.touch()
        parts = empty / 'sources.list.d'
        parts.mkdir()
        subprocess.run(['/usr/bin/apt-get', '-o', 'Dir::Etc::sourcelist=' + str(sources),
                        '-o', 'Dir::Etc::sourceparts=' + str(parts), '--no-remove',
                        '-o', 'DPkg::Pre-Install-Pkgs::=/usr/bin/python3 -EsB /usr/local/lib/wsprrypi/runtime_reconcile.py package-archives',
                        '--no-install-recommends', '--reinstall', '-y', 'install', str(archive)], check=True)


def package_provider(verb, state, digest):
    entry = state / 'provider-source/scripts/provider_lifecycle.py'
    companion.trusted(entry)
    return installer.invoke(entry, verb, '--state-dir', state, '--plan-sha256', digest)


def package_switch_available():
    return not any(os.path.lexists(Path('/var/lib/wsprrypi-apt')/name) for name in ('transaction.json','handback'))


def operator_switch(system, route, digest, binding, handback):
    require(route in ('gpio4', 'gpio20') and len(digest) == 64 and all(c in '0123456789abcdef' for c in digest), 'invalid reviewed switch')
    with system.lock(wait=True):
        require(package_switch_available(), 'station package transaction holds route selection')
        phase = takeover_phase()
        require((phase == 'selection' if handback else phase in (None, 'complete')),
                'takeover changed since switch confirmation')
        record = system.ownership()
        require(record and record['runtime']['bindingSha256'] == binding, 'operator switch binding changed')
        require(system.configuration()['transmit'] is False, 'operator switch requires disabled transmission')
        if handback:
            verify_takeover_selection(system)
        reply = system.call('route-ensure', ['--route', route, '--plan-sha256', digest])
        require(reply.get('operation') == 'route-ensure' and reply.get('planSha256') == digest and
                reply.get('response', {}).get('status') in ('restored', 'idempotent-ready', 'stopped', 'administrator-masked'),
                'operator route selection failed')
        if handback:
            final = bound_inspection(system, record, ['--requested-route', route, '--configured-route', route, '--persisted-route', route])
            safety = final['safety']
            require(system.configuration() == {'backend': 'rp1-gpclk', 'route': route, 'transmit': False} and
                    final['result'] == 'exact_ready' and all(final['routes'][key] == route for key in
                        ('active', 'requested', 'configured', 'persisted')) and
                    safety['owner'] is False and safety['lease'] is False and safety['operationalReady'] is True and
                    all(safety[key] == 'quiescent' for key in ('clock', 'gpio', 'dma')) and
                    final['manager']['query']['state']['outputEnabled'] is False,
                    'operator route handback not confirmed')
            # Retire stale reboot intent before admitting automatic recovery again.
            system.save({'schema': SCHEMA, 'bootId': system.boot(), 'bindingSha256': binding,
                         'route': route, 'activationPlanSha256': record['runtime']['activationPlanSha256'],
                         'phase': 'complete'})
            os.replace(HOLD, HANDED_BACK)
            fd = os.open(HOLD.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        return 'RP1 operator switch verified'


def bound_inspection(system, record, args=()):
    value = system.call('inspect', args) if args else system.call('inspect')
    identity = value.get('identities', {}).get('installedBinding', {})
    require(identity.get('status') == 'valid' and
            identity.get('sha256') == record['runtime']['bindingSha256'] and
            identity.get('value', {}).get('artifactSetSha256') == record['runtime']['artifactSetSha256'],
            'provider inspection differs from owned installation')
    return value


def restore_installation(system, *, setup_pid=None, setup_route=None):
    """Restore explicit persisted RP1 intent after verified neutral installation.

    The installer and the first validated Setup save use this transaction. The public
    provider owns the overlay, module and idle application transaction.
    """
    # Wait for the running backend before reading its route. During startup an
    # offline inspection competes with the daemon for exclusive admission.
    if setup_pid is not None:
        require(setup_pid > 1 and setup_route in ('gpio4', 'gpio20') and system.service_pid() == setup_pid,
                'initial setup no longer owns the running service')
    if system.backend(wait_for_backend=True) != 'rp1-gpclk':
        require(setup_pid is None, 'initial setup backend changed')
        return 'configured backend does not require an RP1 route'
    with system.lock(wait=True):
        if takeover_phase() in ('maintenance', 'package', 'selection'):
            return 'RP1 takeover awaiting operator handback'
        config = system.configuration()
        if config['backend'] != 'rp1-gpclk':
            require(setup_pid is None, 'initial setup backend changed')
            return 'configured backend does not require an RP1 route'
        route = config['route']
        require(route in ('gpio4', 'gpio20'), 'invalid configured RP1 route')
        require(config['transmit'] is False,
                'installation route restoration requires disabled transmission')
        record = system.ownership()
        require(record is not None, 'installation route restoration requires owned runtime')
        boot = system.boot()
        checkpoint = system.checkpoint()
        require(not checkpoint or checkpoint['phase'] == 'complete',
                'unfinished reboot reconciliation requires recovery before installation')
        service = system.service()
        require(service.get('LoadState') == 'loaded' and
                service.get('ActiveState') == 'active' and
                service.get('UnitFileState') not in ('masked', 'masked-runtime'),
                'installation route restoration preserves stopped or masked application')
        if setup_pid is None:
            editing = system.installation_editing_state()
            require(editing in ('ready', 'output_recovery', 'setup_required'),
                    'application settings are unavailable for route restoration')
        else:
            editing = system.installation_editing_state(allow_starting=True)
            require(route == setup_route and system.service_pid() == setup_pid and editing == 'starting',
                    'initial setup route or startup state changed')
        if editing == 'setup_required':
            require(system.configuration() == config and system.installation_editing_state() == editing and
                    system.ownership() == record and system.boot() == boot and system.service() == service,
                    'installation state changed during initial setup inspection')
        initial = bound_inspection(system, record)
        require(initial.get('result') in ('neutral_ready', 'exact_ready'),
                'provider refuses installation route restoration: '+str(initial.get('result')))
        routes = initial.get('routes')
        require(isinstance(routes, dict) and 'active' in routes and routes['active'] in (None, route),
                'active RP1 route differs from configured installation route')
        require(initial.get('safety', {}).get('owner') is False and
                initial.get('safety', {}).get('lease') is False,
                'installation route restoration requires an unowned provider')
        if editing == 'setup_required':
            require(initial['result'] == 'neutral_ready' and
                    routes['active'] is None and
                    initial['safety'].get('endpointOpen') is False and
                    initial['safety'].get('operationalReady') is False and
                    initial.get('manager', {}).get('query', {}).get('state', {}).get('outputEnabled') is False and
                    all(initial['safety'].get(name) == 'quiescent' for name in ('clock', 'gpio', 'dma')),
                    'initial setup requires a neutral provider with idle output')
            return 'Awaiting initial transmitter setup; RP1 remains neutral with output disabled.'
        args = ['--route', route, '--requested-route', route,
                '--configured-route', route, '--persisted-route', route]
        planned = system.call('route-plan', args)
        plan = planned.get('routePlan', {})
        digest = plan.get('planSha256')
        body = {key: value for key, value in plan.items() if key != 'planSha256'}
        require(digest == installer.sha256_bytes(installer.canonical(body)) and
                type(plan.get('version')) is int and plan['version'] == 1 and
                plan.get('operation') == 'select' and
                plan.get('bindingSha256') == record['runtime']['bindingSha256'] and
                all(plan.get(name) == route for name in
                    ('route', 'requestedRoute', 'configuredRoute', 'persistedRoute')),
                'installation route plan differs from configured route or owned binding')
        require(system.configuration() == config and system.ownership() == record and
                system.boot() == boot and system.service() == service,
                'installation configuration, ownership, boot or service changed during planning')
        if setup_pid is not None:
            require(system.service_pid() == setup_pid and system.installation_editing_state(allow_starting=True) == 'starting',
                    'initial setup changed during route planning')
        response = system.call('route-ensure', [*args, '--plan-sha256', digest])
        require(response.get('operation') == 'route-ensure' and
                response.get('planSha256') == digest and
                response.get('response', {}).get('status') in ('restored', 'idempotent-ready'),
                'installation route transaction did not restore the idle application')
        final = system.call('inspect', args[2:])
        identity = final.get('identities', {}).get('installedBinding', {})
        require(final.get('result') == 'exact_ready' and
                all(final.get('routes', {}).get(name) == route for name in
                    ('requested', 'configured', 'persisted', 'active')) and
                identity.get('status') == 'valid' and
                identity.get('sha256') == record['runtime']['bindingSha256'] and
                identity.get('value', {}).get('artifactSetSha256') == record['runtime']['artifactSetSha256'] and
                final.get('safety', {}).get('owner') is False and
                final.get('safety', {}).get('lease') is False and
                final.get('safety', {}).get('operationalReady') is True and
                all(final.get('safety', {}).get(name) == 'quiescent' for name in
                    ('clock', 'gpio', 'dma')) and
                final.get('manager', {}).get('query', {}).get('state', {}).get('outputEnabled') is False,
                'installed RP1 route did not reach exact unowned readiness')
        require(system.configuration() == config and system.ownership() == record and
                system.boot() == boot and system.service() == service,
                'installation state changed during route restoration')
        system.save({'schema': SCHEMA, 'bootId': boot,
            'bindingSha256': record['runtime']['bindingSha256'], 'route': route,
            'activationPlanSha256': record['runtime']['activationPlanSha256'],
            'phase': 'complete'})
        return 'Configured RP1 '+route.upper()+' route verified; transmission remains disabled.'


def journal_of(value):
    return value.get('activation', {}).get('value', {}).get('activationJournal')


def select_external_output(system, pid):
    with system.lock():
        require(package_switch_available() and takeover_phase() in (None, 'selection', 'complete'),
                'Package maintenance is in progress.')
        require(pid > 1 and system.service_pid() == pid and system.installation_editing_state() in ('ready', 'output_recovery'),
                'The station changed. Refresh Transmitter and try again.')
        config = system.configuration()
        require(config['backend'] == 'rp1-gpclk' and config['transmit'] is False,
                'Changing the output requires an idle RP1 station.')
        record = system.ownership()
        require_neutral(system, record)
        installer.secure_record_parent(EXTERNAL_SELECTION)
        installer.atomic_json(EXTERNAL_SELECTION, {'boot': system.boot(), 'binding': record['runtime']['bindingSha256']})
        try:
            subprocess.run(['/usr/bin/systemctl', '--no-block', 'try-restart', 'wsprrypi.service'], check=True, timeout=5)
        except Exception:
            EXTERNAL_SELECTION.unlink()
            raise


def prepare_external_output(system):
    with system.lock(wait=True):
        intent = strict_json(companion.trusted(EXTERNAL_SELECTION)[0])
        system.environment(True)
        require(package_switch_available() and takeover_phase() in (None, 'selection', 'complete'),
                'Package maintenance holds output selection.')
        record = system.ownership()
        config = system.configuration()
        committed = config['backend'] == 'si5351' and config['transmit'] is False
        require(isinstance(intent, dict) and set(intent) == {'boot', 'binding'} and
                intent['binding'] == record['runtime']['bindingSha256'] and
                (intent['boot'] == system.boot() or committed), 'Output selection changed. Select Si5351 again.')
        if not committed:
            require_neutral(system, record)
            subprocess.run([str(companion.BINARY), '--route-maintenance', '--state-directory', str(companion.STATE),
                            '--select-si5351'], stdin=subprocess.DEVNULL, check=True, timeout=30)
            config = system.configuration()
            require(config['backend'] == 'si5351' and config['transmit'] is False, 'Si5351 selection was not saved.')
        if takeover_phase() == 'selection':
            os.replace(HOLD, HANDED_BACK)
        EXTERNAL_SELECTION.unlink()


def prepare(system):
    """Keep the application available and idle while provider state is unavailable."""
    system.inspect_service_command()
    if os.path.lexists(EXTERNAL_SELECTION):
        try:
            prepare_external_output(system)
        except (OSError, ValueError, KeyError, TypeError, installer.ContractError, subprocess.SubprocessError) as error:
            system.environment(True)
            EXTERNAL_SELECTION.unlink(missing_ok=True)
            print('Si5351 selection failed: '+str(error), file=sys.stderr)
        return
    if system.backend() != 'rp1-gpclk':
        system.environment(False)
        return
    system.bootstrap_capable()
    # Configuration errors must not be mistaken for unavailable provider state.
    system.configuration()
    try:
        prepare_environment(system)
    except (OSError, ValueError, KeyError, TypeError, installer.ContractError) as error:
        # Inverse deployment removes the binding before restoring the service.
        # Unproven provider state must block administration, not its diagnostics UI.
        system.environment(True)
        print('RP1 provider unavailable; starting application idle: '+str(error), file=sys.stderr)


def prepare_environment(system):
    """Set only the startup idle environment; inspection does not retire records."""
    if system.backend() != 'rp1-gpclk':
        system.environment(False)
        return
    if takeover_phase() in ('maintenance', 'package', 'selection'):
        # Permit the provider's existing idle startup acknowledgement during
        # remove/switch. The persistent scheduler hold remains in effect.
        journal = system.activation_journal('application.json')
        restoring = journal and journal.get('boot') == system.boot() and journal.get('phase') == 'start-intent'
        system.environment(not restoring)
        return
    record = system.ownership()
    if record is None:
        system.environment(False)
        return
    # Never query the socket here: this runs while the provider may be
    # waiting for systemctl start with its mutation lock held.
    journal = system.activation_journal()
    checkpoint = system.checkpoint()
    pending = bool(checkpoint and checkpoint['phase'] == 'pending')
    historical = bool(journal and journal['plan']['bootId'] != system.boot())
    application = system.activation_journal('application.json')
    current_route_restoration = bool(application and application.get('boot') == system.boot() and
        application.get('phase') in ('configure-intent', 'start-intent', 'restored', 'stopped', 'administrator-masked'))
    neutral_activation = bool(journal and journal.get('phase') == 'application-restore-intent')
    system.environment(historical or neutral_activation or (pending and not current_route_restoration))


def selected_history(plan, route):
    require(type(plan.get('version')) is int and plan['version'] == 1 and
            plan.get('activationContext') == 'post-reboot',
            'provider lacks supported terminal reboot reconciliation')
    tx = plan['rebootEvidence']['transactions']['transaction.json']
    if tx is None or tx['phase'] == 'recovered-inhibited':
        return None
    require(tx['phase'] == 'complete-inhibited' and
            {1: 'gpio4', 2: 'gpio20'}.get(tx['target']) == route,
            'persisted route differs from completed prior-boot selection')
    return route


def reconcile(system):
    if system.backend() != 'rp1-gpclk':
        return 'not-applicable'
    with system.lock():
        phase = takeover_phase()
        if phase in ('maintenance', 'package'):
            return 'RP1 takeover awaiting operator handback'
        config = system.configuration()
        if config['backend'] != 'rp1-gpclk':
            return 'not-applicable'
        record = system.ownership()
        if record is None:
            return 'not-applicable'
        boot = system.boot()
        if phase == 'selection':
            activate_takeover_neutral(system, record)
            return 'RP1 takeover awaiting operator handback'
        checkpoint = system.checkpoint()
        if checkpoint and checkpoint['phase'] == 'complete':
            if (checkpoint['bootId'] == boot and
                    checkpoint['bindingSha256'] == record['runtime']['bindingSha256']):
                return 'already-complete'
            # A terminal record from a replaced installation proves no current
            # reconciliation. Preserve it on disk until new work succeeds.
            checkpoint = None
        if checkpoint and checkpoint['phase'] == 'pending':
            require(checkpoint['bootId'] == boot and
                    checkpoint['bindingSha256'] == record['runtime']['bindingSha256'],
                    'interrupted reboot reconciliation belongs to another boot or installation')
        service = system.service()
        require(service.get('ActiveState') == 'active' and
                service.get('LoadState') == 'loaded' and
                service.get('UnitFileState') not in ('masked', 'masked-runtime'),
                'reconciliation preserves stopped or administrator-masked application')
        require(config['transmit'] is False, 'reboot reconciliation requires disabled output')
        inspected = bound_inspection(system, record)
        if checkpoint is None or checkpoint['bootId'] != boot:
            journal = journal_of(inspected)
            if journal is None or journal['plan']['bootId'] == boot:
                return 'no-reboot-reconciliation'
            require(inspected.get('result') == 'activation_required',
                    'provider refuses reboot activation: '+str(inspected.get('result')))
            planned = system.call('activation-plan')
            plan = planned.get('activationPlan', {})
            digest = plan.get('planSha256')
            body = {key: value for key, value in plan.items() if key != 'planSha256'}
            require(digest == installer.sha256_bytes(installer.canonical(body)),
                    'activation plan digest differs')
            route = selected_history(plan, config['route'])
            require(plan['bootId'] == boot and plan['bindingSha256'] == record['runtime']['bindingSha256'],
                    'activation plan differs from current owned boot')
            checkpoint = {'schema': SCHEMA, 'bootId': boot,
                'bindingSha256': plan['bindingSha256'], 'route': route,
                'activationPlanSha256': digest, 'phase': 'pending'}
            system.save(checkpoint)
        require(checkpoint['route'] in (None, config['route']),
                'persisted route changed during reboot reconciliation')
        if inspected.get('result') == 'activation_required':
            planned = system.call('activation-plan').get('activationPlan', {})
            require(planned.get('planSha256') == checkpoint['activationPlanSha256'],
                    'reboot activation plan changed; preserve checkpoint')
            response = system.call('activation-ensure',
                ['--plan-sha256', checkpoint['activationPlanSha256']])
            require(response.get('operation') == 'activation-ensure' and
                    response.get('response', {}).get('status') in ('activated-neutral', 'idempotent-no-change'),
                    'neutral reboot activation did not complete')
            inspected = bound_inspection(system, record)
        journal = journal_of(inspected)
        require(journal and journal.get('planSha256') == checkpoint['activationPlanSha256'] and
                journal['phase'] == 'complete-neutral' and journal['plan']['bootId'] == boot,
                'current runtime does not descend from reviewed reboot activation')
        require(inspected.get('result') in ('neutral_ready', 'exact_ready'),
                'runtime requires explicit recovery; preserve its evidence')
        if checkpoint['route'] is not None:
            current = system.configuration()
            require(current == config, 'application route or output changed during recovery')
            route = checkpoint['route']
            args = ['--route', route, '--requested-route', route,
                    '--configured-route', route, '--persisted-route', route]
            planned = system.call('route-plan', args)
            plan = planned.get('routePlan', {})
            digest = plan.get('planSha256')
            body = {key: value for key, value in plan.items() if key != 'planSha256'}
            require(digest == installer.sha256_bytes(installer.canonical(body)) and
                    plan.get('bindingSha256') == checkpoint['bindingSha256'] and
                    plan.get('route') == route,
                    'route plan differs from saved selection')
            response = system.call('route-ensure', [*args, '--plan-sha256', digest])
            require(response.get('response', {}).get('status') in ('restored', 'stopped',
                    'administrator-masked', 'idempotent-ready'), 'route restoration did not complete')
            final = system.call('inspect', args[2:])
            require(final.get('result') == 'exact_ready' and
                    final.get('routes', {}).get('active') == route and
                    final.get('safety', {}).get('owner') is False and
                    final.get('safety', {}).get('lease') is False,
                    'restored route is not ready and unowned')
        require(system.configuration()['transmit'] is False, 'application enabled output during recovery')
        system.save(dict(checkpoint, phase='complete'))
        return 'reconciled-idle'


def main():
    require(os.geteuid() == 0, 'root required')
    if len(sys.argv) == 3 and sys.argv[1] == 'select-si5351':
        select_external_output(Linux(), int(sys.argv[2]))
        return
    if sys.argv[1:] == ['verify-operator-handback']:
        require(package_switch_available(), 'station package transaction holds route selection')
        verify_takeover_selection(Linux())
        print('neutral')
        return
    if sys.argv[1:] == ['verify-takeover-selection']:
        verify_takeover_selection(Linux())
        print('neutral')
        return
    if sys.argv[1:] == ['package-archives']:
        package_archives(Linux(), sys.stdin)
        return
    if len(sys.argv) == 3 and sys.argv[1] in ('package-idle', 'package-applied'):
        package_idle(Linux(), sys.argv[2], applied=sys.argv[1] == 'package-applied')
        print('idle')
        return
    if len(sys.argv) == 3 and sys.argv[1] == 'takeover-package':
        print(takeover_package(Linux(), Path(sys.argv[2]), package_provider, native_install))
        return
    if sys.argv[1:] == ['switch-authority']:
        phase = takeover_phase()
        require(package_switch_available() and phase not in ('maintenance', 'package'), 'RP1 package maintenance still holds the station')
        print(json.dumps('operator-handback' if phase == 'selection' else 'operator-switch'))
        return
    if sys.argv[1:] in (['takeover-begin'], ['takeover-ready']):
        print(takeover(Linux(), sys.argv[1]))
        return
    if len(sys.argv) == 3 and sys.argv[1] in ('operator-remove', 'operator-recover'):
        system = Linux()
        route = sys.argv[2]
        require(route in ('gpio4', 'gpio20'), 'invalid operator route')
        with system.lock(wait=True):
            require(takeover_phase() in (None, 'complete'), 'takeover requires explicit route selection')
            if sys.argv[1] == 'operator-remove':
                system.release_route(route)
            else:
                subprocess.run(['/usr/bin/python3', '-EsB', '/usr/lib/rp1-gpclk-dkms/runtime_route_client.py',
                                'recover', '--execute'], check=True, timeout=90)
        return
    if len(sys.argv) == 5 and sys.argv[1] in ('operator-switch', 'operator-handback'):
        print(operator_switch(Linux(), *sys.argv[2:], sys.argv[1] == 'operator-handback'))
        return
    if len(sys.argv) == 4 and sys.argv[1] == 'initial-setup':
        print(restore_installation(Linux(), setup_pid=int(sys.argv[2]), setup_route=sys.argv[3]))
        return
    require(sys.argv[1:] in (['prepare'], ['reconcile'], ['install']),
            'expected prepare, reconcile or install')
    system = Linux()
    if sys.argv[1] == 'prepare':
        prepare(system)
    elif sys.argv[1] == 'install':
        print(restore_installation(system))
    else:
        if system.backend() != 'rp1-gpclk':
            print('not-applicable')
            return
        # Type=simple starts before application config loading; wait only for
        # the existing idle startup override to take effect, never edit policy.
        for attempt in range(40):
            if system.configuration()['transmit'] is False:
                break
            time.sleep(0.25)
        print(reconcile(system))


if __name__ == '__main__':
    try:
        main()
    except ReconciliationBusy:
        if sys.argv[1:] == ['reconcile']:
            # Route restoration restarts the application and launches this
            # worker while its installer/worker parent still holds the lock.
            print('RP1 reconciliation already in progress')
        else:
            sys.exit('RP1 installation route restoration timed out waiting for reconciliation')
    except (OSError, ValueError, KeyError, TypeError,
            installer.ContractError, subprocess.SubprocessError) as error:
        sys.exit('RP1 startup recovery refused: '+str(error))
