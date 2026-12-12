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
ENVIRONMENT = Path('/run/wsprrypi-rp1/startup.env')
LOCK = Path('/run/lock/wsprrypi-rp1-reconcile.lock')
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


def bound_inspection(system, record):
    value = system.call('inspect')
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
        already_ready = initial['result'] == 'exact_ready'
        require(plan.get('alreadyReady') is already_ready and
                digest == installer.sha256_bytes(installer.canonical(body)) and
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
                response.get('response', {}).get('status') == ('idempotent-ready' if already_ready else 'restored'),
                'installation route transaction did not restore the idle application')
        if setup_pid is None:
            restored_pid = system.service_pid()
            require(restored_pid > 1, 'restored RP1 application has no service process')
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
        # A neutral bootstrap can serve settings in output recovery. Never
        # checkpoint that process as a successful configured installation.
        # First-save is a separate transaction whose caller is still starting.
        if setup_pid is None:
            # An already-ready route may retain a past acknowledgement after
            # an ordinary restart. A fresh restoration must match this daemon.
            if not already_ready:
                application = final['manager']['query']['state'].get('application')
                ready = application.get('ready') if isinstance(application, dict) else None
                require(isinstance(ready, dict) and application.get('phase') == 'restored' and
                        type(ready.get('pid')) is int and ready == {'pid': restored_pid, 'route': route},
                        'restored RP1 application acknowledgement differs from the service')
            require(system.installation_editing_state() == 'ready',
                    'restored RP1 application did not reach ready state')
        require(system.configuration() == config and system.ownership() == record and
                system.boot() == boot and system.service() == service,
                'installation state changed during route restoration')
        if setup_pid is None:
            require(system.service_pid() == restored_pid,
                    'restored RP1 application changed during verification')
        system.save({'schema': SCHEMA, 'bootId': boot,
            'bindingSha256': record['runtime']['bindingSha256'], 'route': route,
            'activationPlanSha256': record['runtime']['activationPlanSha256'],
            'phase': 'complete'})
        return 'Configured RP1 '+route.upper()+' route verified; transmission remains disabled.'


def journal_of(value):
    return value.get('activation', {}).get('value', {}).get('activationJournal')


def prepare(system):
    """Keep the application available and idle while provider state is unavailable."""
    system.inspect_service_command()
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
        config = system.configuration()
        if config['backend'] != 'rp1-gpclk':
            return 'not-applicable'
        record = system.ownership()
        if record is None:
            return 'not-applicable'
        boot = system.boot()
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
