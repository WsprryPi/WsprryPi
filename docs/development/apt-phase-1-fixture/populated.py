#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Offline Phase 1 station. Requires the dedicated systemd VM and synthetic RP1 device."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import sqlite3
import subprocess
import sys
import time
from unittest.mock import patch

sys.path[:0] = ['/src/scripts', '/src/docs/development/apt-phase-1-fixture']
import apt_enrollment as apt
import copy_exe
import provider_handoff as provider
from enrollment_test import guest_board

ROOT = Path('/fixture/populated')
STATE = Path('/var/lib/wsprrypi/application-state')
OLD = apt.OLD_BINARY
NEW = Path('/usr/bin/wsprrypi')
INI = Path('/usr/local/etc/wsprrypi.ini')
REPO = ROOT/'repository'
TEST = Path(__file__).resolve()
HISTORY = Path('/var/lib/wsprrypi-history/history-receipts.sqlite3')


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def output(*args):
    return subprocess.check_output(args,text=True).strip()


def put(path, data, mode=0o644):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)
    path.chmod(mode)


def rendered(unit, binary):
    template, args = {
        apt.UNITS[0]: ('maintenance','--maintenance-worker --role pi'),
        apt.UNITS[1]: ('generic',f'-J --state-directory {STATE} --backend simulated --no-web'),
        apt.UNITS[2]: ('browser','--web-service'),
    }[unit]
    text = (Path('/src/systemd')/(template+'.service')).read_text()
    if unit == apt.UNITS[1]:
        text += '\n[Service]\nEnvironment=WSPRRYPI_DISABLE_HARDWARE_ACCESS=1\n'
    for key,value in {'%SEMANTIC_VERSION%':'phase1','%DAEMON_NAME%':unit,
                      '%EXEC_START%':f'{binary} {args}','%SYSLOG_IDENTIFIER%':unit[:-8]}.items():
        text = text.replace(key,value)
    return text.encode()


def package_checksums(tree):
    sums = [f"{apt.file_digest(path,'md5')}  {path.relative_to(tree)}" for path in sorted((tree/'usr').rglob('*')) if path.is_file()]
    put(tree/'DEBIAN/md5sums', ('\n'.join(sums)+'\n').encode())


def prepare(driver=False):
    if Path('/fixture/initial.deb').is_file():
        from direct_driver import board
        board()
        run('dpkg','-i','/fixture/initial.deb')
    ROOT.mkdir(mode=0o755)
    pool = REPO/'pool'
    pool.mkdir(parents=True)
    tree = ROOT/'package'
    put(tree/'DEBIAN/control',b'Package: wsprrypi\nVersion: 4.0~phase1\nArchitecture: arm64\nMaintainer: Test <test@example.invalid>\nDepends: rp1-gpclk-dkms (= 2.0.0-1)\nDescription: Simulated Phase 1 station\n')
    if Path('/fixture/ordinary').exists() or Path('/fixture/migration').exists():
        control = tree/'DEBIAN/control'
        control.write_text(control.read_text().replace('(= 2.0.0-1)', '(>= 2.0.0-1)'))
    put(tree/'DEBIAN/postinst',f'''#!/bin/sh
set -eu
test -f {apt.PENDING}
if test ! -f {ROOT}/retry; then touch {ROOT}/retry; exit 73; fi
'''.encode(),0o755)
    put(tree/'usr/bin/wsprrypi',Path('/input/station').read_bytes(),0o755)
    references = {str(OLD):apt.file_digest(Path('/input/station'))}
    for unit in apt.UNITS:
        put(tree/'usr/lib/systemd/system'/unit, rendered(unit,NEW))
        references[str(apt.OLD_UNITS/unit)] = hashlib.sha256(rendered(unit,OLD)).hexdigest()
    package_checksums(tree)
    put(ROOT/'reviewed.json',apt.json_bytes(references),0o600)
    run('dpkg-deb','-Zgzip','-z1','--build',tree,pool/'station.deb')
    if driver:
        shutil.copyfile('/fixture/released.deb',pool/'driver.deb')
    home = ROOT/'gnupg'
    home.mkdir(mode=0o700)
    gpg = ['gpg','--homedir',str(home),'--batch','--passphrase','']
    run(*gpg,'--quick-generate-key','Disposable station <station@example.invalid>','ed25519','sign','0')
    put(ROOT/'key',subprocess.check_output([*gpg,'--export']))
    fp = next(line.split(':')[9] for line in output(*gpg,'--with-colons','--list-keys').splitlines() if line.startswith('fpr:'))
    (ROOT/'fingerprint').write_text(fp)
    sign_repository()
    print('CANDIDATE',apt.file_digest(pool/'station.deb'),flush=True)


