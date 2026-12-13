#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline ARM64 container. Real released archives, APT, dpkg, DKMS and receipt transitions."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

sys.path[:0] = ['/src/scripts/tests', '/provider/scripts']
from runtime_reconcile_test import System, recovery
import provider_lifecycle as owner

state = Path('/fixture/plan')
facts = Path('/fixture/station.json')
intent = recovery.PACKAGE_INTENT


class Station(System):
    device = Path('/fixture/rp1-device.json')

    def __init__(self):
        super().__init__()
        if self.device.exists():
            self.state, self.active = json.loads(self.device.read_text())

    def observe_route(self, state, route):
        self.state, self.active = state, route
        self.device.write_text(json.dumps([state, route]))

    def ownership(self):
        return owner.load_ownership_record(owner.DEFAULT_RECORD)[0]

    def configuration(self):
        return json.loads(facts.read_text())

    def verify_takeover_installation(self):
        pass  # No station service in the package guest.

    def quiesce_for_takeover(self):
        self.config['transmit'] = False
        facts.write_text(json.dumps(self.config))

    def release_route(self, route):
        assert route == self.active and not self.configuration()['transmit']
        self.observe_route('neutral_ready', None)


def witness():
    digest = json.loads(intent.read_text())['digest']
    station = Station()
    recovery.package_idle(station, digest)
    recovery.prepare(station)
    assert station.env is True
    recovery.reconcile(station)
    recovery.restore_installation(station)
    assert not station.calls and station.active is None
    assert not recovery.HANDED_BACK.exists()
    print('IDLE AT DPKG', sys.argv[1:], flush=True)


if __name__ == '__main__' and sys.argv[1:] == ['verify-takeover-selection']:
    station = Station()
    recovery.verify_takeover_selection(station)
    print('neutral')
    sys.exit(0)


if __name__ == '__main__' and sys.argv[1:] == ['witness']:
    witness()
    sys.exit(0)


if __name__ == '__main__' and sys.argv[1:] == ['package-archives']:
    recovery.package_archives(Station(), sys.stdin)
    sys.exit(0)


class GuestRunner(owner.Runner):
    def run(self, argv, **kwargs):
        if argv[0] == 'systemctl' and not Path('/fixture/populated-test-only').exists():
            return owner.CommandResult('LoadState=not-found\nActiveState=inactive\n', '', 0)
        if 'package-idle' in argv or 'package-applied' in argv:
            recovery.package_idle(Station(), argv[-1], applied='package-applied' in argv)
            return owner.CommandResult('idle\n', '', 0)
        return super().run(argv, **kwargs)


def receipt(source, kernel):
    version = source['productVersion']
    return dict(readinessContract=owner.RUNTIME_READINESS_CONTRACT, bindingSha256='a'*64,
                artifactSetSha256='b'*64, sourceCommit=source['sourceCommit'], productVersion=version,
                targetKernel=kernel, compatibilityIdentities={r: 'v'+version+'-rp1-'+r for r in ('gpio4','gpio20')},
                deploymentPlanSha256='d'*64, activationPlanSha256='e'*64, activationRequestId='request-1234',
                controllerSession=42, controllerGeneration=0, state='neutral_ready', route=None, output='disabled')

def modeled_binding(runtime):
    return {key: runtime[key] for key in ('bindingSha256', 'sourceCommit', 'targetKernel')}


