#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Driver-first installation on the disposable populated systemd guest."""
import json
import os
import signal
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

import populated as vm
from populated import apt, provider
from provider_handoff import owner, recovery

HERE = Path(__file__).resolve().parent
MARK = vm.ROOT/'reboot-id'


class RunningStation(provider.Station):
    def quiesce_for_takeover(self):
        vm.run('systemctl','restart',apt.UNITS[1])
        vm.verify_idle_backend(vm.OLD)
        super().quiesce_for_takeover()


def release_bootstrap(state, selector, policy):
    # Replace only remote release/source transport in this offline guest.
    assert policy == 'explicit-source' and selector == 'release:v1.1.3'
    entry = state/'provider-source/scripts/provider_lifecycle.py'
    vm.put(entry, (f'import sys\nsys.path.insert(0,{str(HERE)!r})\nfrom direct_driver import lifecycle\nsys.exit(lifecycle())\n').encode())
    return entry, selector


class OfflineGitHub:
    def __init__(self, token):
        self.release = json.loads(Path('/fixture/release.json').read_bytes())

    def json(self, url):
        assert url == owner.API_BASE+'/releases/tags/v1.1.3'
        return self.release

    def tag_commit(self, tag):
        refs = dict(reversed(line.split()) for line in Path('/fixture/refs.txt').read_text().splitlines())
        commit = refs['refs/tags/'+tag+'^{}']
        assert commit == vm.output('git','-C','/release','rev-parse','HEAD')
        return commit

    def bytes(self, url, **options):
        assets = owner.release_assets(self.release)
        name = next(key for key,value in assets.items() if value == url)
        return (Path('/fixture/mirror')/name).read_bytes()


def lifecycle():
    manifest = json.loads((Path('/input')/owner.MANIFEST_NAME).read_bytes())
    old = json.loads((Path('/previous')/owner.MANIFEST_NAME).read_bytes())
    kernel = next(Path('/lib/modules').glob('*2712')).name
    if 'prepare' in sys.argv:
        if (vm.ROOT/'kill-planner').exists():
            parent = int(Path(f'/proc/{os.getppid()}/status').read_text().split('PPid:')[1].split()[0])
            command_line = Path(f'/proc/{parent}/cmdline').read_bytes().split(b'\0')
            assert command_line[-3:] == [os.fsencode(apt.TOOL),b'before',b'']
            (vm.ROOT/'kill-planner').unlink()
            os.kill(parent,signal.SIGKILL)
            return 73
        def checkout(directory, selector, commit, runner):
            identity = owner.validate_checkout('/release', runner)
            assert selector == 'commit' and commit == identity['commit']
            return identity
        with patch.object(owner,'GitHubClient',OfflineGitHub), patch.object(owner,'clone_exact',checkout):
            tree = '/sys/firmware/devicetree/base/'
            return owner.main([*sys.argv[1:],'--model-file',tree+'model','--compatible-file',tree+'compatible'])
    with provider.device_runtime(RunningStation(),kernel,manifest,old,[]):
        if 'apt-check' in sys.argv and (vm.ROOT/'kill-review').exists():
            pid = os.getppid()
            command_line = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
            assert command_line[-3:] == [os.fsencode(apt.TOOL),b'before',b'']
            (vm.ROOT/'kill-review').unlink()
            os.kill(pid,signal.SIGKILL)
            return 73
        if 'apt-check' in sys.argv and (vm.ROOT/'refuse-review').exists():
            return 73
        if 'apt-accept' in sys.argv and (vm.ROOT/'interrupt-accept').exists():
            result = owner.main()
            (vm.ROOT/'interrupt-accept').unlink()
            return result or 73
        fault = vm.ROOT/'release-fault'
        if 'apt-release' in sys.argv and fault.exists():
            point = fault.read_text()
            if point == 'before':
                fault.write_text('binding')
                return 73
            if point == 'binding':
                runtime_call = owner.runtime_call
                def refuse_plan(runner, entry, operation, *args):
                    if operation == 'update-plan':
                        fault.write_text('after')
                        raise owner.ContractError('update binding is invalid')
                    return runtime_call(runner, entry, operation, *args)
                with patch.object(owner, 'runtime_call', refuse_plan):
                    return owner.main()
            result = owner.main()
            fault.unlink()
            return result or 73
        return owner.main()


def test_adapters():
    shutil.copyfile('/src/config/rp1-provider-requirements.json',apt.RUNTIME/'rp1-provider-requirements.json')
    for name in ('runtime_reconcile.py','rp1_gpclk_dkms_install.py','route_application.py'):
        source = Path('/src/scripts')/name
        body = source.read_text()
        if name == 'rp1_gpclk_dkms_install.py':
            index = body.index("if __name__")
            body = body[:index]+f"""if __name__=='__main__' and sys.argv[1]=='prepare':
    sys.path.insert(0,{str(HERE)!r})
    from direct_driver import release_bootstrap
    bootstrap = release_bootstrap
"""+body[index:]
        if name == 'runtime_reconcile.py':
            index = body.index("if __name__")
            body = body[:index]+f"sys.path.insert(0,{str(HERE)!r})\nfrom direct_driver import RunningStation as Linux\n"+body[index:]
        vm.put(apt.RUNTIME/name,body.encode(),0o755)


