#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Guest-only peer for a real application's restoration request."""
import json
import os
from pathlib import Path
import select
import socket
import struct
import time
import uuid

import populated as vm
import reconciliation_trace as trace


def restart_with_ack(*, refuse=False, installed=False, route='gpio4'):
    trace.guard()
    import schedule_guest
    simulated = schedule_guest.active()
    backend = 'simulated' if simulated else 'rp1-gpclk'
    probe = schedule_guest.executable() if installed else Path('/input/ack-station')
    token = str(uuid.uuid4())
    drop = vm.apt.OLD_UNITS/'wsprrypi.service.d/99-restore-test.conf'
    path = Path('/run/rp1-gpclk-dkms/route-manager.sock')
    path.parent.mkdir(exist_ok=True)
    old = trace.property_of(trace.DAEMON, 'MainPID')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(path))
        listener.listen()
        listener.settimeout(25)
        try:
            service = (f'[Service]\nExecStart=\nPrivateDevices=yes\nRestart=no\nType=exec\nExecStart={probe} -J --state-directory {vm.STATE} '
                       f'--backend {backend} --no-web\nEnvironment=WSPRRYPI_ROUTE_RESTORE_IDLE={token}\n')
            vm.put(drop, service.encode(), 0o600)
            vm.run('systemctl', 'daemon-reload')
            vm.run('systemctl', 'restart', trace.DAEMON)
            pid = int(trace.property_of(trace.DAEMON, 'MainPID'))
            assert pid > 1 and str(pid) != old and os.path.samefile(f'/proc/{pid}/exe', probe)
            state = dict(bootId=trace.BOOT.read_text().strip(), bindingSha256='a'*64,
                         controller=dict(route=1, flags=6, error=0, session=1, generation=1))
            state['outputLifecycle'] = dict(state, ready=True, executionAuthorized=False, route='gpio4')
            operations = ('query', 'idle') if refuse else ('query', 'idle', 'application-ready')
            if simulated:
                assert installed and not refuse and route in ('gpio4','gpio20')
                operations = ('application-ready',)
            for operation in operations:
                peer, _ = listener.accept()
                with peer:
                    peer.settimeout(2)
                    creds = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                    assert struct.unpack('3i', creds)[0] == pid
                    request = json.loads(peer.makefile('rb').readline(4096))
                    print('Observed operation', request.get('operation'), flush=True)
                    assert request['operation'] == operation
                    if operation == 'idle':
                        assert request['route'] == 'gpio4'
                    if operation == 'application-ready':
                        assert request == dict(schemaVersion=1, operation=operation, route=route,
                                               pid=pid, token=token, transmit=False)
                    reply = dict(schemaVersion=1, contract='rp1-gpclk-route-manager-runtime',
                                 status='ok', state={} if operation == 'application-ready' else state)
                    peer.sendall(json.dumps(reply).encode() + b'\n')
            if refuse:
                deadline = time.monotonic() + 25
                while trace.property_of(trace.DAEMON, 'MainPID') != '0':
                    assert time.monotonic() < deadline, 'refused endpoint did not exit'
                    assert not select.select([listener], [], [], .2)[0], 'premature acknowledgement'
                assert not select.select([listener], [], [], 0)[0]
                vm.run('journalctl', '--sync')
                logs = vm.output('journalctl', '-b', '--no-pager', f'_PID={pid}')
                assert 'Injected local endpoint refusal' in logs, logs
                assert 'could not acknowledge idle application readiness' in logs, logs
                print('APPLICATION_REFUSAL_VERIFIED', pid, flush=True)
                return pid
            vm.verify_idle_backend(probe if installed else vm.OLD, hold=False, pin=int(route[4:]))
            editing = vm.provider.recovery.Linux().installation_editing_state()
            assert editing == 'ready', editing
            assert str(pid) == trace.property_of(trace.DAEMON, 'MainPID')
            assert os.path.samefile(f'/proc/{pid}/exe', probe)
            print('APPLICATION_ACK_VERIFIED', pid, flush=True)
            return pid
        finally:
            path.unlink()
            drop.unlink(missing_ok=True)
            vm.run('systemctl', 'daemon-reload')


if __name__ == '__main__':
    trace.guard()
    from direct_driver import board
    vm.stage_station()
    board()
    fault = Path('/fixture/refuse-endpoint')
    fault.touch(exist_ok=False)
    rejected = restart_with_ack(refuse=True)
    fault.unlink()
    restored = restart_with_ack()
    assert restored != rejected
