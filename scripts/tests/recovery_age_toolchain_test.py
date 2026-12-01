#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline checks for the recovery helper's pinned Go bootstrap."""
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import stat
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_recovery_age as build


class RecoveryToolchainTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.archive = self.root / 'test.tar.gz'
        self.version = 'go1.test'
        self.directory = self.root / self.version
        self.driver = self.directory / 'go/bin/go'
        self.network = self.enter_patch(build.urllib.request, 'urlopen',
                                        side_effect=AssertionError('unexpected download'))
        self.version_probe = self.enter_patch(build.subprocess, 'check_output',
                                              return_value=f'go version {self.version} linux/arm')

    def enter_patch(self, obj, name, **kwargs):
        mock = patch.object(obj, name, **kwargs)
        self.addCleanup(mock.stop)
        return mock.start()

    def fixture(self, entries):
        with tarfile.open(self.archive, 'w:gz') as archive:
            for name, kind, mode, data in entries:
                item = tarfile.TarInfo(name)
                if "\0" in name:
                    item.pax_headers["path"] = name
                item.type = kind
                item.mode = mode
                item.size = len(data)
                archive.addfile(item, io.BytesIO(data))
        selected = {'filename': self.archive.name,
                    'sha256': hashlib.sha256(self.archive.read_bytes()).hexdigest()}
        hosts = json.loads(build.PROVIDER.read_text())['toolchains']
        return {'go': self.version, 'toolchains': dict.fromkeys(hosts, selected)}

    def assert_unpublished(self):
        self.assertEqual(list(self.root.iterdir()), [self.archive])
        self.version_probe.assert_not_called()

    def test_cold_toolchain(self):
        provider = self.fixture([
            ('go/bin/go', tarfile.REGTYPE, 0o7100, b'driver\0'),
            ('go/pkg/tool/linux_arm/compile', tarfile.REGTYPE, 0o7777, b'compiler'),
            ('go/bin', tarfile.DIRTYPE, 0o000, b''),
            ('go/empty', tarfile.DIRTYPE, 0o7777, b''),
            ('go/VERSION', tarfile.REGTYPE, 0o7077, b'version\n'),
        ])
        old_mask = os.umask(0)
        try:
            result = build.toolchain(self.root, provider, supplied=None)
        finally:
            os.umask(old_mask)
        self.assertEqual(result, self.driver)
        self.version_probe.assert_called_once_with([str(self.driver), 'version'], text=True, timeout=15)
        tree = self.directory / 'go'
        for name, data, mode in [('bin/go', b'driver\0', 0o755),
                                 ('pkg/tool/linux_arm/compile', b'compiler', 0o755),
                                 ('VERSION', b'version\n', 0o644)]:
            self.assertEqual((tree / name).read_bytes(), data)
            self.assertEqual(stat.S_IMODE((tree / name).stat().st_mode), mode)
        for path in [tree, tree / 'bin', tree / 'pkg/tool', tree / 'empty']:
            self.assertTrue(path.is_dir())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o755)
        self.network.assert_not_called()

    def test_invalid_names_and_types(self):
        entries = [(name, tarfile.REGTYPE) for name in
                   ('', '.', '/go/file', 'go/../outside', 'gone/file', 'go', 'go/null\0name')]
        entries.extend(('go/bad', kind) for kind in
                       (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE,
                        tarfile.CHRTYPE, tarfile.BLKTYPE, tarfile.CONTTYPE))
        for name, kind in entries:
            with self.subTest(name=name, kind=kind):
                provider = self.fixture([('go/bin/go', tarfile.REGTYPE, 0o755, b'ok'),
                                         (name, kind, 0o644, b'')])
                with patch.object(build.shutil, 'copyfileobj') as copy:
                    with self.assertRaisesRegex(ValueError, 'Unsafe'):
                        build.toolchain(self.root, provider, None)
                    copy.assert_not_called()
                self.assert_unpublished()

    def test_conflicting_destinations(self):
        for names in [('go/bin', 'go/bin/go'), ('go/bin/go', 'go/bin'),
                      ('go/bin/go', 'go/./bin/go')]:
            with self.subTest(names=names):
                provider = self.fixture([(name, tarfile.REGTYPE, 0o755, b'x') for name in names])
                with self.assertRaises(OSError):
                    build.toolchain(self.root, provider, None)
                self.assert_unpublished()

    def test_partial_copy_failure(self):
        def fail_copy(source, output):
            output.write(source.read(1))
            raise OSError('copy failed')

        provider = self.fixture([('go/bin/go', tarfile.REGTYPE, 0o755, b'driver')])
        with patch.object(build.shutil, 'copyfileobj', side_effect=fail_copy):
            with self.assertRaisesRegex(OSError, 'copy failed'):
                build.toolchain(self.root, provider, None)
        self.assert_unpublished()

    def test_mismatching_archive_and_download(self):
        provider = self.fixture([('go/bin/go', tarfile.REGTYPE, 0o755, b'driver')])
        for selected in provider['toolchains'].values():
            selected['sha256'] = hashlib.sha256(b'unrelated').hexdigest()
        self.network.side_effect = None
        self.network.return_value = io.BytesIO(self.archive.read_bytes())
        with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
            build.toolchain(self.root, provider, None)
        self.network.assert_called_once()
        self.assert_unpublished()

    def test_archive_bounds_before_writes(self):
        item = tarfile.TarInfo('go/file')
        for count, size in [(30001, 0), (2, 512 * 1024 * 1024 + 1)]:
            with self.subTest(count=count, size=size):
                item.size = size
                with self.assertRaisesRegex(ValueError, 'exceeds bound'):
                    build.extract_toolchain(itertools.repeat(item, count), self.root)
                self.assertEqual(list(self.root.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