def sign_repository():
    dist = REPO/'dists/trixie'
    index = dist/'main/binary-arm64/Packages'
    put(index,subprocess.check_output(['dpkg-scanpackages','pool','/dev/null'],cwd=REPO))
    release = subprocess.check_output(['apt-ftparchive','-o','APT::FTPArchive::Release::Codename=trixie','release',dist])
    run('gpg','--homedir',str(ROOT/'gnupg'),'--batch','--yes','--output',dist/'InRelease','--clearsign',input=release)


def db_state():
    db = next(STATE.glob('generation-*/state.sqlite3'))
    with sqlite3.connect(f'file:{db}?mode=ro',uri=True) as conn:
        assert conn.execute('pragma integrity_check').fetchone() == ('ok',)
        return {row[0]:hashlib.sha256(row[1] if isinstance(row[1],bytes) else row[1].encode()).hexdigest() for row in conn.execute('select kind,payload from records')}


def verify_services(binary, base, *, unchanged=None):
    for unit in apt.UNITS:
        actual = Path(output('systemctl','show',unit,'-p','FragmentPath','--value')).resolve()
        assert actual == base/unit, (actual,base/unit)
        assert f'path={binary} ;' in output('systemctl','show',unit,'-p','ExecStart','--value')
        active = unit != apt.UNITS[2]
        pid = int(output('systemctl','show',unit,'-p','MainPID','--value'))
        assert (pid > 1) == active
        if active:
            exe = Path(f'/proc/{pid}/exe')
            if unchanged is not None:
                # Identical archive reinstall keeps the process even when
                # dpkg unlinks its inode. Check PID, original path, and bytes.
                assert pid == unchanged[unit]
                assert os.readlink(exe) in (str(binary), str(binary)+' (deleted)')
                assert apt.file_digest(exe) == apt.file_digest(binary)
            else:
                assert os.path.samefile(exe, binary)
        if binary == NEW:
            assert output('dpkg-query','-S',actual) == f'wsprrypi: {actual}'
    print('SERVICES VERIFIED',binary,base,flush=True)


def ready(binary):
    for _ in range(100):
        result = subprocess.run([binary,'--maintenance','jobs'],capture_output=True)
        if result.returncode == 0:
            return
        time.sleep(.2)
    raise AssertionError(result.stderr)


def verify_idle_backend(binary, *, hold=True, pin=4):
    for _ in range(100):
        result = subprocess.run([binary,'--settings','read'],capture_output=True)
        if result.returncode == 0:
            view = json.loads(result.stdout)
            if view['role'] == 'pi' and view['editing'] != 'starting':
                break
        time.sleep(.2)
    else:
        raise AssertionError(result.stderr)
    db = next(STATE.glob('generation-*/state.sqlite3'))
    with sqlite3.connect(f'file:{db}?mode=ro',uri=True) as conn:
        settings = json.loads(conn.execute("select payload from records where kind='managed-settings'").fetchone()[0])
        assert settings['configuration']['Operation']['Transmit'] is False
        assert int(settings['configuration']['GPIO']['Transmit Pin']) == pin
    pid = output('systemctl','show',apt.UNITS[1],'-p','MainPID','--value')
    env = Path('/proc',pid,'environ').read_bytes().split(b'\0')
    if hold:
        assert b'WSPRRYPI_RP1_REBOOT_IDLE=1' in env


def startup():
    # Only device-facing readiness is simulated. The real systemd service
    # consumes the production reconciler's startup decision.
    if provider.recovery.takeover_phase() is not None:
        station = provider.Station()
        provider.recovery.prepare(station)
        provider.recovery.Linux().environment(station.env)


