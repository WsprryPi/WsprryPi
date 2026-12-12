#!/usr/bin/env python3
"""One-time recovery for the interrupted, enrolled 1.1.2-1 to 1.1.3-1 test."""
import json
import os
from pathlib import Path
import sys

# The operator installs this kit into a fresh root-owned directory under /opt.
BASE = Path(__file__).resolve().parent
sys.path[:0] = ['/usr/local/lib/wsprrypi-apt', str(BASE / 'scripts')]
import enrollment as station
import provider_lifecycle as rp1
import runtime_binding

TARGET = {'version': '1.1.3-1', 'arch': 'all',
          'sha': '97da79591cb338e3deb371a2bf202e11c643fd47412751e3fc4dd4cf8abd37a5'}


def resume():
    station.need(os.geteuid() == 0, 'station enrollment recovery requires root')
    with station.lock():
        config = json.loads(station.contents(station.CONFIG))
        station.authenticate({station.DRIVER: TARGET}, config)
        station.require_active_driver_policy(config)
        station.verify_script_station(config['predecessor'])
        station.legacy_services()
        tx = station.driver_record()
        station.need(tx and tx['phase'] == 'releasing' and tx['targets'] == {station.DRIVER: TARGET}
                     and not tx['configured'] and not tx['unpacked'], 'expected interrupted pre-unpack takeover')
        coordinator, system = station.driver_runtime()
        with system.lock(wait=True):
            coordinator.require_isolated_dpkg()
            state = Path(tx['state'])
            intent = json.loads(station.contents(coordinator.PACKAGE_INTENT))
            digest = intent['digest']
            station.need(intent['state'] == str(state), 'station release plan changed')
            coordinator.package_idle(system, digest)
            coordinator.verify_package_candidate(state, digest, TARGET['sha'])
            checked = coordinator.package_provider('apt-check', state, digest)
            station.need(checked.get('planSha256') == digest and checked.get('handoffContract') == 'rp1-native-apt-v1',
                         'provider handoff contract changed')
            with rp1.lifecycle_lock():
                ticket = rp1.apt_ticket()
                station.need(ticket and ticket['phase'] == 'releasing' and ticket['plan'] == digest
                             and ticket['state'] == str(state), 'expected the original releasing ticket')
                previous = ticket['predecessor']
                station.need(previous['client'] == 'WsprryPi/WsprryPi' and previous['channel'] == 'release'
                             and previous['sourceCommit'] == runtime_binding.V112_SOURCE
                             and previous['manifest']['debianVersion'] == '1.1.2-1' and 'runtime' in previous,
                             'different provider predecessor')
                record, identity, _ = rp1.load_ownership_record(rp1.DEFAULT_RECORD)
                passive = {k: v for k, v in previous.items() if k != 'runtime'}
                if record == passive:
                    return
                plan = rp1.load_plan(state)
                station.need(record == previous and rp1.record_digest(rp1.DEFAULT_RECORD) == plan['recordSha256'],
                             'predecessor receipt changed')
                rp1.retire_bound_runtime(rp1.DEFAULT_RECORD, record, identity, rp1.Runner(),
                                         BASE / 'scripts/runtime_provider.py')


if __name__ == '__main__':
    resume()
    print('Predecessor runtime retired. Resume the enrolled APT transaction.')
