#!/usr/bin/env python3
"""Hardware-free picotool command and archive checks."""
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import picotool_install as tool
import build_picotool as builder


def fixture(directory, target='armv6-bookworm'):
    payload, output = directory/'payload', directory/'export'
    payload.mkdir()
    output.mkdir()
    for name in ('picotool', 'enc_bootloader.elf', 'xip_ram_perms.elf', 'rp2350_otp_contents.json'):
        (payload/name).write_bytes(name.encode())
    (payload/'licenses').mkdir()
    (payload/'licenses/NOTICE').write_text('upstream notice')
    record = builder.package(payload, output, target)
    data = (output/record['asset']).read_bytes()
    return {'schema': 'wsprrypi-picotool-release/1', 'targets': {target: record}}, data


class PicotoolTest(unittest.TestCase):

    @staticmethod
    def output(*arguments, **_kwargs):
        if arguments[1:] == ('version',):
            return 'picotool v2.3.1 (Linux, GNU, Release)\n'
        if len(arguments) == 3 and arguments[1] == 'help' and arguments[2] in tool.OPTIONS:
            return ' '.join(tool.OPTIONS[arguments[2]])
        raise AssertionError('unexpected picotool command')

    def test_validate_only_uses_version_and_help(self):
        with patch.object(tool, 'run', side_effect=self.output) as run:
            tool.validate('/fixture/picotool')
        self.assertEqual([call.args[1:] for call in run.call_args_list],
                         [('version',), *(('help', name) for name in tool.OPTIONS)])

    def test_independent_compatible_upgrade(self):
        def newer(*args):
            return self.output(*args).replace('v2.3.1', 'v2.9.4')
        with patch.object(tool, 'run', side_effect=newer):
            self.assertEqual(tool.validate('picotool'), '2.9.4')

    def test_one_target_without_station_tag(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            policy, data = fixture(root)
            record = tool.policy_record(policy, 'armv6-bookworm')
            with self.assertRaisesRegex(ValueError, 'Unsupported picotool target'):
                tool.policy_record(policy, 'aarch64-trixie')
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                tool.unpack(data[:-1], record, root/'bad')
            self.assertFalse((root/'bad').exists())
            tool.unpack(data, record, root/'valid')
            self.assertEqual((root/'valid/picotool').read_bytes(), b'picotool')

    def test_wrong_member_and_cpu_refuse_before_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy, data = fixture(root)
            record = tool.policy_record(policy, 'armv6-bookworm')
            record['files']['picotool']['sha256'] = '0'*64
            with self.assertRaisesRegex(ValueError, 'file identity'):
                tool.unpack(data, record, root/'invalid')
            # An ARM64 ELF cannot satisfy the ARMv6 target.
            candidate = root/'binary'
            candidate.write_bytes(b'\x7fELF\x02\x01' + bytes(10) + b'\x03\x00\xb7\x00' + bytes(44))
            with patch.object(tool, 'run') as run:
                with self.assertRaisesRegex(ValueError, 'armv6 ELF'):
                    tool.validate_elf(candidate, 'armv6-bookworm')
                run.assert_not_called()

    def test_reject_incompatible_or_usbless_tool(self):
        for report in ('picotool v2.2.0 (Linux)', 'picotool v3.0.0 (Linux)',
                       'picotool v2.3.1 (Linux) without USB support', 'unknown'):
            with self.subTest(report=report), patch.object(tool, 'run', return_value=report):
                with self.assertRaises(ValueError):
                    tool.validate('picotool')

    def test_reject_missing_command_options(self):
        for operation in tool.OPTIONS:
            def output(*arguments, **kwargs):
                return '--serial-number' if arguments[1:] == ('help', operation) else self.output(*arguments)
            with self.subTest(operation=operation), patch.object(tool, 'run', side_effect=output):
                with self.assertRaises(ValueError):
                    tool.validate('picotool')

    def test_unsafe_archive_entries_and_incomplete_inventory_are_refused(self):
        for name, kind in (('../escape', tarfile.REGTYPE), ('/escape', tarfile.REGTYPE),
                           ('picotool', tarfile.SYMTYPE), ('unexpected', tarfile.REGTYPE)):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                policy, _data = fixture(root)
                buffer = io.BytesIO()
                with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
                    info = tarfile.TarInfo(name)
                    info.type = kind
                    archive.addfile(info, io.BytesIO())
                data = buffer.getvalue()
                record = {**policy['targets']['armv6-bookworm'], 'bytes': len(data), 'sha256': tool.sha(data)}
                with self.assertRaises(ValueError):
                    tool.unpack(data, record, root/'unpacked')
                self.assertFalse((root/'escape').exists())

if __name__ == '__main__':
    unittest.main()