def stage_station():
    assert apt.file_digest(Path('/input/rc')) == '599851291ef24fa94b30fe6484a69c7229a8259e3cd53118afcd0888b22535c2'
    copy_exe.install_file(Path('/input/rc'),OLD)
    ini = Path('/src/config/wsprrypi.ini').read_text().replace('Call Sign = NXXX','Call Sign = AA0NT').replace('Grid Square = ZZ99','Grid Square = EM18').replace('Start Minute = 0','Start Minute = 17')
    put(INI,ini.encode(),0o600)
    run(OLD,'--migrate-state','--state-directory',STATE,'--ini-source',INI)
    # Bootstrap the reviewed hold-capable application in the installer layout.
    copy_exe.install_file(Path('/input/station'),OLD)
    for unit in apt.UNITS:
        put(apt.OLD_UNITS/unit,rendered(unit,OLD))
    runtime = Path('/usr/local/lib/wsprrypi')
    shutil.copytree('/src/src/application_recovery',runtime/'recovery',dirs_exist_ok=True)
    put(runtime/'recovery-age',Path('/input/age').read_bytes(),0o755)
    put(apt.OLD_UNITS/'wsprrypi.service.d/92-rp1-qualification.conf',
        f'[Service]\nRuntimeDirectory=wsprrypi-rp1\nEnvironmentFile=-/run/wsprrypi-rp1/startup.env\nExecStartPre=/usr/bin/python3 -B {TEST} startup\n'.encode())
    run('systemctl','daemon-reload')
    run('systemctl','enable','--now',*apt.UNITS[:2])
    ready(OLD)
    verify_services(OLD,apt.OLD_UNITS)


def history_state():
    with sqlite3.connect(f'file:{HISTORY}?mode=ro',uri=True) as conn:
        assert conn.execute('pragma integrity_check').fetchone() == ('ok',)
        assert conn.execute('pragma foreign_key_check').fetchall() == []
        return {table:conn.execute(f'select * from {table} order by 1,2').fetchall()
                for table in ('meta','authority','publication','native_record','timeline')}


def snapshot():
    paths = (INI.with_name(INI.name+'.sqlite-migrated'), Path('/usr/local/etc/wsprrypi.ini.devices.json'), STATE/'authority.json')
    files = {str(p):[p.stat().st_ino,p.stat().st_mode,apt.file_digest(p)] for p in paths}
    return dict(files=files, application=db_state(), history_inode=HISTORY.stat().st_ino,
                history={k:hashlib.sha256(repr(v).encode()).hexdigest() for k,v in history_state().items()})


def retained():
    baseline = json.loads((ROOT/'baseline.json').read_text())
    current = snapshot()
    assert baseline == current, {k:(baseline[k],current[k]) for k in current if baseline[k] != current[k]}


def populate(*, pin=4):
    assert Path('/proc/1/comm').read_text().strip() == 'systemd'
    stage_station()
    verify_idle_backend(OLD,hold=False,pin=pin)
    # Finish the application's first-run schedule adoption before measuring
    # a populated, already running station. This precedes package admission.
    run('systemctl','restart',apt.UNITS[1])
    verify_idle_backend(OLD,hold=False,pin=pin)
    assert db_state()
    HISTORY.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    run('/input/history-owner','trial',HISTORY.parent,'2',cwd='/src/src',stdout=subprocess.DEVNULL)
    history = sqlite3.connect(HISTORY)
    assert history.execute('pragma journal_mode').fetchone() == ('wal',)
    history.execute('begin')
    history.execute('select * from meta').fetchall()
    interrupted = subprocess.run(['/input/history-owner','cut-publication-after',HISTORY.parent,'3'],cwd='/src/src')
    assert interrupted.returncode == 73 and Path(str(HISTORY)+'-wal').stat().st_size > 0
    receipts = history_state()
    assert len(receipts['publication']) == 5 and len(receipts['native_record']) == 1 and len(receipts['authority']) == 3
    credential = Path('/usr/local/etc/wsprrypi.ini.devices.json')
    put(credential,b'{"fixture":"retained credential"}\n',0o600)
    put(ROOT/'baseline.json',apt.json_bytes(snapshot()),0o600)
    return history