@contextmanager
def device_runtime(station, kernel, manifest, old, operations, *, transition=None):
    def runtime(runner, provider, operation, *args):
        operations.append(operation)
        assert station.active is None and not station.configuration()['transmit']
        if operation.startswith('update-'):
            body = {'generation': 1}
            r = receipt(old, kernel)
            identity = {k: r[k] for k in ('sourceCommit','bindingSha256','artifactSetSha256','deploymentPlanSha256')}
            prepared = operation == 'update-execute'
            if prepared and transition:
                transition()
            return dict(schemaVersion=1, contract=owner.RUNTIME_UPDATE_CONTRACT, operation=operation,
                        identity=identity, status='prepared' if prepared else 'planned', plan=body,
                        planSha256=owner.sha256_bytes(owner.canonical(body)),
                        postconditions=dict(runtimeAbsent=prepared, transmissionAuthorized=False))
        if transition and operation in ('ensure', 'installation-status'):
            # Only deployment can create the modeled device binding. A status
            # read must fail on missing or stale evidence, even during retry.
            binding = recovery.BINDING
            identity = modeled_binding(receipt(manifest, kernel))
            if operation == 'ensure' and not binding.exists():
                binding.parent.mkdir(parents=True, exist_ok=True)
                owner.atomic_json_new(binding, identity)
            assert json.loads(binding.read_bytes()) == identity
        if operation == 'installation-status':
            return dict(schemaVersion=1, contract=owner.RUNTIME_UPDATE_CONTRACT, operation=operation,
                        status='neutral_ready', receipt=receipt(manifest, kernel))
        value = dict(contract=owner.RUNTIME_READINESS_CONTRACT, result='activation_required', state='activation_required')
        if operation == 'plan':
            admin = '/var/lib/rp1-gpclk-dkms/runtime-admin/'
            paths = [admin+n+'.json' for n in ('transaction','manager','application','activation')]
            paths.append('/etc/rp1-gpclk-dkms/runtime-controller.json')
            value['deployment'] = {'plan': {'planSha256': 'd'*64, 'destinations': dict.fromkeys(paths)}}
        elif operation == 'activation-plan':
            value['activationPlan'] = dict(planSha256='e'*64, bindingSha256='a'*64, artifactSetSha256='b'*64)
        elif operation == 'activation-ensure':
            value.update(operation=operation, planSha256='e'*64)
        return value
    bundle = (state/'bundle', dict(binding={'files':{}}, bindingSha256='a'*64, artifactSetSha256='b'*64))
    with (patch.object(owner.platform, 'release', return_value=kernel), patch.object(owner, 'Runner', GuestRunner),
          patch.object(owner, 'build_runtime_bundle', return_value=bundle), patch.object(owner, 'runtime_call', runtime)):
        yield


