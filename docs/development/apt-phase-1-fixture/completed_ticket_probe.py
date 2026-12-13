#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Probe the released owner's ticket comparison with no device or file writes."""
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
ticket = dict(plan=digest, state=str(state), phase='complete')

# Isolate the dispatch after validation. Nothing here qualifies a real archive.
with patch.multiple(owner, ACTIVE_CLIENT=client, secure_state_dir=lambda path: path,
                    load_plan=lambda path: plan, validate_candidate_before_update=lambda *a: None,
                    apt_ticket=lambda: ticket, load_ownership_record=lambda *a: ({}, None, None)):
    result = owner.apt_handoff(args, None)
    assert result == dict(planSha256=digest, handoffContract='rp1-native-apt-v1')
    for key, changed in (('state', '/fixture/previous'), ('plan', 'a' * 64)):
        with patch.dict(ticket, {key: changed}):
            try:
                owner.apt_handoff(args, None)
            except owner.ContractError as error:
                assert 'another native plan is pending' in str(error)
                print('BLOCKED completed ticket with changed', key, error)
            else:
                raise AssertionError('Owner behavior changed. Reassess the managed upgrade gate.')