def test():
    history = populate()
    class RunningStation(provider.Station):
        def quiesce_for_takeover(self):
            run('systemctl','restart','wsprrypi.service')
            verify_idle_backend(OLD)
            super().quiesce_for_takeover()
    provider.exercise(RunningStation())
    retained()
    assert provider.recovery.takeover_phase() == 'selection'
    Path('/etc/apt/apt.conf.d/99fixture').unlink()
    manifest = json.loads((ROOT/'reviewed.json').read_text())
    with guest_board():
        apt.enrollment(REPO.as_uri(),ROOT/'key',(ROOT/'fingerprint').read_text(),web='disabled',predecessor=manifest)
    args = ['apt-get','-y','-o','Dir::Etc::sourcelist='+str(apt.SOURCE),'-o','Dir::Etc::sourceparts=-']
    run(*args,'update')
    # An installer can atomically replace a running image with identical
    # bytes. A matching file digest and ExecStart then identify the wrong inode.
    staged = OLD.with_name('reviewed-candidate')
    original_image = OLD.with_name('running-candidate')
    os.link(OLD,original_image)
    shutil.copy2(OLD,staged)
    os.replace(staged,OLD)
    refused = subprocess.run([*args,'install','wsprrypi'],capture_output=True,text=True)
    assert refused.returncode and 'running service image differs' in refused.stderr, refused
    assert not apt.PENDING.exists() and not (ROOT/'retry').exists()
    os.replace(original_image,OLD)
    legacy_web = apt.OLD_UNITS/apt.UNITS[2]
    reviewed = legacy_web.read_bytes()
    legacy_web.write_bytes(reviewed + b'\n# local change\n')
    assert subprocess.run([*args,'install','wsprrypi']).returncode
    assert not apt.PENDING.exists() and not (ROOT/'retry').exists()
    verify_services(OLD,apt.OLD_UNITS)
    legacy_web.write_bytes(reviewed)
    device = provider.Station()
    assert device.active is None
    device.observe_route('exact_ready','gpio4')
    refused = subprocess.run([*args,'install','wsprrypi'],capture_output=True,text=True)
    assert refused.returncode and 'verified neutral RP1 provider' in refused.stderr, refused
    assert not apt.PENDING.exists() and not (ROOT/'retry').exists()
    verify_services(OLD,apt.OLD_UNITS)
    device.observe_route('neutral_ready',None)
    assert subprocess.run([*args,'install','wsprrypi']).returncode
    assert apt.PENDING.is_file() and (ROOT/'retry').is_file()
    assert output('dpkg-query','-W','-f=${db:Status-Status}','wsprrypi') == 'half-configured'
    for unit in apt.UNITS[:2]:
        run('systemctl','start',unit)
        assert output('systemctl','show',unit,'-p','ActiveState','--value') == 'inactive'
    retained()
    assert not provider.recovery.package_switch_available()
    history.close()
    put(ROOT/'reboot-id',Path('/proc/sys/kernel/random/boot_id').read_bytes(),0o600)
    print('INTERRUPTED_STATION_READY_TO_REBOOT',flush=True)