def board():
    vm.run('mount','-t','tmpfs','tmpfs','/sys/firmware')
    tree = Path('/sys/firmware/devicetree/base')
    vm.put(tree/'model',b'Raspberry Pi 5 Model B\0')
    vm.put(tree/'compatible',b'raspberrypi,5-model-b\0brcm,bcm2712\0')


def command(*args, success=True, cwd=None):
    result = subprocess.run(['apt','-y',*args],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,cwd=cwd)
    print(result.stdout,flush=True)
    assert (result.returncode == 0) == success, result.returncode
    return result.stdout


def ordinary_package(version):
    tree = vm.ROOT/'ordinary'
    vm.put(tree/'DEBIAN/control',f'Package: station-fixture-maintenance\nVersion: {version}\nArchitecture: all\nMaintainer: Fixture <fixture@example.invalid>\nDescription: Guest maintenance probe\n'.encode())
    archive = vm.ROOT/f'maintenance-{version}.deb'
    vm.run('dpkg-deb','--build',tree,archive)
    command('install',str(archive))


def interrupted():
    assert recovery.takeover_phase() == 'package'
    assert provider.Station().active is None and not provider.Station().configuration()['transmit']
    assert not recovery.package_switch_available()
    try:
        recovery.operator_switch(RunningStation(),'gpio20','c'*64,'a'*64,True)
    except recovery.installer.ContractError as error:
        assert 'transaction holds route selection' in str(error)
    else:
        raise AssertionError('operator switch entered during native maintenance')
    vm.retained()


def verify_refusal_before_takeover():
    assert not any(p.exists() for p in (apt.RESUME,apt.DRIVER_DRAFT))
    assert not list(apt.ROOT.glob('rp1-plan-*'))
    assert owner.apt_ticket() is None and owner.DEFAULT_RECORD.is_file()
    assert recovery.takeover_phase() is None and RunningStation().active == 'gpio4'
    assert vm.output('dpkg-query','-W','-f=${Version}',apt.DRIVER) == '1.1.2-1'
    vm.retained()


def admission_regressions():
    optout = Path('/etc/rp1-gpclk-dkms/disable-dkms')
    vm.put(optout,b'1\n')
    assert 'inactive driver policy' in command('install',apt.DRIVER,success=False)
    verify_refusal_before_takeover()
    optout.unlink()
    (vm.ROOT/'kill-planner').touch()
    command('install',apt.DRIVER,success=False)
    assert apt.DRIVER_DRAFT.exists() and not apt.RESUME.exists() and recovery.takeover_phase() is None
    (vm.ROOT/'kill-review').touch()
    command('install',apt.DRIVER,success=False)
    assert apt.driver_record()['phase'] == 'releasing' and recovery.takeover_phase() is None
    assert owner.apt_ticket() is None and not recovery.PACKAGE_INTENT.exists()
    tree = vm.ROOT/'different-driver'
    source = Path('/fixture/released.deb')
    vm.put(tree/'DEBIAN/control',subprocess.check_output(['dpkg-deb','-f',source]))
    archive = vm.REPO/'pool/driver.deb'
    vm.run('dpkg-deb','--build',tree,archive)
    vm.sign_repository()
    command('update')
    assert 'APT candidate differs' in command('install',apt.DRIVER,success=False)
    verify_refusal_before_takeover()
    shutil.copyfile(source,archive)
    vm.sign_repository()
    command('update')
    refusal = vm.ROOT/'refuse-review'
    refusal.touch()
    assert 'provider returned malformed structured result' in command('install',apt.DRIVER,success=False)
    verify_refusal_before_takeover()
    refusal.unlink()


