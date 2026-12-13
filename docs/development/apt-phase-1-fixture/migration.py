# SPDX-License-Identifier: MIT
"""Fresh installer-to-package transitions, only inside the populated ARM64 guest."""
import json
from pathlib import Path
import shutil
import subprocess
import time
import schedule_guest as schedule

import direct_driver as driver
from direct_driver import apt, owner, provider, recovery, trace, vm


MARKER = Path('/fixture/migrated.json')


BLOCKED = vm.ROOT/'pending-module.json'


def block_module_loading():
    trace.guard()
    assert not Path('/sys/module/rp1_gpclk_dkms').exists()
    Path('/proc/sys/kernel/modules_disabled').write_text('1')
    assert apt.needs_module_reboot()


def pending_module(before, boots):
    trace.guard()
    boot = trace.BOOT.read_text().strip()
    assert boot not in boots and apt.driver_record()['moduleRebootBoot'] == boot
    assert recovery.takeover_phase() == 'package' and not trace.BINDING.exists()
    assert not schedule.intent()['effective'] and not schedule.GRANT.exists()
    assert not vm.output('dpkg', '--audit')
    assert vm.output('dpkg-query','-W','-f=${Version}',apt.DRIVER) == '1.1.5-1'
    for _ in range(2):
        vm.run('systemctl','start',apt.REBOOT_UNIT)
        assert apt.REBOOT_NOTICE.read_bytes() == b'module-loading-disabled\n'
        assert apt.REBOOT_MARKER.is_file()
        assert apt.REBOOT_PACKAGES.read_text().splitlines().count(apt.DRIVER) == 1
        assert not schedule.GRANT.exists() and recovery.takeover_phase() == 'package'
    trace.audit()
    BLOCKED.write_text(json.dumps(dict(before=before, boots=boots+[boot])))
    print('REBOOT REQUIRED', boot, flush=True)


def module_boot(name):
    trace.guard()
    prior = json.loads(BLOCKED.read_bytes())
    assert trace.BOOT.read_text().strip() not in prior['boots']
    assert apt.REBOOT_NOTICE.exists() and not apt.REBOOT_MARKER.exists()
    assert apt.REBOOT_UNIT in trace.property_of('multi-user.target','Wants').split()
    assert trace.property_of(trace.DAEMON,'MainPID') == '0'
    trace.begin()
    if len(prior['boots']) == 1:
        block_module_loading()
    trace.start_and_wait('start', *apt.UNITS[:2])
    vm.run('systemctl','start',apt.REBOOT_UNIT)
    journal = vm.output('journalctl','-b','-u',apt.REBOOT_UNIT,'--no-pager','-o','cat')
    print(journal, flush=True)
    if len(prior['boots']) == 1:
        assert journal.count('must reboot') == 1
        pending_module(prior['before'], prior['boots'])
        return
    assert journal.count('driver recovery finished') == 1
    assert not apt.REBOOT_NOTICE.exists() and not apt.RESUME.exists()
    assert not apt.REBOOT_MARKER.exists()
    schedule.finish(schedule.SCENARIO.read_text().strip(), prior['before'], journal, migration=name.split('-')[0])
    vm.run('systemctl','start',apt.REBOOT_UNIT)
    assert trace.property_of(apt.REBOOT_UNIT,'ConditionResult') == 'no'
    BLOCKED.unlink()
    print('MIGRATED', name, flush=True)


