#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise installer ownership transitions with an isolated filesystem and loaded units."""
from contextlib import ExitStack, nullcontext
import gzip
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixture_filesystem import snapshot

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import rp1_startup as policy

startup = policy.startup
owner = policy.owner
quality = policy.qualification


class Retirement(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.runtime = self.path(owner.CODE).parent
        self.files = {str(self.path(name)): source for name, source in startup.FILES.items()}
        self.drop = next(Path(name) for name in self.files if name.endswith(startup.DROP_IN))
        self.unit = next(Path(name) for name in self.files if name.endswith(startup.UNIT))
        self.loaded = False
        self.active = False
        self.shadow_worker = False
        self.reloads = 0
        self.fail_reload = 0

        def replace(module, name, value):
            stack.enter_context(patch.object(module, name, value))

        replace(startup, 'FILES', self.files)
        replace(startup, 'STATE', self.path(str(startup.STATE)))
        replace(startup.recovery, 'CHECKPOINT', self.path(str(startup.recovery.CHECKPOINT)))
        replace(startup, 'read', self.read)
        # Root privilege and the Linux worker lock are outside this filesystem fixture.
        replace(startup, 'worker_lock', lambda **kwargs: nullcontext())
        replace(startup.subprocess, 'run', self.systemctl)
        replace(quality, 'RUNTIME', self.runtime)
        replace(quality, 'OWNER_UID', os.geteuid())
        read, write = quality.read, quality.write_atomic
        replace(quality, 'read', lambda p, **kw: read(p) if not kw.get('trusted') else self.read(p))
        replace(quality, 'write_atomic', lambda p, data, mode=0o644: write(p, data, mode, trusted=False))

    def path(self, name):
        return owner.physical(self.root, name)

    def read(self, path):
        self.assertTrue(path.is_relative_to(self.root), path)
        return owner.read(path)

    def write(self, path, data, mode=0o644):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(mode)

    def systemctl(self, argv, **kwargs):
        if argv[0] == '/usr/bin/busctl':
            self.assertEqual(argv[-1], 'UnitPath')
            paths = [str(self.unit.parent), str(self.root / 'usr/lib/systemd/system')]
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps({'type': 'as', 'data': paths}))
        self.assertEqual(argv[0], '/usr/bin/systemctl')
        query = argv[1]
        text = ''
        status = 0
        if query == 'daemon-reload':
            self.reloads += 1
            if self.loaded:
                self.assertTrue(self.unit.exists())
                self.assertTrue(self.path(owner.CODE).exists())
                self.assertTrue((self.runtime / 'runtime_reconcile.py').exists())
            if self.reloads == self.fail_reload:
                raise subprocess.CalledProcessError(1, argv)
            self.loaded = self.drop.exists()
        elif query == 'show':
            text = 'LoadState=loaded'
            if argv[2] == startup.UNIT and (self.unit.exists() or self.shadow_worker):
                text += '\nExecStart=runtime_reconcile.py'
            elif argv[2] == 'wsprrypi.service' and self.loaded:
                text += '\nExecStartPre=runtime_reconcile.py'
        elif query in ('list-jobs', 'list-units'):
            text = startup.UNIT if self.active else ''
        elif query == 'is-failed':
            status = 1
        else:
            self.fail(f'unexpected service operation: {argv}')
        return subprocess.CompletedProcess(argv, status, stdout=text)

    def install_non_rp1(self):
        policy.retire('install', root=self.root)
        owner.begin(self.root, ROOT)
        self.write(self.path(owner.HISTORY_CONTROL), (ROOT / 'scripts/history_install.py').read_bytes(), 0o755)
        owner.complete(self.root, collect_route_cache=False)

    def legacy(self):
        # Exact 775ac080 helper, compressed only to keep this offline fixture small.
        raw = gzip.decompress((ROOT / 'scripts/tests/fixtures/route_application-775ac080.py.gz').read_bytes())
        self.assertEqual(owner.digest(raw), policy.LEGACY_ROUTE)
        self.write(self.path(owner.CODE), raw, 0o755)
        startup.apply()

    def test_fresh_upgrade_repeat_and_uninstall(self):
        self.install_non_rp1()
        self.assertEqual(self.reloads, 0)
        self.assertTrue(self.path(owner.HISTORY_CONTROL).exists())
        self.assertFalse(self.path(owner.CODE).exists())
        self.assertFalse(any(Path(name).exists() for name in self.files))
        owner.remove(self.root)
        self.legacy()
        self.assertTrue(self.loaded)
        self.assertFalse(self.path(owner.STATE).exists())
        before = snapshot(self.root)
        policy.retire('install', plan=True, root=self.root)
        self.assertEqual(before, snapshot(self.root))
        self.install_non_rp1()
        self.assertFalse(self.loaded)
        self.assertFalse(any(Path(name).exists() for name in self.files))
        self.assertFalse(self.path(owner.CODE).exists())
        self.install_non_rp1()
        policy.retire('uninstall', root=self.root)
        owner.remove(self.root)
        self.assertFalse(self.path(owner.STATE).exists())

    def test_completed_receipts_and_retry_at_each_reload(self):
        owner.begin(self.root, ROOT)
        self.write(self.path(owner.CODE), (ROOT / 'scripts/route_application.py').read_bytes(), 0o755)
        startup.apply()
        quality.install_runtime(quality.strict_json(quality.lock_path().read_bytes()))
        owner.complete(self.root)
        evidence = self.runtime / 'operator-measurements.txt'
        self.write(evidence, b'measurement')
        for remaining_hooks in (True, False):
            self.fail_reload = self.reloads + (1 if remaining_hooks else 2)
            with self.assertRaises(subprocess.CalledProcessError):
                self.install_non_rp1()
            self.assertEqual(self.loaded, remaining_hooks)
            self.assertTrue(self.path(owner.CODE).exists())
            self.assertTrue((self.runtime / 'runtime_reconcile.py').exists())
            self.assertTrue((self.runtime / 'rp1_qualification.py').exists())
        self.install_non_rp1()
        self.assertFalse(self.loaded)
        self.assertFalse(startup.STATE.exists())
        self.assertFalse(any((self.runtime / name).exists() for name in quality.INSTALLED_FILES))
        self.assertEqual(evidence.read_bytes(), b'measurement')

    def test_unsafe_states_preserve_dependencies_before_mutation(self):
        self.legacy()
        for path in (self.drop, self.path(owner.CODE), startup.recovery.CHECKPOINT,
                     self.path('/etc/rp1-gpclk-dkms/runtime-controller.json')):
            original = path.read_bytes() if path.exists() else None
            mode = path.stat().st_mode if original is not None else 0o600
            self.write(path, b'foreign', mode)
            before = snapshot(self.root)
            with self.assertRaisesRegex(ValueError, path.name):
                policy.retire('install', root=self.root)
            self.assertEqual(snapshot(self.root), before)
            if original is None:
                path.unlink()
            else:
                self.write(path, original, mode)
        self.active = True
        with self.assertRaisesRegex(ValueError, startup.UNIT):
            policy.retire('install', root=self.root)
        self.assertTrue(self.loaded)
        self.active = False
        startup.STATE.unlink()
        self.write(startup.recovery.CHECKPOINT, b'pending')
        with self.assertRaisesRegex(ValueError, startup.recovery.CHECKPOINT.name):
            policy.retire('install', root=self.root)
        self.assertTrue(self.path(owner.CODE).exists())

    def test_alternate_unit_or_drop_in_retains_original_before_first_reload(self):
        self.legacy()
        for relative in (Path(startup.UNIT), Path('wsprrypi.service.d') / startup.DROP_IN):
            alternate = self.root / 'usr/lib/systemd/system' / relative
            self.write(alternate, self.unit.read_bytes() if relative.name == startup.UNIT else self.drop.read_bytes())
            before = snapshot(self.root)
            for dry_run in (True, False):
                with self.assertRaises(ValueError) as refused:
                    policy.retire('install', plan=dry_run, root=self.root)
                self.assertIn(str(alternate), str(refused.exception))
                self.assertEqual(before, snapshot(self.root))
                self.assertTrue(self.loaded)
            alternate.unlink()
        self.install_non_rp1()
        self.assertFalse(self.loaded)

    def test_shadow_worker_retains_imports_until_effective_unit_is_detached(self):
        self.legacy()
        self.shadow_worker = True
        with self.assertRaisesRegex(ValueError, startup.UNIT):
            policy.retire('install', root=self.root)
        self.assertTrue(self.path(owner.CODE).exists())
        self.assertTrue((self.runtime / 'runtime_reconcile.py').exists())
        self.assertTrue(startup.STATE.exists())
        self.shadow_worker = False
        self.install_non_rp1()
        self.assertFalse(self.path(owner.CODE).exists())

    def test_receiptless_shipped_startup_files_and_unattributed_insights(self):
        self.legacy()
        startup.STATE.unlink()
        history = self.path(owner.HISTORY_CONTROL)
        self.write(history, b'operator copy')
        before = snapshot(self.root)
        with self.assertRaisesRegex(ValueError, history.name):
            self.install_non_rp1()
        self.assertEqual(before, snapshot(self.root))
        history.unlink()
        self.install_non_rp1()
        self.assertFalse(self.loaded)
        self.assertFalse(self.path(owner.CODE).exists())

    def test_symlink_to_exact_legacy_bytes_is_refused(self):
        self.legacy()
        code = self.path(owner.CODE)
        saved = code.rename(self.root / 'backup')
        code.symlink_to(saved)
        with self.assertRaisesRegex(ValueError, code.name):
            policy.retire('install', root=self.root)
        self.assertTrue(self.loaded)
        self.assertEqual(owner.digest(saved.read_bytes()), policy.LEGACY_ROUTE)

    def shell_install(self, model, chip, action='install', dry=False):
        compatible = self.root / 'compatible'
        compatible.write_bytes(f'raspberrypi,{model}\0brcm,{chip}\0'.encode())
        # Keep the installer's dispatch, dry-run decisions, and helper order.
        # The only commands crossing the subprocess boundary are the fixed
        # helper CLIs and install(1), mapped onto the same fixture filesystem.
        shell = r'''
set -eu
exec 3>&1
source "$SOURCE/scripts/install.sh"
LOCAL_REPO_DIR="$SOURCE"
IS_REPO=true
ACTION="$TEST_ACTION"
DRY_RUN="$TEST_DRY"
rpc() {
    printf '%s\t' "$@" >&3
    printf '\n' >&3
    IFS= read -r reply
    [[ "$reply" == ok* ]] || return 1
    [[ "$reply" == ok ]] || printf '%s\n' "${reply#ok }"
}
python3() { rpc python3 "$@"; }
install() { rpc install "$@"; }
systemctl() { [[ "$1" == is-active ]] && return 3; return 99; }
exec_command() { shift; [[ "$DRY_RUN" == true ]] || "$@"; }
prepare_application_startup
if [[ "$ACTION" == install ]]; then
    begin_application_ownership
    manage_route_application
    complete_application_ownership
else
    manage_route_application
    remove_application_ownership
fi
'''
        env = dict(os.environ, SOURCE=str(ROOT), TEST_ACTION=action, TEST_DRY=str(dry).lower())
        with subprocess.Popen(['bash', '-c', shell], env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as child:
            try:
                for line in child.stdout:
                    command = line.rstrip('\t\n').split('\t')
                    reply = self.fixture_command(command, compatible)
                    child.stdin.write('ok' + (' ' + reply if reply else '') + '\n')
                    child.stdin.flush()
            finally:
                child.stdin.close()
            self.assertEqual(child.wait(timeout=10), 0)

    def fixture_command(self, command, compatible):
        if command[0] == 'install':
            path = self.path(command[-1])
            if '-d' in command:
                path.mkdir(parents=True, exist_ok=True)
            else:
                self.write(path, Path(command[-2]).read_bytes(), 0o755)
            return
        self.assertEqual(command.pop(0), 'python3')
        if command[0] == '-B':
            command.pop(0)
        helper, operation, *flags = command
        self.assertEqual(Path(helper).parent, ROOT / 'scripts')
        if helper.endswith('/rp1_startup.py'):
            if operation == 'classify':
                return policy.hardware(compatible)
            self.assertEqual(policy.hardware(compatible), 'non-rp1')
            policy.retire(operation, '--plan' in flags, self.root)
        elif helper.endswith('/install_ownership.py'):
            if operation == 'begin':
                owner.begin(self.root, ROOT)
            elif operation == 'complete':
                owner.complete(self.root, collect_route_cache='--omit-route-cache' not in flags)
            else:
                self.assertEqual(operation, 'remove')
                owner.remove(self.root)
        elif helper.endswith('/install_runtime_reconcile.py'):
            self.assertEqual(operation, 'install')
            startup.apply()
        elif helper.endswith('/rp1_qualification.py'):
            self.assertEqual(operation, 'install-runtime')
            quality.install_runtime(quality.strict_json(quality.lock_path().read_bytes()))
        else:
            self.fail(f'unexpected fixture command: {command}')

    def test_shell_install_admits_legacy_helper_and_preserves_shared_setup(self):
        self.legacy()
        self.shell_install('model-b-plus', 'bcm2835', dry=True)
        self.assertTrue(self.loaded)
        self.assertFalse(self.path(owner.STATE).exists())
        for _ in range(2):
            self.shell_install('model-b-plus', 'bcm2835')
            self.assertTrue(self.path(owner.HISTORY_CONTROL).exists())
            self.assertFalse(self.path(owner.CODE).exists())
            self.assertFalse(self.loaded)
        self.shell_install('model-b-plus', 'bcm2835', 'uninstall')
        self.assertFalse(self.path(owner.STATE).exists())

    def test_shell_installs_pi5_and_cm5_hooks_independently_of_provider_skip(self):
        with patch.dict(os.environ, INSTALL_RP1_GPCLK_DKMS='false'):
            for model in ('5-model-b', '5-compute-module'):
                self.shell_install(model, 'bcm2712')
                self.assertTrue(self.loaded)
                self.assertTrue(self.path(owner.CODE).exists())
                self.assertTrue((self.runtime / 'rp1-qualification-files.json').exists())

    def test_positive_hardware_pairs_and_ambiguous_inputs(self):
        installer_models = re.findall(r'\["Raspberry Pi [^"|]+\|([^|]+)\|(bcm[0-9]+)"\]="Supported"',
                                      (ROOT / 'scripts/install.sh').read_text())
        self.assertEqual(set(installer_models), {(m, c) for c, models in policy.BOARDS.items() for m in models})
        path = self.root / 'compatible'
        for model, chip, kind in [('model-b-plus', 'bcm2835', 'non-rp1'),
                                  ('5-model-b', 'bcm2712', 'rp1'), ('5-compute-module', 'bcm2712', 'rp1')]:
            path.write_bytes(f'raspberrypi,{model}\0brcm,{chip}\0'.encode())
            self.assertEqual(policy.hardware(path), kind)
        for bad in (b'brcm,bcm2835\0', b'raspberrypi,model-b-plus\0brcm,bcm2712\0',
                    b'raspberrypi,model-b-plus\0raspberrypi,5-model-b\0brcm,bcm2835\0',
                    b'raspberrypi,unknown\0brcm,bcm2835\0', b'raspberrypi,model-b-plus\0brcm,bcm2835'):
            path.write_bytes(bad)
            with self.assertRaisesRegex(ValueError, 'compatible'):
                policy.hardware(path)


if __name__ == '__main__':
    unittest.main(verbosity=2)
