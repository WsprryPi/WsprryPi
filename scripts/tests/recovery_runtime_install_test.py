# SPDX-License-Identifier: MIT
"""Package only synthetic runtime files into an owned temporary root."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('recovery_runtime_install', ROOT / 'scripts/recovery_runtime_install.py')
subject = importlib.util.module_from_spec(spec)
spec.loader.exec_module(subject)


class RecoveryRuntimeInstallTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='recovery-runtime-install-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.source = self.root / 'source';self.source.mkdir()
        for name in (*subject.MODULES, 'THIRD_PARTY_NOTICES.txt'):
            member = self.source / name
            member.write_text('# synthetic ' + name + '\n')
            member.chmod(0o644)
        self.binary = self.root / 'binary'
        self.binary.write_text('#!/bin/sh\n[ "$1" = "--export-recovery-age-helper" ] || exit 2\nprintf synthetic-helper\n')
        self.binary.chmod(0o755)
        self.destination = self.root / 'installed'

    def test_fixed_package_export_modes_and_no_rewrite_when_unchanged(self):
        subject.install(self.binary, self.source, self.destination)
        helper = self.destination / 'recovery-age'
        self.assertEqual(helper.read_bytes(), b'synthetic-helper')
        self.assertEqual(helper.stat().st_mode & 0o777, 0o755)
        members = list((self.destination / 'recovery').iterdir())
        before = {path.name: path.stat().st_mtime_ns for path in members}
        self.assertEqual(set(before), set(subject.MODULES) | {'THIRD_PARTY_NOTICES.txt'})
        subject.install(self.binary, self.source, self.destination)
        self.assertEqual(before, {path.name: path.stat().st_mtime_ns for path in members})
        self.assertTrue(all(path.stat().st_mode & 0o777 == 0o644 for path in members))

    def checkout(self):
        repo = self.root / 'repo'
        source = repo / 'src/application_recovery'
        source.parent.mkdir(parents=True)
        self.source.rename(source)
        subprocess.run(['git', 'init', '-q', repo], check=True)
        subprocess.run(['git', '-C', repo, 'add', '.'], check=True)
        subprocess.run(['git', '-C', repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                        '-c', 'commit.gpgsign=false', 'commit', '-qm', 'Fixture'], check=True)
        for member in source.iterdir():
            member.chmod(0o664)
        return repo, source

    def test_group_writable_checkout_uses_exact_committed_bytes_and_preserves_modes(self):
        repo, source = self.checkout()
        with self.assertRaises(ValueError):
            subject.install(self.binary, source, self.destination)
        subject.install_checkout(self.binary, repo, self.destination)
        for original in source.iterdir():
            installed = self.destination / 'recovery' / original.name
            self.assertEqual(installed.read_bytes(), original.read_bytes())
            self.assertEqual(original.stat().st_mode & 0o777, 0o664)
            self.assertEqual(installed.stat().st_mode & 0o777, 0o644)

        member = source / 'jobs.py'
        member.write_text('modified after checkout')
        subprocess.run(['git', '-C', repo, 'add', '.'], check=True)
        with self.assertRaises(ValueError):
            subject.install_checkout(self.binary, repo, self.destination)
        self.assertEqual((self.destination / 'recovery/jobs.py').read_text(), '# synthetic jobs.py\n')

    def test_checkout_refuses_unsafe_members_even_with_matching_content(self):
        repo, source = self.checkout()
        member = source / 'jobs.py'
        member.chmod(0o666)
        with self.assertRaises(ValueError):
            subject.install_checkout(self.binary, repo, self.destination)
        member.chmod(0o664)
        other = self.root / 'alias'
        os.link(member, other)
        with self.assertRaises(ValueError):
            subject.install_checkout(self.binary, repo, self.destination)
        member.unlink()
        member.symlink_to(other)
        with self.assertRaises(OSError):
            subject.install_checkout(self.binary, repo, self.destination)
        self.assertFalse(self.destination.exists())

    def test_shared_source_directory_verifies_members_with_private_modes(self):
        repo, source = self.checkout()
        source.chmod(0o775)
        member = source / 'jobs.py'
        member.chmod(0o644)
        subject.install_checkout(self.binary, repo, self.destination)
        member.write_text('uncommitted')
        with self.assertRaises(ValueError):
            subject.install_checkout(self.binary, repo, self.destination)
        self.assertEqual((self.destination / 'recovery/jobs.py').read_text(), '# synthetic jobs.py\n')

    def test_unsafe_installed_notice_preserves_earlier_members(self):
        subject.install(self.binary, self.source, self.destination)
        member = self.source / 'jobs.py'
        member.write_text('updated')
        (self.destination / 'recovery/THIRD_PARTY_NOTICES.txt').chmod(0o666)
        with self.assertRaises(ValueError):
            subject.install(self.binary, self.source, self.destination)
        self.assertEqual((self.destination / 'recovery/jobs.py').read_text(), '# synthetic jobs.py\n')

    def test_unsafe_ancestor_refuses_before_creating_destination(self):
        outside = self.root / 'outside'
        outside.mkdir()
        alias = self.root / 'alias'
        alias.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            subject.install(self.binary, self.source, alias / 'new-runtime')
        self.assertFalse((outside / 'new-runtime').exists())

    def test_export_failure_preserves_installed_package(self):
        subject.install(self.binary, self.source, self.destination)
        self.binary.write_text('#!/bin/sh\nexit 2\n')
        with self.assertRaises(ValueError):
            subject.install(self.binary, self.source, self.destination)
        self.assertEqual((self.destination / 'recovery-age').read_bytes(), b'synthetic-helper')

    def test_linked_source_or_installed_member_refuses(self):
        source = self.source / 'jobs.py';source.unlink();source.symlink_to(self.source / 'worker.py')
        with self.assertRaises(OSError):
            subject.install(self.binary, self.source, self.destination)
        source.unlink();source.write_text('# synthetic jobs\n');source.chmod(0o644)
        subject.install(self.binary, self.source, self.destination)
        member = self.destination / 'recovery/jobs.py';member.unlink();member.symlink_to(self.root / 'outside')
        with self.assertRaises(ValueError):
            subject.install(self.binary, self.source, self.destination)
        self.assertFalse((self.root / 'outside').exists())


if __name__ == '__main__':
    unittest.main()