def enabled(name, manifest, custom, original):
    kind, options = name.split('-', 1)
    reboot = options.endswith('-module')
    options = options.removesuffix('-module')
    scenario = ('provider-' if kind == 'driver' else 'combined-') + options
    assert schedule.matches(scenario)
    schedule.SCENARIO.write_text(scenario)
    before = schedule.seed(scenario)
    baseline = vm.snapshot()
    packages = {'app':['wsprrypi'], 'joint':['wsprrypi', apt.DRIVER], 'driver':[apt.DRIVER]}[kind]
    if kind != 'driver':
        failure = driver.command('install', *packages, success=False)
        assert 'exit status 73' in failure and apt.PENDING.exists()
        assert not schedule.GRANT.exists() and trace.property_of(trace.DAEMON, 'MainPID') == '0'
        if kind == 'app':
            time.sleep(62)  # Miss a full recurrence during interrupted configuration.
    if reboot:
        apt.REBOOT_MARKER.write_bytes(b'Other package request\n')
        apt.REBOOT_PACKAGES.write_bytes(b'other-package')
        block_module_loading()
    if reboot and kind == 'driver':
        # Exercise interactive terminal rendering with a real pseudo-terminal.
        output = vm.output('script', '-qec', 'DEBIAN_FRONTEND=readline apt -y install rp1-gpclk-dkms', '/dev/null')
        print(output, flush=True)
    else:
        output = driver.command('install', *packages)
    if reboot:
        assert 'must reboot' in output and 'Transmission is off' in output
        assert apt.REBOOT_MARKER.read_bytes() == b'Other package request\n'
        assert apt.REBOOT_PACKAGES.read_text().splitlines() == ['other-package', apt.DRIVER]
        driver.ordinary_package(2)
        pending_module(before, [])
        return
    schedule.finish(scenario, before, output, migration=kind)
    assert (custom.stat().st_ino, apt.file_digest(custom)) == original
    after = vm.snapshot()
    for key in ('files','history','history_inode'):
        assert baseline[key] == after[key], key
    assert not apt.PENDING.exists() and not apt.RESUME.exists()
    if kind == 'driver':
        apt.verify_script_station(manifest)
        assert not vm.NEW.exists() and not apt.takeover_complete(manifest)
    else:
        assert apt.takeover_complete(manifest) and not vm.OLD.exists()
    print('MIGRATED', name, flush=True)