def exercise(station=None, *, prepare_only=False, transmit=True, initial_route='gpio4'):
    assert (Path('/.dockerenv').exists() or Path('/fixture/populated-test-only').is_file()) and not state.exists()
    state.mkdir(mode=0o700)
    if station is None:
        station = Station()
    station.observe_route('exact_ready' if initial_route else 'neutral_ready', initial_route)
    station.config['transmit'] = transmit
    facts.write_text(json.dumps(station.config))
    runner = GuestRunner()
    owner.ACTIVE_CLIENT = 'WsprryPi/WsprryPi'
    manifest = json.loads(Path('/input/rp1-gpclk-dkms-installation-manifest-v1.json').read_text())
    old = json.loads(Path('/previous/rp1-gpclk-dkms-installation-manifest-v1.json').read_text())
    kernel = next(Path('/lib/modules').glob('*2712')).name
    owner.secure_record_parent(owner.DEFAULT_RECORD)
    owner.atomic_json_new(owner.DEFAULT_RECORD, dict(schema=owner.RECORD_SCHEMA, repository=owner.REPOSITORY,
        owner='RP1-GPCLK-DKMS', client=owner.ACTIVE_CLIENT, createdDirectories=[], channel='release',
        installationMethod='debian-package', tag=old['releaseTag'], sourceCommit=old['sourceCommit'],
        manifest=old, moduleArtifacts=owner.module_artifacts(Path('/')), routeActivation='disabled',
        output='disabled', qualificationClaim=False, runtime=receipt(old, kernel)))
    if prepare_only:
        return
    archive = state / manifest['package']['filename']
    shutil.copyfile('/fixture/released.deb', archive)
    resolved = dict(channel='release', tag=manifest['releaseTag'], commit=manifest['sourceCommit'],
                    packagePath=str(archive), manifest=manifest, checkout=owner.validate_checkout('/release', runner))
    plan = dict(schema=owner.STATE_SCHEMA, providerRepository=owner.REPOSITORY, client=owner.ACTIVE_CLIENT, decision={'install': True},
                recordSha256=owner.record_digest(owner.DEFAULT_RECORD), resolved=resolved)
    owner.atomic_json(state / 'plan.json', plan)
    digest = owner.sha256_bytes(owner.canonical(plan))
    owner.atomic_json(state / 'client.json', {'skip': False, 'planSha256': digest})
    staged = state / 'provider-source'
    subprocess.run(['git','clone','--no-local','--no-checkout','/release',str(staged)],check=True)
    recovery.installer.run_git(staged,'remote','set-url','origin',recovery.installer.REPOSITORY_URL)
    recovery.installer.run_git(staged,'checkout','--detach',manifest['sourceCommit'])
    assert recovery.package_provider('apt-check', state, digest)['handoffContract'] == 'rp1-native-apt-v1'
    def provider(verb, directory, expected):
        args = owner.parser().parse_args([verb, '--state-dir', str(directory), '--plan-sha256', expected])
        return owner.dispatch(args)

    wrapper = Path('/fixture/dpkg')
    wrapper.write_text("""#!/bin/sh
set -eu
for arg do
    case "$arg" in --unpack|--configure|--remove)
        /usr/bin/python3 -B /src/docs/development/apt-phase-1-fixture/provider_handoff.py witness
        echo "DPKG $arg" >> /fixture/steps
        /usr/bin/dpkg "$@"
        if [ "$arg" = --unpack ] && [ ! -e /fixture/interrupted ]; then
            touch /fixture/interrupted
            exit 73
        fi
        exit 0;;
    esac
done
exec /usr/bin/dpkg "$@"
""")
    wrapper.chmod(0o755)
    Path('/etc/apt/apt.conf.d/99fixture').write_text('Dir::Bin::dpkg "/fixture/dpkg";\n')
    helper = Path('/usr/local/lib/wsprrypi/runtime_reconcile.py')
    helper.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(__file__, helper)
    operations = []
    with device_runtime(station, kernel, manifest, old, operations):
        # An unrelated unpacked package is invisible in APT's archive stream.
        control = Path('/fixture/pending/DEBIAN/control')
        control.parent.mkdir(parents=True)
        control.write_text('Package: unrelated-pending\nVersion: 1\nArchitecture: all\n'
                           'Maintainer: Fixture <test@example.invalid>\nDescription: Pending package probe\n')
        pending_deb = Path('/fixture/pending.deb')
        subprocess.run(['dpkg-deb', '--build', str(control.parents[1]), str(pending_deb)], check=True)
        subprocess.run(['dpkg', '--unpack', str(pending_deb)], check=True)
        for attempt in (lambda: recovery.takeover_package(station, state, provider, recovery.native_install),
                        lambda: recovery.package_archives(station, [str(archive)])):
            try:
                attempt()
            except recovery.installer.ContractError as error:
                assert 'unrelated-pending' in str(error)
            else:
                raise AssertionError('unrelated pending configuration admitted')
        assert station.configuration()['transmit'] and not intent.exists()
        subprocess.run(['dpkg', '--configure', 'unrelated-pending'], check=True)
        # A conflicting provider retirement must be detected before stopping the station.
        pending = owner.removal_pending_path(owner.DEFAULT_RECORD)
        pending.touch()
        try:
            recovery.takeover_package(station, state, provider, recovery.native_install)
        except owner.ContractError:
            pass
        else:
            raise AssertionError('pending retirement admitted')
        assert station.configuration()['transmit'] and recovery.takeover_phase() is None
        pending.unlink()

        with patch.object(station, 'ownership', return_value=None):
            try:
                recovery.takeover_package(station, state, provider, recovery.native_install)
            except recovery.installer.ContractError as error:
                assert 'owned RP1 runtime' in str(error)
            else:
                raise AssertionError('unowned runtime admitted')
        assert station.configuration()['transmit'] and not intent.exists() and recovery.takeover_phase() is None

        # Simulate process death after stopping output and before the phase moves
        # to package. Only the originally reviewed package may complete handback.
        quiesce = station.quiesce_for_takeover
        def interrupted_quiesce():
            quiesce()
            raise InterruptedError('interrupted during quiescence')
        with patch.object(station, 'quiesce_for_takeover', interrupted_quiesce):
            try:
                recovery.takeover_package(station, state, provider, recovery.native_install)
            except InterruptedError:
                pass
            else:
                raise AssertionError('missing quiescence interruption')
        try:
            recovery.takeover(station, 'takeover-ready')
        except recovery.installer.ContractError:
            pass
        else:
            raise AssertionError('standalone handback stole native ownership')
        assert recovery.takeover_phase() == 'maintenance' and intent.exists()
        # A crash after receipt unlink must retain the owning provider's journal.
        remove = owner.remove_ownership_record
        def interrupt_retirement(*args):
            remove(*args)
            raise InterruptedError('fixture: interrupted after receipt retirement')
        with patch.object(owner, 'remove_ownership_record', interrupt_retirement):
            try:
                recovery.takeover_package(station, state, provider, recovery.native_install)
            except InterruptedError:
                pass
            else:
                raise AssertionError('missing predecessor retirement interruption')
        assert owner.apt_ticket()['phase'] == 'retiring' and not owner.DEFAULT_RECORD.exists()
        assert recovery.takeover_phase() == 'package' and not Path('/fixture/steps').exists()
        installed_member = Path('/usr/libexec/rp1-gpclk-dkms/package_indices.py')
        previous_bytes = installed_member.read_bytes()
        installed_member.write_bytes(previous_bytes + b'\n# changed after receipt retirement\n')
        try:
            recovery.takeover_package(station, state, provider, recovery.native_install)
        except owner.ContractError as error:
            assert 'installed package file hash differs' in str(error)
        else:
            raise AssertionError('changed predecessor accepted on retirement retry')
        assert owner.apt_ticket()['phase'] == 'retiring' and not Path('/fixture/steps').exists()
        installed_member.write_bytes(previous_bytes)
        package_bytes = archive.read_bytes()
        archive.write_bytes(package_bytes + b'changed')
        try:
            recovery.takeover_package(station, state, provider, recovery.native_install)
        except owner.ContractError:
            pass
        else:
            raise AssertionError('changed retry archive accepted')
        assert not Path('/fixture/steps').exists() and station.active is None
        archive.write_bytes(package_bytes)
        try:
            recovery.takeover_package(station, state, provider, recovery.native_install)
        except subprocess.CalledProcessError:
            assert Path('/fixture/interrupted').exists()
        else:
            raise AssertionError('unpack interruption missing')
        assert recovery.takeover_phase() == 'package' and not owner.DEFAULT_RECORD.exists()
        assert owner.apt_ticket()['phase'] == 'released'
        assert 'unpacked' in subprocess.check_output(['dpkg-query','-W','-f=${Status}', owner.PACKAGE_NAME], text=True)
        assert station.active is None and not station.configuration()['transmit']
        recovery.prepare(station)
        assert station.env
        recovery.reconcile(station)
        recovery.restore_installation(station)
        try:
            recovery.takeover(station, 'takeover-ready')
        except recovery.installer.ContractError:
            pass
        else:
            raise AssertionError('premature handback')
        assert station.active is None
        try:
            provider('apt-accept', state, digest)
        except (FileNotFoundError, recovery.installer.ContractError):
            pass
        else:
            raise AssertionError('interrupted package accepted')
        assert 'update-execute' in operations and not owner.DEFAULT_RECORD.exists()
        subprocess.run([str(wrapper), '--configure', owner.PACKAGE_NAME], check=True)
        try:
            recovery.package_archives(station, ['/fixture/dpkg\n'])
        except recovery.installer.ContractError:
            pass
        else:
            raise AssertionError('unreviewed archive passed hook')
        def interrupt_accept(verb, directory, expected):
            if verb == 'apt-accept':
                raise InterruptedError('interrupted after successful native install')
            return provider(verb, directory, expected)
        try:
            recovery.takeover_package(station, state, interrupt_accept, recovery.native_install)
        except InterruptedError:
            pass
        else:
            raise AssertionError('missing interruption before provider acceptance')
        assert owner.apt_ticket()['phase'] == 'released' and recovery.native_attempt_completed(digest)
        # Keep the artifact names and complete pairs while substituting an
        # otherwise valid module built for the other kernel.
        consumers = sorted(Path('/lib/modules').glob('*/updates/dkms/rp1_gpclk_dkms.ko*'))
        assert len(consumers) == 2
        target = next(path for path in consumers if path.parts[3] != kernel)
        original_module = target.read_bytes()
        target.write_bytes(next(path for path in consumers if path != target).read_bytes())
        try:
            provider('apt-accept', state, digest)
        except owner.ContractError as error:
            assert 'native module identity differs' in str(error) or 'DKMS registration contains' in str(error)
        else:
            raise AssertionError('wrong-kernel module accepted')
        assert owner.apt_ticket()['phase'] == 'released' and not owner.DEFAULT_RECORD.exists()
        target.write_bytes(original_module)
        # Independently challenge metadata readback when DKMS reports both
        # registrations installed and all files are intact.
        run_command = GuestRunner.run
        def wrong_kernel_readback(runner, argv, **kwargs):
            if argv == ['modinfo','-F','vermagic',str(target)]:
                return owner.CommandResult('different-kernel SMP', '', 0)
            return run_command(runner, argv, **kwargs)
        with patch.object(GuestRunner, 'run', wrong_kernel_readback):
            try:
                provider('apt-accept', state, digest)
            except owner.ContractError as error:
                assert 'native module identity differs' in str(error)
            else:
                raise AssertionError('conflicting module readback accepted')
        assert owner.apt_ticket()['phase'] == 'released' and not owner.DEFAULT_RECORD.exists()
        native_steps = Path('/fixture/steps').read_bytes()
        publish = owner.publish_facade
        def interrupted_publish():
            publish()
            raise InterruptedError('interrupted after neutral activation')
        with patch.object(owner, 'publish_facade', interrupted_publish):
            try:
                recovery.takeover_package(station, state, provider, recovery.native_install)
            except InterruptedError:
                pass
            else:
                raise AssertionError('missing activation interruption')
        assert Path('/fixture/steps').read_bytes() == native_steps
        assert owner.apt_ticket()['phase'] == 'activating' and recovery.takeover_phase() == 'package'
        installed = Path('/usr/libexec/rp1-gpclk-dkms/package_preflight.py')
        original = installed.read_bytes()
        installed.write_bytes(original + b'\n# changed after acceptance\n')
        try:
            recovery.takeover_package(station, state, provider, recovery.native_install)
        except owner.ContractError as error:
            assert 'installed package file hash differs' in str(error)
        else:
            raise AssertionError('changed installed provider accepted on activation retry')
        assert recovery.takeover_phase() == 'package' and station.active is None
        installed.write_bytes(original)
        before = Path('/fixture/steps').read_bytes()
        def interrupt_handback(system, record):
            assert owner.apt_ticket()['phase'] == 'complete'
            raise InterruptedError('interrupted before station handback')
        with patch.object(recovery, 'activate_takeover_neutral', interrupt_handback):
            try:
                recovery.takeover_package(station, state, provider, recovery.native_install)
            except InterruptedError:
                pass
            else:
                raise AssertionError('missing application handback interruption')
        record = owner.load_ownership_record(owner.DEFAULT_RECORD)[0]
        passive = {k: v for k, v in record.items() if k != 'runtime'}
        for changed in (passive, dict(record, runtime=dict(record['runtime'], bindingSha256='f'*64))):
            owner.atomic_json(owner.DEFAULT_RECORD, changed)
            try:
                recovery.takeover_package(station, state, provider, recovery.native_install)
            except owner.ContractError as error:
                assert str(error) in ('completed native handoff differs from installed ownership', 'completed successor runtime receipt changed')
            else:
                raise AssertionError('completed journal authorized a changed runtime receipt')
            assert recovery.takeover_phase() == 'package' and station.active is None
        owner.atomic_json(owner.DEFAULT_RECORD, record)
        recovery.takeover_package(station, state, provider, recovery.native_install)
        assert Path('/fixture/steps').read_bytes() == before
        assert recovery.takeover_phase() == 'selection' and station.active is None
        before = Path('/fixture/steps').read_bytes()
        recovery.takeover_package(station, state, provider, recovery.native_install)
        assert Path('/fixture/steps').read_bytes() == before
        assert owner.apt_ticket()['phase'] == 'complete' and not station.configuration()['transmit']
        assert 'installation-status' in operations and station.ownership()['runtime'] == receipt(manifest, kernel)
        print('VERIFIED', old['debianVersion'], '->', manifest['debianVersion'], Path('/fixture/steps').read_text())


if __name__ == '__main__':
    exercise()