def initial():
    board()
    vm.run('dpkg','-i','/fixture/released.deb')
    shutil.copyfile('/input/current.deb','/fixture/released.deb')
    vm.prepare(driver=True)
    history = vm.populate()
    download = vm.ROOT/'operator-download'
    download.mkdir(mode=0o700)
    filename = 'rp1-gpclk-dkms_1.1.3-1_all.deb'
    shutil.copyfile('/fixture/released.deb',download/filename)
    ordinary_package(1)
    provider.exercise(prepare_only=True)
    command('install','./'+filename,success=False,cwd=download)
    assert vm.output('dpkg-query','-W','-f=${Version}',apt.DRIVER) == '1.1.2-1'
    assert owner.DEFAULT_RECORD.is_file() and provider.Station().active == 'gpio4'
    assert recovery.takeover_phase() is None
    vm.retained()
    test_adapters()
    manifest = json.loads((vm.ROOT/'reviewed.json').read_text())
    with vm.guest_board():
        apt.enrollment(vm.REPO.as_uri(),vm.ROOT/'key',(vm.ROOT/'fingerprint').read_text(),predecessor=manifest)
    assert recovery.takeover_phase() is None and provider.Station().active == 'gpio4'
    for path in Path('/etc/apt/sources.list.d').iterdir():
        if path != apt.SOURCE:
            path.unlink()
    Path('/etc/apt/sources.list').write_text('')
    command('update')
    admission_regressions()
    (vm.ROOT/'release-fault').write_text('before')
    command('install',apt.DRIVER,success=False)
    interrupted()
    assert owner.apt_ticket() is None and owner.DEFAULT_RECORD.is_file()
    receipt = owner.DEFAULT_RECORD.read_bytes()
    command('install',apt.DRIVER,success=False)
    interrupted()
    ticket = owner.apt_ticket()
    assert ticket['phase'] == 'releasing' and ticket['predecessor'] == json.loads(receipt)
    assert owner.DEFAULT_RECORD.read_bytes() == receipt
    assert (vm.ROOT/'release-fault').read_text() == 'after'
    command('install',apt.DRIVER,success=False)
    interrupted()
    assert owner.apt_ticket()['phase'] == 'released' and not owner.DEFAULT_RECORD.exists()
    # Simulate loss of the APT process after successful native unpack.
    wrapper = Path('/fixture/direct-dpkg')
    vm.put(wrapper,b'#!/bin/sh\nfor arg do\n if [ "$arg" = --unpack ]; then\n /usr/bin/dpkg "$@" || exit $?\n exit 73\n fi\ndone\nexec /usr/bin/dpkg "$@"\n',0o755)
    Path('/etc/apt/apt.conf.d/99fixture').write_text(f'Dir::Bin::dpkg "{wrapper}";\n')
    command('install','./'+filename,success=False,cwd=download)
    assert vm.output('dpkg-query','-W','-f=${db:Status-Status}',apt.DRIVER) == 'unpacked'
    interrupted()
    history.close()
    vm.put(MARK,Path('/proc/sys/kernel/random/boot_id').read_bytes())


def resume():
    board()
    assert MARK.read_bytes() != Path('/proc/sys/kernel/random/boot_id').read_bytes()
    interrupted()
    vm.run('systemctl','start',*apt.UNITS[:2])
    vm.verify_idle_backend(vm.OLD)
    Path('/etc/apt/apt.conf.d/99fixture').unlink()
    optout = Path('/etc/rp1-gpclk-dkms/disable-dkms')
    vm.put(optout,b'1\n')
    refused = subprocess.run(['dpkg','--configure','-a'],capture_output=True,text=True)
    assert refused.returncode and 'inactive driver policy' in refused.stderr, refused
    assert vm.output('dpkg-query','-W','-f=${db:Status-Status}',apt.DRIVER) == 'unpacked'
    interrupted()
    optout.unlink()
    if Path('/fixture/apt-retry').exists():
        command('install',apt.DRIVER)
    else:
        (vm.ROOT/'interrupt-accept').touch()
        assert subprocess.run(['dpkg','--configure','-a']).returncode != 0
        assert owner.apt_ticket()['phase'] == 'complete'
        assert vm.output('dpkg-query','-W','-f=${db:Status-Status}',apt.DRIVER) == 'installed'
        interrupted()
        vm.run('dpkg','--configure','-a')
    assert recovery.takeover_phase() == 'selection' and recovery.package_switch_available()
    command('install',apt.DRIVER)
    vm.verify_services(vm.OLD,apt.OLD_UNITS)
    vm.retained()
    assert not vm.NEW.exists() and provider.Station().active is None
    station = RunningStation()
    def select(op,args=()):
        if op == 'route-ensure':
            station.observe_route('exact_ready','gpio20')
            station.config['route'] = 'gpio20'
            provider.facts.write_text(json.dumps(station.config))
            return dict(operation=op,planSha256='c'*64,response={'status':'restored'})
        return provider.Station.call(station,op,args)
    with patch.object(station,'call',side_effect=select):
        recovery.operator_switch(station,'gpio20','c'*64,'a'*64,True)
    ordinary_package(2)
    assert vm.output('dpkg-query','-W','-f=${Version}','station-fixture-maintenance') == '2'
    assert RunningStation().active == 'gpio20' and recovery.takeover_phase() == 'complete'
    assert RunningStation().configuration()['transmit'] is False
    vm.retained()
    print('DIRECT_DRIVER_VERIFIED',flush=True)


if __name__ == '__main__':
    assert Path('/fixture/populated-test-only').is_file()
    (resume if MARK.exists() else initial)()