def migrate(name):
    trace.guard()
    driver.board()
    if BLOCKED.exists():
        return module_boot(name)
    custom = Path('/var/www/html/wsprrypi/custom.css')
    def retained(binary, base):
        vm.ready(binary)
        vm.verify_idle_backend(binary, hold=False, pin=pin)
        vm.verify_services(binary, base)
        vm.retained()
        assert (custom.stat().st_ino, apt.file_digest(custom)) == original
        assert not apt.PENDING.exists() and not apt.RESUME.exists()
        assert not vm.output('dpkg', '--audit')
        now = json.loads(vm.output(binary, '--route-observation'))
        assert all(now[k] == actual[k] for k in ('route', 'backend', 'transmit'))
        if name == 'disabled':
            assert not owner.DEFAULT_RECORD.exists() and not trace.BINDING.exists() and not provider.Station.device.exists()
        else:
            assert provider.Station().active == route
        print('RETAINED', name, binary, route, flush=True)
    if MARKER.exists():
        saved = json.loads(MARKER.read_text())
        assert saved['boot'] != trace.BOOT.read_text() and saved['name'] == name
        pin, route, actual = saved['pin'], saved['route'], saved['actual']
        original = tuple(saved['original'])
        assert apt.takeover_complete(json.loads((vm.ROOT/'reviewed.json').read_text()))
        trace.start_and_wait('start', *apt.UNITS[:2])
        retained(vm.NEW, apt.VENDOR)
        assert not trace.failed()
        print('MIGRATED', name, flush=True)
        return

    if subprocess.run(['dpkg-query', '-W', apt.DRIVER]).returncode != 0:
        vm.run('dpkg', '-i', '/fixture/released.deb')
    assert vm.output('dpkg-query', '-W', '-f=${Version}', apt.DRIVER) == '1.1.2-1'
    shutil.copyfile('/input/current.deb', '/fixture/released.deb')
    pin = 20 if name == 'gpio20' else 4
    if pin == 20 or name == 'si5351':
        ini = Path('/src/config/wsprrypi.ini')
        text = ini.read_text().replace('Transmit Pin = 4', f'Transmit Pin = {pin}')
        if name == 'si5351':
            text = text.replace('Transmit Backend = gpio', 'Transmit Backend = si5351')
        ini.write_text(text)
    Path('/fixture/ordinary').write_text('migration')
    vm.prepare(driver=True)
    history = vm.populate(pin=pin)
    vm.put(custom, b'/* retained site customization */')
    original = (custom.stat().st_ino, apt.file_digest(custom))
    actual = json.loads(vm.output(vm.OLD, '--route-observation'))
    print('INITIAL', actual, flush=True)
    assert actual['route'] == f'gpio{pin}' and actual['transmit'] is False
    assert actual['backend'] == ('si5351' if name == 'si5351' else 'rp1-gpclk')
    route = None if name in ('fresh', 'clear', 'si5351', 'disabled') else actual['route']
    if name != 'disabled':
        provider.exercise(prepare_only=True, transmit=False, initial_route='gpio4' if name == 'clear' else route)
        if name == 'clear':
            provider.Station().release_route('gpio4')
        assert provider.Station().active == route
        provider.facts.write_text(json.dumps({key:actual[key] for key in ('backend','transmit','route')}))
    driver.test_adapters()
    trace.install_units()
    if name != 'disabled':
        trace.bind()
    trace.begin()
    manifest = json.loads((vm.ROOT/'reviewed.json').read_text())
    with vm.guest_board():
        apt.enrollment(vm.REPO.as_uri(), vm.ROOT/'key', (vm.ROOT/'fingerprint').read_text(),
                       web='disabled' if name.startswith('policy-') else None,
                       predecessor=manifest, rp1='disabled' if name == 'disabled' else 'preserve')
    for path in Path('/etc/apt/sources.list.d').iterdir():
        if path != apt.SOURCE:
            path.unlink()
    Path('/etc/apt/sources.list').write_text('')
    assert recovery.takeover_phase() is None and owner.apt_ticket() is None
    assert not any(p.exists() for p in (apt.PENDING, apt.RESUME, recovery.PACKAGE_INTENT, recovery.PACKAGE_COMPLETE))
    driver.command('update')
    def snapshot():
        return {u:tuple(trace.property_of(u, k) for k in
                    ('UnitFileState','ActiveState','InvocationID','MainPID','NRestarts')) for u in apt.UNITS}

    if name == 'unattended':
        trace.guard()
        rules = Path('/etc/apt/apt.conf.d/99fixture-unattended')
        rules.write_text("""#clear Unattended-Upgrade::Origins-Pattern;
#clear Unattended-Upgrade::Allowed-Origins;
Unattended-Upgrade::Origins-Pattern { "codename=trixie"; };
Unattended-Upgrade::Automatic-Reboot "false";
Unattended-Upgrade::MinimalSteps "true";
""")
        assert trace.property_of(trace.DAEMON,'ActiveState') == 'active'
        baseline = snapshot()
        vm.run('unattended-upgrade','--debug')
        print('DRIVER UNCHANGED', snapshot(), flush=True)
        assert snapshot() == baseline
        assert vm.output('dpkg-query','-W','-f=${Version}',apt.DRIVER)=='1.1.5-1'
        assert (vm.ROOT/'retired-once').read_text()=='1.1.2-1'
        retained(vm.OLD, apt.OLD_UNITS)
        apt.rp1_selection(completed=True)
        trace.audit(quiet=True)
        history.close()
        print('MIGRATED', name, flush=True)
        return
    if name in ('policy-app','policy-joint'):
        trace.guard()
        maintenance, daemon, web = apt.UNITS
        vm.run('systemctl','disable',daemon)
        if name == 'policy-app':
            vm.run('systemctl','stop',maintenance)
        baseline = snapshot()
        print('SERVICE BASELINE', baseline, flush=True)
        assert baseline[daemon][:2] == ('disabled','active')
        assert baseline[web][:2] == ('disabled','inactive')
        (vm.ROOT/'retry').touch()
        packages = ['wsprrypi'] + ([apt.DRIVER] if name == 'policy-joint' else [])
        driver.command('install',*packages)
        if baseline[maintenance][1]=='active': vm.ready(vm.NEW)
        after = snapshot()
        print('SERVICE AFTER',after,flush=True)
        for u in apt.UNITS:
            assert after[u][:2] == baseline[u][:2] and after[u][4] == baseline[u][4]
            if baseline[u][1]=='active':
                assert after[u][2] != baseline[u][2]
                apt.verify_running_image(u, vm.NEW)
        trace.audit()
        vm.run('systemctl','mask',web)
        vm.run('systemctl','daemon-reload')
        held = snapshot()
        assert held[web][0]=='masked'
        trace.begin()
        driver.command('install','--reinstall','wsprrypi')
        print('REINSTALL',snapshot(),flush=True)
        assert snapshot()==held
        trace.audit(quiet=True)
        assert not apt.PENDING.exists() and not apt.RESUME.exists()
        tree = vm.ROOT/'package'
        control = tree/'DEBIAN/control'
        control.write_text(control.read_text().replace('4.0~phase1','4.0~phase2'))
        with (tree/'usr/bin/wsprrypi').open('ab') as fp:
            fp.write(b'fixture successor')
        vm.package_checksums(tree)
        vm.run('dpkg-deb','-Zgzip','-z1','--build',tree,vm.REPO/'pool/successor.deb')
        vm.sign_repository()
        driver.command('update')
        driver.command('install','wsprrypi')
        if baseline[maintenance][1]=='active': vm.ready(vm.NEW)
        final = snapshot()
        print('SERVICE SUCCESSOR',final,flush=True)
        for u in apt.UNITS:
            assert final[u][:2] == held[u][:2] and final[u][4] == held[u][4]
            if held[u][1]=='active':
                assert final[u][2] != held[u][2]
                apt.verify_running_image(u, vm.NEW)
        trace.audit()
        history.close()
        print('MIGRATED',name,flush=True)
        return
    if '-on-' in name:
        enabled(name, manifest, custom, original)
        history.close()
        return
    if name in ('gpio4', 'gpio20', 'clear'):
        driver.command('install', apt.DRIVER)
        retained(vm.OLD, apt.OLD_UNITS)
        apt.verify_script_station(manifest)
        apt.rp1_selection(completed=route is not None)
    packages = ['wsprrypi', apt.DRIVER] if name == 'joint' else ['wsprrypi']
    driver.command('install', *packages, success=False)
    assert (vm.ROOT/'retry').exists() and apt.PENDING.exists()
    vm.retained()
    driver.command('install', *packages)
    retained(vm.NEW, apt.VENDOR)
    assert apt.takeover_complete(manifest)
    if name == 'app':
        driver.command('install', apt.DRIVER)
        retained(vm.NEW, apt.VENDOR)
    if name not in ('fresh', 'si5351', 'disabled'):
        apt.rp1_selection(completed=route is not None)
    tree = vm.ROOT/'package'
    control = tree/'DEBIAN/control'
    control.write_text(control.read_text().replace('4.0~phase1', '4.0~phase2'))
    vm.package_checksums(tree)
    vm.run('dpkg-deb', '-Zgzip', '-z1', '--build', tree, vm.REPO/'pool/successor.deb')
    vm.sign_repository()
    driver.command('update')
    driver.command('install', 'wsprrypi')
    assert vm.output('dpkg-query', '-W', '-f=${Version}', 'wsprrypi') == '4.0~phase2'
    assert apt.takeover_complete(manifest)
    retained(vm.NEW, apt.VENDOR)
    driver.ordinary_package(3)
    retained(vm.NEW, apt.VENDOR)
    assert trace.failed() == {trace.SENTINEL}
    version = vm.output('dpkg-query', '-W', '-f=${Version}', apt.DRIVER)
    if name in ('fresh', 'si5351', 'disabled'):
        assert version == '1.1.2-1' and not (vm.ROOT/'retired-once').exists()
    else:
        assert version == '1.1.5-1' and (vm.ROOT/'retired-once').read_text() == '1.1.2-1'
    assert json.loads(apt.CONFIG.read_text())['rp1'] == ('disabled' if name == 'disabled' else 'preserve')
    history.close()
    MARKER.write_text(json.dumps(dict(boot=trace.BOOT.read_text(), name=name, actual=actual,
                                      original=original, route=route, pin=pin)))
    print('SUCCESSOR VERIFIED', name, version, flush=True)


if __name__ == '__main__':
    migrate(Path('/fixture/migration').read_text().strip())