def resume():
    if (ROOT/'reboot-next').exists():
        import schedule_guest
        schedule_guest.retry_boot()
        return
    assert (ROOT/'reboot-id').read_bytes() != Path('/proc/sys/kernel/random/boot_id').read_bytes()
    assert apt.PENDING.is_file() and provider.recovery.takeover_phase() == 'selection'
    for unit in apt.UNITS:
        run('systemctl','start',unit)
        assert output('systemctl','show',unit,'-p','ActiveState','--value') == 'inactive'
    retained()
    args = ['apt-get','-y','-o','Dir::Etc::sourcelist='+str(apt.SOURCE),'-o','Dir::Etc::sourceparts=-']
    manifest = json.loads((ROOT/'reviewed.json').read_text())
    unit_file = apt.VENDOR/apt.UNITS[1]
    original = unit_file.read_bytes()
    unit_file.write_bytes(original + b'\n[Service]\nExecStartPre=/usr/bin/true\n')
    refused = subprocess.run(['dpkg','--configure','-a'],capture_output=True,text=True)
    assert refused.returncode and 'installed file differs from its package' in refused.stderr, refused
    assert apt.PENDING.is_file() and not apt.RESUME.exists()
    for unit in apt.UNITS:
        assert output('systemctl','show',unit,'-p','ActiveState','--value') == 'inactive'
    unit_file.write_bytes(original)
    device = provider.Station()
    device.observe_route('exact_ready','gpio4')
    refused = subprocess.run(['dpkg','--configure','-a'],capture_output=True,text=True)
    assert refused.returncode and 'verified neutral RP1 provider' in refused.stderr, refused
    assert apt.PENDING.is_file() and not apt.RESUME.exists()
    device.observe_route('neutral_ready',None)
    run('dpkg','--configure','-a')
    assert not apt.PENDING.exists() and not apt.RESUME.exists()
    verify_services(NEW,apt.VENDOR)
    ready(NEW)
    verify_idle_backend(NEW)
    run('systemctl','restart',apt.UNITS[1])
    verify_idle_backend(NEW)
    retained()
    assert not os.path.lexists(OLD)
    station = provider.Station()
    assert station.state == 'neutral_ready' and station.active is None
    provider.recovery.prepare(station)
    provider.recovery.reconcile(station)
    provider.recovery.restore_installation(station)
    assert station.active is None and not station.configuration()['transmit']
    assert all(op != 'route-ensure' for op,_ in station.calls)
    original_call = station.call
    def select(op, args=()):
        if op == 'route-ensure':
            assert args == ['--route','gpio4','--plan-sha256','c'*64]
            station.observe_route('exact_ready','gpio4')
            station.config['route'] = 'gpio4'
            provider.facts.write_text(json.dumps(station.config))
            return {'operation':op,'planSha256':'c'*64,'response':{'status':'restored'}}
        return original_call(op,args)
    with patch.object(station,'call',side_effect=select):
        provider.recovery.operator_switch(station,'gpio4','c'*64,'a'*64,True)
    assert station.active == 'gpio4' and not station.configuration()['transmit']
    assert provider.recovery.takeover_phase() == 'complete'
    assert apt.takeover_complete(manifest)
    run('/usr/bin/python3','-B','-c', "import sys;sys.path.insert(0,'/src/scripts');import route_application as route;assert route.BINARY == route.PACKAGE_BINARY;route.trusted(route.BINARY)")
    candidate = Path('/input/schedule-station')
    if candidate.exists():
        tree = ROOT/'package'
        put(tree/'usr/bin/wsprrypi', candidate.read_bytes(), 0o755)
        package_checksums(tree)
        run('dpkg-deb', '-Zgzip', '-z1', '--build', tree, REPO/'pool/station.deb')
        sign_repository()
        run(*args, 'update')
    unchanged = None
    if not candidate.exists():
        unchanged = {unit: int(output('systemctl','show',unit,'-p','MainPID','--value'))
                     for unit in apt.UNITS[:2]}
    run(*args,'--reinstall','install','wsprrypi')
    if candidate.exists():
        assert apt.file_digest(NEW) == apt.file_digest(candidate)
    verify_services(NEW,apt.VENDOR,unchanged=unchanged)
    assert provider.recovery.takeover_phase() == 'complete'
    persisted = provider.Station()
    assert persisted.active == 'gpio4' and persisted.configuration() == {'backend':'rp1-gpclk','route':'gpio4','transmit':False}
    retained()
    if Path('/fixture/ordinary').exists():
        ordinary_upgrade(Path('/fixture/ordinary').read_text().strip())
    print('POPULATED_TAKEOVER_VERIFIED',flush=True)


