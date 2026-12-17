#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Inactive RP1 takeover and selection probes for disconnected systemd guests."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from runtime_reconcile_test import System, recovery


def main():
    if sys.flags.optimize or os.geteuid() != 0:
        raise SystemExit("requires assertions and a disposable root guest")
    assert sys.argv[1:] == ['--disposable-guest']
    assert Path('/proc/1/comm').read_text().strip() == 'systemd'
    assert 'systemd.unit=check.target' in Path('/proc/cmdline').read_text().split()
    assert b'linux,dummy-virt' in Path('/run/original-device-tree/compatible').read_bytes()
    assert os.listdir('/sys/class/net') == ['lo']
    assert Path('/usr/libexec/rp1-gpclk-dkms/package_preflight.py').is_file()
    assert not recovery.provider_enabled()
    for args in (['switch-authority'], ['operator-recover', 'gpio4'],
                 ['operator-switch', 'gpio4', 'a'*64, 'a'*64],
                 ['operator-handback', 'gpio20', 'a'*64, 'a'*64]):
        result = subprocess.run([sys.executable, '-EsB', recovery.__file__, *args],
                                capture_output=True, text=True, timeout=45)
        assert result.returncode and 'RP1 is inactive' in result.stderr, result

    # Use the real policy and transaction journal with a simulated old owner.
    # Never submit a request to the physical provider from a fixture.
    for route in ('gpio4', 'gpio20'):
        with tempfile.TemporaryDirectory(dir='/run') as directory, patch.multiple(
                recovery, HOLD=Path(directory)/'hold', HANDED_BACK=Path(directory)/'returned'):
            station = System(route)
            station.verify_takeover_installation = lambda: None
            station.active = route
            station.state = 'exact_ready'
            retired = []

            def release(selected):
                assert selected == station.active == route
                retired.append(selected)
                station.active = None
                station.state = 'neutral_ready'

            station.release_route = release
            station.record['runtime']['bindingSha256'] = '0'*64
            try:
                recovery.takeover(station, 'takeover-begin')
            except recovery.installer.ContractError:
                assert not retired and recovery.takeover_phase() == 'maintenance'
            else:
                raise AssertionError('foreign binding accepted')
            station.record['runtime']['bindingSha256'] = 'a'*64
            for action in ('takeover-begin', 'takeover-begin', 'takeover-ready'):
                recovery.takeover(station, action)
            assert retired == [route] and recovery.takeover_phase() == 'selection'
            recovery.prepare(station)
            assert station.env is True
            assert recovery.reconcile(station) == 'not-applicable'
            for kwargs in ({}, dict(setup_pid=123, setup_route=route), dict(package_route=route)):
                try:
                    recovery.restore_installation(station, **kwargs)
                except recovery.installer.ContractError as error:
                    assert 'RP1 is inactive' in str(error)
                else:
                    raise AssertionError('inactive route restored')
            assert station.active is None and not station.config['transmit']
            assert not any(name.endswith('-ensure') for name, _ in station.calls)
            print('PASS-owner-retirement', route)


if __name__ == '__main__':
    main()
