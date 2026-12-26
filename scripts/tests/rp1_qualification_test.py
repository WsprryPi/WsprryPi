#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline bundled-evidence installation and attribution; no target access."""
from contextlib import contextmanager, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rp1_qualification as Q

ROOT = Path(__file__).resolve().parents[2]


def observed(metadata, route):
    """Synthetic provider observation, never a live inspection."""
    software = metadata['software']
    binding = {'sourceCommit': software['sourceCommit'], 'productVersion': '1.0.0',
        'uapiSha256': software['uapiSha256'], 'compatibilityIdentities': software['compatibilityIdentities'],
        'files': metadata['runtimeFiles'], 'externalFiles': {'/companion': 'e'*64},
        'kernel': 'fixture-kernel', 'consumerNoteSha256': 'a'*64, 'controllerNoteSha256': 'b'*64,
        'modules': {n: {'path': '/modules/'+n, 'installedFileSha256': d*64,
                       'buildNoteSha256': note*64, 'version': '1.0.0', 'kernel': 'fixture-kernel'}
                    for n, d, note in [('rp1_gpclk_dkms', '1', 'a'), ('rp1_route_controller', '2', 'b')]}}
    binding['artifactSetSha256'] = Q.sha(json.dumps(binding, sort_keys=True, separators=(',', ':')).encode())
    expected = {**binding['files'], **binding['externalFiles'],
                **{m['path']: m['installedFileSha256'] for m in binding['modules'].values()}}
    report = {'contract': 'rp1-gpclk-runtime-readiness-v1', 'schemaVersion': 1,
        'identities': {'installedBinding': {'status': 'valid', 'value': binding}},
        'artifacts': {p: {'status': 'exact', 'expectedSha256': h, 'actualSha256': h}
                      for p, h in expected.items()}, 'routes': {'active': route},
        'modules': {n: {'status': 'loaded', 'version': '1.0.0', 'buildNoteSha256': d*64}
                    for n, d in [('rp1_gpclk_dkms', 'a'), ('rp1_route_controller', 'b')]},
        'manager': {'idle': {'state': {'outputLifecycle': {'snapshot': {
            'route': 1 if route == 'gpio4' else 2, 'compatibility': 3}}}}},
        'safety': {'operationalReady': False, 'outputInhibited': True}}
    owner = {'channel': 'release', 'sourceCommit': software['sourceCommit'], 'tag': 'v1.0.0',
             'manifest': {'package': {'sha256': software['assets']['rp1-gpclk-dkms_1.0.0-1_all.deb']}}}
    return report, owner


class Tests(unittest.TestCase):
    def setUp(self):
        self.lock = Q.strict_json(Q.lock_path().read_bytes())
        self.assets = Q.evidence_assets(Q.bundle_path(), self.lock)
        self.metadata, _ = Q.validate_assets(self.assets, self.lock)

    @contextmanager
    def deployment(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve()
            source = base/'source'; source.mkdir()
            for name, raw in self.assets.items(): (source/name).write_bytes(raw)
            runtime = base/'runtime'
            with patch.object(Q, 'bundle_path', return_value=source), patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
                yield runtime, source

    def test_bundle_preserves_original_release_and_independent_route_attribution(self):
        original = Q.strict_json((ROOT/'scripts/tests/fixtures/rp1-release-1.0.0.json').read_bytes())
        for key, value in original.items():
            self.assertEqual(self.lock['software'][key], value, key)
        self.assertEqual(self.metadata['metadataSource'], self.lock['metadataSource'])
        for route in ('gpio4', 'gpio20'):
            report, owner = observed(self.metadata, route)
            with patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
                result = Q.status(self.lock, route, report, owner)
            self.assertEqual(result['status'], 'verified')
            self.assertEqual(result['scope']['frequencyHz'], 14097100)
            self.assertEqual(result['structuralCompatibility'], 'Compatible-unqualified')
            self.assertFalse(result['permissionGate'])
            self.assertFalse(result['operationalReady'])
            report['modules']['rp1_gpclk_dkms']['buildNoteSha256'] = '0'*64
            self.assertEqual(Q.status(self.lock, route, report, owner)['status'], 'unattributed')

    def test_substituted_bytes_never_execute(self):
        for name in self.assets:
            changed = dict(self.assets); changed[name] += b'wrong'
            with self.subTest(name=name), self.assertRaises(ValueError):
                Q.validate_assets(changed, self.lock)
        with self.assertRaises(ValueError): Q.strict_json('{"x":1,"x":2}')

    def test_same_repository_does_not_transfer_evidence_to_replacement(self):
        for route in ('gpio4', 'gpio20'):
            report, owner = observed(self.metadata, route)
            owner.update(repository='WsprryPi/RP1-GPCLK-DKMS', tag='v2.0.0', sourceCommit='a'*40)
            report['identities']['installedBinding']['value'].update(productVersion='2.0.0', sourceCommit='a'*40)
            result = Q.status(self.lock, route, report, owner)
            self.assertEqual(result['status'], 'unattributed')
            self.assertFalse(result['permissionGate'])

    def test_patch_release_does_not_inherit_original_route_evidence(self):
        current = Q.strict_json((ROOT/'scripts/tests/fixtures/rp1-release-1.0.1.json').read_bytes())
        for route in ('gpio4', 'gpio20'):
            report, owner = observed(self.metadata, route)
            binding = report['identities']['installedBinding']['value']
            binding['sourceCommit'] = current['sourceCommit']
            binding['productVersion'] = current['productVersion']
            binding['compatibilityIdentities'] = current['compatibilityIdentities']
            owner.update(sourceCommit=current['sourceCommit'], tag=current['releaseTag'],
                         manifest={'package': {'sha256': current['assets']['rp1-gpclk-dkms_1.0.1-1_all.deb']}})
            with patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
                result = Q.status(self.lock, route, report, owner)
            self.assertEqual(result['status'], 'unattributed')
            self.assertFalse(result['permissionGate'])
            self.assertEqual(result['structuralCompatibility'], 'Compatible-unqualified')

    def test_missing_corrupt_oversized_symlink_and_fifo_inputs(self):
        report, owner = observed(self.metadata, 'gpio4')
        with self.deployment() as (runtime, source):
            self.assertEqual(Q.status(self.lock, 'gpio4', report, owner, runtime)['status'], 'missing')
            self.assertEqual(Q.status(self.lock, 'gpio4', report, owner)['status'], 'verified')
            (source/'rp1-qualification.json').write_bytes(b'{}')
            self.assertEqual(Q.status(self.lock, 'gpio4', report, owner)['status'], 'invalid')
            path = source/'large'; path.write_bytes(b'a'*20)
            with self.assertRaises(ValueError): Q.read(path, limit=10)
            link = source/'link'; link.symlink_to(path)
            with self.assertRaises(OSError): Q.read(link)
            pipe = source/'fifo'; os.mkfifo(pipe)
            with self.assertRaises(ValueError): Q.read(pipe)

if __name__ == '__main__': unittest.main()
