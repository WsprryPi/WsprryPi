#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Probe dispatch and receipt binding. Guest APT tests cover actual rollover."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import provider_lifecycle as owner

state = Path('/fixture/next')
client = 'WsprryPi/WsprryPi'
plan = dict(client=client, decision=dict(install=True),
            resolved=dict(channel='release', packagePath=str(state/'candidate.deb'), manifest={}))
digest = owner.sha256_bytes(owner.canonical(plan))
args = SimpleNamespace(command='apt-check', state_dir=state, plan_sha256=digest)
receipt = dict(client=client, channel='release', runtime={'binding': 'current'})
ticket = dict(plan=digest, state=str(state), phase='complete',
              successor={'client': client, 'channel': 'release'},
              runtimeSha256=owner.sha256_bytes(owner.canonical(receipt['runtime'])))


def refused(reason):
    try:
        owner.apt_handoff(args, None)
    except owner.ContractError as error:
        assert reason in str(error), error
    else:
        raise AssertionError(reason)


with patch.multiple(owner, ACTIVE_CLIENT=client, secure_state_dir=lambda path: path,
                    load_plan=lambda path: plan, validate_candidate_before_update=lambda *a: None,
                    apt_ticket=lambda: ticket, load_ownership_record=lambda *a: (receipt, None, None)):
    assert owner.apt_handoff(args, None) == dict(planSha256=digest, handoffContract='rp1-native-apt-v1')
    for change in (dict(runtimeSha256='0'*64), dict(successor={}), dict(state='/fixture/other')):
        with patch.dict(ticket, change):
            refused('another native plan is pending' if 'state' in change else 'differs from installed ownership')
    with patch.dict(ticket, plan='a'*64):
        with patch.dict(ticket, phase='released'):
            refused('another native plan is pending')
        # A new plan against a completed ticket reaches predecessor validation.
        with patch.object(owner, 'record_digest', return_value='b'*64):
            refused('unqualified package predecessor')
print('Completed ticket replay, receipt binding, pending isolation, and rollover dispatch passed')
