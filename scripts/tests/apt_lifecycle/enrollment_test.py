#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Run inside a disposable, network-isolated Trixie handoff image with gnupg and apt-utils."""
import json
import os
import socket
import struct
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch
from uuid import uuid4

sys.path[:0] = ['/src/src', '/src/scripts']
import apt_enrollment as enrollment
from application_recovery.jobs import RecoveryBusy, RecoveryJobs

ROOT = Path('/fixture/enrollment')
SOCKET = str(ROOT/'control/recovery.sock')
BINARY = Path('/qual/src/build/bin/recovery_maintenance_fixture')
PREFIX = [str(BINARY), str(ROOT/'private/identity'), '/bin/false', str(ROOT/'application'),
          str(ROOT/'runtime'), str(ROOT/'control')]
SCRIPT = Path(__file__).resolve()
CONFIG = dict(root=str(enrollment.MAINT), application_root=str(ROOT/'application'),
              backend_command=['/bin/false'], backend_runtime=str(ROOT/'runtime'),
              age='/bin/false', identity='a'*32, role='pi', lifecycle={'kind':'systemd'}, backend_owner=None)


def rpc(action, **values):
    def read(stream):
        length, = struct.unpack('!I', stream.read(4))
        assert 0 < length <= 144 * 1024
        return json.loads(stream.read(length))
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(5)
        client.connect(SOCKET)
        with client.makefile('rwb') as stream:
            hello = read(stream)
            assert hello['protocol'] == 'wsprrypi-local/1'
            message = dict(hello, sequence='1', operation='recovery.command',
                           arguments=dict(action=action, **values))
            data = json.dumps(message).encode()
            stream.write(struct.pack('!I',len(data))+data)
            stream.flush()
            result = read(stream)['result']
            return result['value'] if result['ok'] else result['error']


def upload():
    return rpc('restore.upload.start', request_id=uuid4().hex, size='1')


def blocked():
    assert enrollment.PENDING.is_file()
    assert upload() == 'busy'
    assert rpc('backup.create', request_id=uuid4().hex, passphrase='x', confirmation='x') == 'busy'
    try:
        RecoveryJobs(CONFIG)
    except RecoveryBusy:
        return
    raise AssertionError('a second maintenance owner entered startup recovery')