def ordinary_upgrade(mode):
    '''Isolated snapshot after a verified, completed application takeover.'''
    import reconciliation_trace as trace
    trace.guard()
    scenario = mode
    import schedule_guest as schedule
    scheduled = schedule.matches(mode)
    if scheduled:
        mode = scenario.split('-')[0]
        if '-busy-' in scenario:
            mode += '-busy'
        elif '-boot' in scenario or scenario.endswith(('-dpkg', '-retry-edit', '-retry-stop')):
            mode += '-retry'
        elif scenario.endswith(('-busy', '-retry')):
            mode += '-' + scenario.split('-')[-1]
    busy = mode == 'provider-busy'
    split = mode in ('provider-retry', 'combined-retry')
    if busy or mode in ('provider-retry', 'provider-terminal'):
        mode = 'provider'
    if mode in ('combined-retry', 'combined-ack'):
        mode = 'combined'
    assert mode in ('provider', 'combined', 'app')
    pool = REPO/'pool'
    if mode != 'app':
        import direct_driver as driver
        driver.board()
        driver.test_adapters()
        shutil.copyfile(Path('/input')/driver.owner.MANIFEST_NAME, Path('/previous')/driver.owner.MANIFEST_NAME)
        shutil.copyfile(Path('/fixture/mirror')/driver.owner.MANIFEST_NAME, Path('/input')/driver.owner.MANIFEST_NAME)
        units = apt.OLD_UNITS
        (units/'wsprrypi.service.d/92-rp1-qualification.conf').unlink()
        for name in (trace.UNIT, '92-rp1-reconcile.conf'):
            target = units/name if name == trace.UNIT else units/'wsprrypi.service.d'/name
            put(target, (Path('/src/systemd')/name).read_bytes())
        run('systemctl','daemon-reload')
        assert driver.owner.apt_ticket()['phase'] == 'complete'
        shutil.copyfile('/input/current.deb', pool/'driver.deb')
    if mode != 'provider':
        tree = ROOT/'package'
        if scenario == 'combined-ack':
            put(tree/'usr/bin/wsprrypi', Path('/input/ack-station').read_bytes(), 0o755)
            maintenance = tree/'usr/lib/systemd/system'/apt.UNITS[0]
            put(maintenance, maintenance.read_bytes()+b'\n[Service]\nEnvironment=WSPRRYPI_DISABLE_HARDWARE_ACCESS=1\n')
        control = tree/'DEBIAN/control'
        control.write_text(control.read_text().replace('4.0~phase1', '4.0~phase2'))
        if scenario.endswith('-unpack-fail'):
            assert mode == 'combined'
            put(tree/'DEBIAN/preinst', f'''#!/bin/sh
set -eu
if test ! -f {ROOT}/unpack-retry; then touch {ROOT}/unpack-retry; exit 75; fi
'''.encode(), 0o755)
        if scenario.endswith('-config-fail'):
            post = tree/'DEBIAN/postinst'
            post.write_text(post.read_text() + f'if test ! -f {ROOT}/configured-retry; then touch {ROOT}/configured-retry; exit 74; fi\n')
        package_checksums(tree)
        run('dpkg-deb', '-Zgzip', '-z1', '--build', tree, pool/'successor.deb')
    sign_repository()
    args = ['apt-get' if busy else 'apt', '-y', '-o', 'Dir::Etc::sourcelist='+str(apt.SOURCE), '-o', 'Dir::Etc::sourceparts=-']
    run(*args, 'update')
    action = ['upgrade'] if mode == 'combined' else ['install', apt.DRIVER if mode == 'provider' else 'wsprrypi']
    plan = output(*args, '-s', *action)
    print(plan, flush=True)
    chosen = {line.split()[1] for line in plan.splitlines() if line.startswith('Inst ')}
    assert chosen == {'provider': {apt.DRIVER}, 'combined': {apt.DRIVER, 'wsprrypi'}, 'app': {'wsprrypi'}}[mode]
    receipt = provider.owner.DEFAULT_RECORD
    record = json.loads(receipt.read_bytes())
    assert record['manifest']['debianVersion'] == '2.0.0-1'
    put(trace.BINDING, json.dumps(provider.modeled_binding(record['runtime'])).encode(), 0o600)
    protected = [receipt, trace.BINDING, provider.facts, provider.Station.device]
    assert provider.Station().active == 'gpio4'
    assert provider.recovery.takeover_phase() == 'complete'
    verify_idle_backend(NEW, hold=False)
    if scheduled:
        baseline = schedule.seed(scenario)
    trace.begin()
    before = [p.read_bytes() for p in protected]
    pids = [trace.property_of(u, 'MainPID') for u in apt.UNITS]
    if scenario.endswith(('-release-cuts', '-gap-reboot')):
        reboot = scenario.endswith('-gap-reboot')
        schedule.release_cuts([*args, *action], reboot)
        if reboot:
            put(ROOT/'reboot-next', apt.json_bytes(dict(boot=trace.BOOT.read_text(), baseline=baseline,
                previous=apt.file_digest(provider.owner.DEFAULT_RECORD), custody=apt.file_digest(apt.RESUME_RECORD))), 0o600)
            return
    if scenario.endswith('-accept-cut'):
        (ROOT/'interrupt-accept').touch(exist_ok=False)
    if split:
        # Keep the original APT invocation and dpkg status logger, but
        # interrupt after the first archive of a multi-package unpack.
        wrapper = Path('/fixture/split-dpkg')
        put(wrapper, b"""#!/bin/bash
set -eu
if [[ " $* " == *" --unpack "* ]]; then
    args=()
    for arg do
        args+=("$arg")
        if [[ $arg == *.deb ]]; then
            /usr/bin/dpkg "${args[@]}"
            exit 73
        fi
    done
fi
exec /usr/bin/dpkg "$@"
""", 0o755)
        interrupted = subprocess.run([*args,'-o','Dir::Bin::dpkg='+str(wrapper),*action],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(interrupted.stdout,flush=True)
        assert interrupted.returncode and 'error code (73)' in interrupted.stdout
        pending = apt.driver_record()
        assert set(pending['targets']) == chosen and len(pending['unpacked']) == 1 and not pending['configured']
        assert provider.recovery.takeover_phase() == 'package'
        if mode == 'combined':
            apt.joint_fence(pending)
        else:
            assert not apt.PENDING.exists()
            assert output('dpkg-query','-W','-f=${db:Status-Status}',apt.DRIVER) == 'unpacked'
            current = [trace.property_of(u, 'MainPID') for u in apt.UNITS]
            if scheduled and baseline['effective']:
                assert current[1] != pids[1] and current[::2] == pids[::2]
            else:
                assert current == pids
        assert not trace.BINDING.exists() and provider.Station().active is None
        print('SPLIT CUSTODY VERIFIED', pending['unpacked'], flush=True)
        if '-boot' in scenario:
            trace.audit()
            put(ROOT/'reboot-next', apt.json_bytes(dict(boot=trace.BOOT.read_text(), baseline=baseline,
                                                        custody=apt.file_digest(apt.RESUME_RECORD))), 0o600)
            return
        if scenario.endswith(('-retry-stop', '-retry-edit')):
            assert mode == 'provider'
            schedule.intervene(scenario)
            assert not schedule.intent()['effective']
    if scenario.endswith('-dpkg'):
        assert mode == 'provider' and split
        result = subprocess.run(['dpkg', '--configure', '-a'], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        print(result.stdout, flush=True)
    elif scenario == 'provider-terminal':
        # Check both terminal descriptors. A single named upgrade may omit the prompt.
        install = "test -t 0 && test -t 1 && exec " + shlex.join([args[0], *args[2:], *action])
        result = subprocess.run(['script', '-qec', install, '/dev/null'], input='y\n',
                                env=dict(os.environ, LC_ALL='C', DEBIAN_FRONTEND='readline'),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600)
        print(result.stdout, flush=True)
        assert 'Route restored. Transmission is disabled.' in result.stdout
    else:
        result = subprocess.run([*args, *action], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(result.stdout, flush=True)
    if scenario.endswith(('-accept-cut','-ready-cut','-grant-cut')):
        result = schedule.retry_cut(scenario, result)
    if scenario.endswith('-unpack-fail'):
        assert result.returncode and (ROOT/'unpack-retry').exists() and 'exit status 75' in result.stdout
        assert output('dpkg-query','-W','-f=${Version}','wsprrypi') == '4.0~phase1'
        pending = apt.driver_record()
        assert 'wsprrypi' not in pending['unpacked'] and 'wsprrypi' not in pending['configured']
        assert provider.recovery.takeover_phase() == 'package' and not schedule.GRANT.exists()
        apt.joint_fence(pending)
        print('UNPACK REFUSED WITH CUSTODY', flush=True)
        result = subprocess.run([*args, *action], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(result.stdout, flush=True)
    if scenario.endswith('-config-fail'):
        assert mode == 'combined' and result.returncode and (ROOT/'configured-retry').exists()
        assert output('dpkg-query','-W','-f=${db:Status-Status}','wsprrypi') == 'half-configured'
        assert provider.recovery.takeover_phase() == 'package'
        apt.joint_fence(apt.driver_record())
        print('CONFIGURATION REFUSED WITH CUSTODY', flush=True)
        result = subprocess.run(['dpkg','--configure','-a'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        print(result.stdout,flush=True)
    result.check_returncode()
    version = '2.0.0-1' if mode == 'app' else '2.0.1-1'
    assert output('dpkg-query','-W','-f=${Version}',apt.DRIVER) == version
    assert output('dpkg-query','-W','-f=${Version}','wsprrypi') == ('4.0~phase1' if mode == 'provider' else '4.0~phase2')
    assert not apt.PENDING.exists() and not apt.RESUME.exists()
    assert not output('dpkg','--audit')
    if scheduled:
        schedule.finish(scenario, baseline, result.stdout)
        if '-busy-' in scenario:
            schedule.correct(scenario)
            return
        print('ORDINARY_VERIFIED', scenario, 'updated', flush=True)
        return
    if mode == 'app':
        assert before == [p.read_bytes() for p in protected]
    else:
        assert (ROOT/'retired-once').read_text() == '2.0.0-1'
        if scenario == 'combined-ack':
            assert apt.file_digest(NEW) == apt.file_digest(Path('/input/ack-station'))
            assert (ROOT/'socket-ack').read_text() == trace.property_of(trace.DAEMON, 'MainPID')
        if busy:
            coordinator = provider.recovery
            assert 'Automatic route restoration could not be verified' in result.stdout
            assert coordinator.takeover_phase() == 'selection' and coordinator.package_switch_available()
            assert coordinator.ROUTE_NOTICE.read_bytes() == b'route-review\n'
            verify_idle_backend(NEW, hold=False)
            assert provider.Station().active is None
            driver.ordinary_package(2)
            assert not output('dpkg','--audit')
            assert coordinator.takeover_phase() == 'selection' and provider.Station().active is None
            station = driver.RunningStation()
            assert station.installation_editing_state() == 'ready'
            original = station.call
            def corrected(op, args=()):
                if op == 'route-ensure':
                    assert args == ['--route','gpio4','--plan-sha256','c'*64]
                    station.observe_route('exact_ready','gpio4')
                    # Model acknowledgement here. Managed cases use the daemon socket.
                    (ROOT/'ack-pid').write_text(str(station.service_pid()))
                    return {'operation':op,'planSha256':'c'*64,'response':{'status':'restored'}}
                return original(op,args)
            with patch.object(station,'call',side_effect=corrected):
                coordinator.operator_switch(station,'gpio4','c'*64,'a'*64,True)
            assert not coordinator.ROUTE_NOTICE.exists()
            print('BUSY CORRECTION VERIFIED',flush=True)
        apt.rp1_selection(completed=True)
        assert json.loads(receipt.read_bytes())['manifest']['debianVersion'] == version
        actual = json.loads(output(NEW, '--route-observation'))
        assert actual['route'] == provider.Station().active == 'gpio4' and actual['transmit'] is False
        if mode == 'provider':
            assert [trace.property_of(u, 'MainPID') for u in apt.UNITS] == pids
    verify_services(NEW, apt.VENDOR)
    verify_idle_backend(NEW, hold=False)
    retained()
    trace.audit(quiet=mode == 'provider')
    if mode != 'app':
        driver.ordinary_package(3)
        assert not output('dpkg','--audit')
        apt.rp1_selection(completed=True)
        retained()
    print('ORDINARY_VERIFIED', scenario, 'updated', flush=True)


if __name__ == '__main__':
    assert Path('/fixture/populated-test-only').is_file()
    if sys.argv[1:] == ['prepare']:
        prepare()
    elif sys.argv[1:] == ['startup']:
        startup()
    elif sys.argv[1:] == ['resume']:
        resume()
    elif sys.argv[1:] == ['test']:
        test()
    else:
        raise ValueError(sys.argv)