def execute(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def executable(path, body):
    path.write_text('#!/bin/sh\nset -eu\n'+body)
    path.chmod(0o755)


def package(version, output):
    tree = ROOT / ('v'+version)
    (tree/'DEBIAN').mkdir(parents=True)
    (tree/'DEBIAN/control').write_text(f'Package: wsprrypi\nVersion: {version}\nArchitecture: all\nMaintainer: Fixture <fixture@example.invalid>\nDescription: Enrollment fixture\n')
    binary = tree/'usr/bin/wsprrypi'
    binary.parent.mkdir(parents=True)
    # The handback check compares /proc/PID/exe to the installed inode.
    # Use a native stand-in for the modeled units, and forward maintenance
    # requests to the same linked worker as the independent socket client.
    launcher = r"""
#include <string.h>
#include <unistd.h>
int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--fixture-unit")) {
        sleep(300);
        return 0;
    }
    if (argc != 3 || strcmp(argv[1], "--maintenance") || strcmp(argv[2], "package-idle"))
        return 64;
    execl(WORKER, PREFIX_ARGS, argv[1], argv[2], (char *)0);
    return 127;
}
"""
    subprocess.run(['cc', '-Wall', '-Werror', '-x', 'c', '-', '-o', str(binary),
                    '-DWORKER='+json.dumps(PREFIX[0]),
                    '-DPREFIX_ARGS='+','.join(map(json.dumps, PREFIX))],
                   input=launcher, text=True, check=True)
    if version == '2':
        executable(tree/'DEBIAN/postinst', f'''test -f {enrollment.PENDING}
if test -S {SOCKET}; then
    /usr/bin/python3 -B {SCRIPT} blocked
    if test ! -f {ROOT}/configure-interrupted; then
        touch {ROOT}/configure-interrupted
        exit 74
    fi
fi
''')
    execute('dpkg-deb','--build',tree,output)


def guest_board(model=b'Raspberry Pi 5 Model B'):
    read_bytes = Path.read_bytes
    return patch.object(Path,'read_bytes',lambda path: model if str(path)=='/proc/device-tree/model' else read_bytes(path))


def image_startup_regression():
    with (patch.object(enrollment,'run',return_value='45'),
          patch.object(os.path,'samefile',side_effect=[False,FileNotFoundError(),True]),
          patch.object(time,'sleep') as pause):
        enrollment.verify_running_image('fixture.service',BINARY,starting=True)
        assert pause.call_count == 2
    for starting in (False,True):
        with (patch.object(enrollment,'run',return_value='45'),
              patch.object(os.path,'samefile',return_value=False),
              patch.object(time,'monotonic',side_effect=[0,11])):
            try:
                enrollment.verify_running_image('fixture.service',BINARY,starting=starting)
            except ValueError as error:
                assert 'running service image differs' in str(error)
            else:
                raise AssertionError('unreviewed service image admitted')


def test(scenario):
    if not (Path('/.dockerenv').is_file() and Path('/fixture/released.deb').is_file()
            and os.environ.get('WSPRRYPI_DISPOSABLE_APT_FIXTURE') == '1'):
        raise RuntimeError('requires the explicitly selected disposable provider fixture container')
    if not __debug__:
        raise RuntimeError('the enrollment fixture requires assertions')
    if scenario == "app":
        image_startup_regression()
    combined = scenario == "combined"
    fresh = scenario == "fresh"
    os.umask(0o022)
    ROOT.mkdir()
    (ROOT/'private').mkdir(mode=0o700)
    if not fresh:
        BINARY.parent.mkdir(parents=True)
        shutil.copy('/input/maintenance-fixture', BINARY)
        shutil.copytree('/src/src/application_recovery', '/qual/src/application_recovery')
    Path('/etc/rpi-issue').touch()
    controller = Path('/var/lib/wsprrypi-controller-install')
    controller.mkdir()
    try:
        with guest_board():
            enrollment.platform()
    except ValueError:
        pass
    else:
        raise AssertionError('controller accepted')
    controller.rmdir()
    try:
        with guest_board(b'non-Pi computer'):
            enrollment.platform()
    except ValueError:
        pass
    else:
        raise AssertionError('non-Pi accepted')
    Path('/etc/machine-id').write_text('1'*32+'\n')
    for directory in (enrollment.MAINT, ROOT/'application'):
        directory.mkdir(mode=0o700, exist_ok=True)
    executable(Path('/usr/bin/systemctl'), f"""case "$1" in
daemon-reload) ;;
show) if test "$2" = wsprrypi-web.service || test -f {ROOT}/fresh; then echo LoadState=not-found; echo ActiveState=inactive; exit 4; fi
if test "$3" = --property=MainPID; then
    cat {ROOT}/pid-"$2"
    exit 0
fi
echo LoadState=loaded
exe=/usr/bin/wsprrypi
if test -f {ROOT}/foreign-command; then exe=/usr/bin/false; fi
args="$exe"
if test "$2" = wsprrypi-maintenance.service; then args="$exe --maintenance-worker --role pi"; fi
echo "ExecStart={{ path=$exe ; argv[]=$args ; }}"
if test -f {ROOT}/stopped-"$2"; then echo ActiveState=inactive; else echo ActiveState=active; fi ;;
stop) touch {ROOT}/stopped-"$2"
 if test -f {ROOT}/pid-"$2"; then
     kill "$(cat {ROOT}/pid-"$2")"
     rm {ROOT}/pid-"$2"
 fi ;;
start) test ! -e {enrollment.PENDING}
if test "$2" = wsprrypi.service; then grep -qx WSPRRYPI_UPGRADE_IDLE=1 {enrollment.IDLE_ENV}; fi
 if test -f {ROOT}/interrupt-handback && test "$2" = wsprrypi.service; then exit 75; fi
 if test -f {ROOT}/skip-start && test "$2" = wsprrypi.service; then exit 0; fi
 if test "$2" = wsprrypi.service && test ! -e {enrollment.SKIP_MAINTENANCE}; then rm -f {ROOT}/stopped-wsprrypi-maintenance.service; fi
 /usr/bin/wsprrypi --fixture-unit </dev/null >/dev/null 2>&1 &
 echo $! >{ROOT}/pid-"$2"
 rm -f {ROOT}/stopped-"$2" ;;
*) exit 88 ;;
esac
""")
    repo = ROOT/'repo'
    pool = repo/'pool'
    pool.mkdir(parents=True)
    package('1', ROOT/'prior.deb')
    if not fresh:
        execute('dpkg','-i',ROOT/'prior.deb')
        binary = Path('/usr/bin/wsprrypi')
        binary.chmod(0o644)
        try:
            enrollment.application_ownership()
        except ValueError:
            pass
        else:
            raise AssertionError('non-executable package binary accepted')
        binary.chmod(0o755)
    package('2',pool/'wsprrypi.deb')
    names = ['wsprrypi']
    if combined:
        shutil.copyfile('/fixture/released.deb', pool/'provider.deb')
        names.append('rp1-gpclk-dkms')
    for archive in sorted(pool.glob('*.deb')):
        print('ARCHIVE',archive.name,enrollment.file_digest(archive),flush=True)
    dist = repo/'dists/trixie'
    index = dist/'main/binary-arm64/Packages'
    index.parent.mkdir(parents=True)
    index.write_bytes(subprocess.check_output(['dpkg-scanpackages','pool','/dev/null'],cwd=repo))
    release = subprocess.check_output(['apt-ftparchive','-o','APT::FTPArchive::Release::Codename=trixie','release',dist])
    home = ROOT/'gpg'
    home.mkdir(mode=0o700)
    gpg = ['gpg','--homedir',home,'--batch','--passphrase','']
    execute(*gpg,'--quick-generate-key','Fixture <fixture@example.invalid>','ed25519','sign','0')
    key = ROOT/'key'
    key.write_bytes(subprocess.check_output([*gpg,'--export']))
    fp = next(line.split(':')[9] for line in subprocess.check_output([*gpg,'--with-colons','--list-keys'],text=True).splitlines() if line.startswith('fpr:'))
    execute(*gpg,'--output',dist/'InRelease','--clearsign',input=release)
    with guest_board():
        try:
            enrollment.enrollment(repo.as_uri(),key,'0'*40)
        except ValueError:
            assert not enrollment.SOURCE.exists()
        else:
            raise AssertionError('wrong key accepted')
        write = enrollment.write
        def interrupt(path, *args):
            if path == enrollment.SOURCE:
                raise InterruptedError()
            write(path,*args)
        try:
            with patch.object(enrollment,'write',side_effect=interrupt):
                enrollment.enrollment(repo.as_uri(),key,fp,web='disabled',rp1='disabled')
        except InterruptedError:
            assert enrollment.APT.exists() and enrollment.DPKG.exists() and not enrollment.SOURCE.exists()
        enrollment.enrollment(repo.as_uri(),key,fp,web='disabled',rp1='disabled')
        enrollment.enrollment(repo.as_uri(),key,fp)
        policy = json.loads(enrollment.CONFIG.read_bytes())
        assert (policy['web'],policy['rp1']) == ('disabled','disabled')
    if fresh:
        (ROOT/'fresh').touch()
    foreign = Path('/usr/local/bin/wsprrypi_debug')
    foreign.write_text('unattributed')
    try:
        with guest_board():
            enrollment.enrollment(repo.as_uri(),key,fp)
    except subprocess.CalledProcessError:
        assert foreign.read_text() == 'unattributed'
    else:
        raise AssertionError('unattributed installation accepted')
    foreign.unlink()
    apt = ['apt-get','-o','Dir::Etc::sourcelist='+str(enrollment.SOURCE),'-o','Dir::Etc::sourceparts=-','-y']
    execute(*apt,'update')
    wrapper = ROOT/'dpkg'
    executable(wrapper, f"""for arg do
case "$arg" in --unpack)
  /usr/bin/python3 -B {SCRIPT} blocked
  /usr/bin/dpkg "$@"
  /usr/bin/python3 -B {SCRIPT} blocked
  exit 73 ;;
esac
done
exec /usr/bin/dpkg "$@"
""")
    if combined:
        receipt = Path('/var/lib/rp1-gpclk-dkms/provider-installation.json')
        receipt.parent.mkdir(parents=True,exist_ok=True)
        with receipt.open('x') as stream:
            stream.write('managed predecessor')
        refused = subprocess.run([*apt,'upgrade'],capture_output=True)
        assert refused.returncode and b'managed RP1 provider' in refused.stderr
        assert receipt.read_text() == 'managed predecessor' and not enrollment.PENDING.exists()
        receipt.unlink()
    args = [*apt,'-o','Dir::Bin::dpkg='+str(wrapper),'upgrade']
    # A local package outside the signed index must be refused before unpack.
    assert subprocess.run([*apt,'install',str(ROOT/'prior.deb'),'--reinstall']).returncode
    assert not enrollment.PENDING.exists()
    original = enrollment.DPKG.read_bytes()
    enrollment.DPKG.write_bytes(original+b'# altered guard\n')
    refused = subprocess.run([*apt,'install',*names],capture_output=True)
    assert refused.returncode and b'enrollment file changed' in refused.stderr and not enrollment.PENDING.exists()
    enrollment.DPKG.write_bytes(original)
    if fresh:
        execute(*apt,'install',*names)
        assert not enrollment.PENDING.exists()
        assert subprocess.check_output(['dpkg-query','-W','-f=${Version}','wsprrypi'],text=True)=='2'
        print('PASS fresh enrollment and native installation',flush=True)
        return
    foreign_command = ROOT/'foreign-command'
    foreign_command.touch()
    refused = subprocess.run([*apt,'upgrade'],capture_output=True)
    assert refused.returncode and b'unowned service command' in refused.stderr and not enrollment.PENDING.exists()
    foreign_command.unlink()
    process = subprocess.Popen([*PREFIX,'--maintenance-worker','--role','pi'])
    try:
        for _ in range(100):
            if Path(SOCKET).exists() or process.poll() is not None:
                break
            time.sleep(0.05)
        live = upload()
        assert live['state']=='uploading'
        assert subprocess.run(args).returncode and not enrollment.PENDING.exists()
        assert rpc('cancel',job_id=live['job_id'])['state']=='failed'
        assert subprocess.run(args).returncode
        blocked()
        tx = json.loads(enrollment.PENDING.read_bytes())
        assert set(tx['targets'])==set(names) and tx['unpacked'], tx
        # Simulate a lost service hold between two native dpkg invocations.
        lost = ROOT/'stopped-wsprrypi.service'
        lost.unlink()
        refused = subprocess.run(['dpkg','--configure','-a'],capture_output=True)
        assert refused.returncode and b'WsprryPi package transaction refused: station hold lost' in refused.stderr
        assert not (ROOT/'configure-interrupted').exists()
        lost.touch()
        if combined:
            assert 'rp1-gpclk-dkms' in tx['unpacked']
            execute('dpkg','--configure','rp1-gpclk-dkms')
            blocked()
        retry = [*apt,'install',*names] if combined else ['dpkg','--configure','-a']
        assert subprocess.run(retry).returncode and (ROOT/'configure-interrupted').is_file()
        blocked()
        assert subprocess.check_output(['dpkg-query','-W','-f=${db:Status-Status}','wsprrypi'],text=True) == 'half-configured'
        fault = ROOT/'interrupt-handback'
        fault.touch()
        assert subprocess.run(retry).returncode and enrollment.RESUME.exists()
        assert upload() == 'busy', 'job admitted during interrupted service handback'
        process.terminate()
        process.wait(timeout=10)
        process = subprocess.Popen([*PREFIX,'--maintenance-worker','--role','pi'])
        for _ in range(100):
            if Path(SOCKET).exists() or process.poll() is not None:
                break
            time.sleep(0.05)
        assert rpc('list.summary')['active'] is None and upload() == 'busy'
        fault.unlink()
        skip = ROOT/'skip-start'
        skip.touch()
        resume = ['/usr/bin/python3',str(enrollment.TOOL),'finish']
        assert subprocess.run(resume).returncode and enrollment.RESUME.exists()
        assert upload() == 'busy'
        skip.unlink()
        # A restart retry must still be bound to the original station and executable.
        machine = Path('/etc/machine-id')
        machine.write_text('2'*32+'\n')
        assert subprocess.run(resume).returncode and enrollment.RESUME.exists()
        machine.write_text('1'*32+'\n')
        path = Path('/usr/bin/wsprrypi')
        saved = ROOT/'package-binary'
        path.rename(saved)
        assert subprocess.run(resume).returncode and enrollment.RESUME.exists()
        saved.rename(path)
        owner = RecoveryJobs(CONFIG)
        assert owner.command({'action':'list.summary'})['active'] is None
        try:
            owner.command({'action':'restore.upload.start','request_id':uuid4().hex,'size':'1'})
        except RecoveryBusy:
            pass
        else:
            raise AssertionError('new maintenance worker admitted work during handback')
        foreign_command.touch()
        assert subprocess.run(resume).returncode and enrollment.RESUME.exists()
        foreign_command.unlink()
        rename = os.rename
        def interrupted_commit(source, target):
            assert source == enrollment.RESUME and target == enrollment.RETIRED
            assert enrollment.IDLE_ENV.is_file() and upload() == 'busy'
            rename(source,target)
            raise InterruptedError()
        with patch.object(os,'rename',side_effect=interrupted_commit):
            try:
                enrollment.finish()
            except InterruptedError:
                assert enrollment.RETIRED.is_dir() and not enrollment.IDLE_ENV.exists()
            else:
                raise AssertionError('handback commit interruption missing')
        execute(*resume)
        assert not enrollment.RETIRED.exists()
        assert not enrollment.PENDING.exists() and not enrollment.RESUME.exists()
        assert not list(ROOT.glob('stopped-*'))
        accepted = upload()
        assert accepted['state']=='uploading'
        rpc('cancel',job_id=accepted['job_id'])
        execute(*apt,'--reinstall','install',*names)
        assert not enrollment.PENDING.exists() and not enrollment.RESUME.exists()
        assert not list(ROOT.glob('stopped-*'))
        accepted = upload()
        assert accepted['state'] == 'uploading'
        rpc('cancel',job_id=accepted['job_id'])
        # The model keeps the broker live for independent requests, including
        # when systemd reports maintenance inactive. The backend Wants= edge
        # must preserve that initial service state on handback.
        inactive = ROOT/'stopped-wsprrypi-maintenance.service'
        execute('systemctl', 'stop', 'wsprrypi-maintenance.service')
        assert inactive.is_file()
        execute(*apt,'--reinstall','install',*names)
        assert inactive.is_file() and not enrollment.SKIP_MAINTENANCE.exists()
        if not combined:
            # Interruption after admission but before a same-version unpack.
            # A no-op configure cannot acknowledge the missing install event.
            enrollment.before([str(pool/'wsprrypi.deb')])
            refused = subprocess.run(resume,capture_output=True)
            assert refused.returncode and b'--reinstall install wsprrypi=2' in refused.stderr
            assert enrollment.PENDING.exists() and upload() == 'busy'
            execute(*apt,'--reinstall','install','wsprrypi=2')
            assert not enrollment.PENDING.exists() and not enrollment.RESUME.exists()
        print('PASS',names,'active job refusal, interruption, retry, independent job admission restored',flush=True)
    finally:
        process.terminate()
        process.wait()


if __name__ == '__main__':
    action = sys.argv[1]
    if action == 'blocked':
        blocked()
    elif action in ('app','combined','fresh'):
        test(action)
    else:
        raise ValueError(action)
