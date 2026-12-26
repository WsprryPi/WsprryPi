#!/usr/bin/env python3
"""Offline installer rollback with the upgrade idle override."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]

HARNESS = r'''
set -euo pipefail
source "$SOURCE/scripts/install.sh"
ACTION=install
WSPR_EXE=wsprrypi
DRY_RUN=false
BINARY_SOURCE="$SELECTION"
BINARY_INSTALL_DIR="$FIXTURE/bin"
BINARY_STAGE="$FIXTURE/stage"
LOCAL_REPO_DIR="$FIXTURE/repo"
LOCAL_SYSTEMD_DIR="$SOURCE/systemd"
# Exercise the production override writer against the isolated unit directory.
eval "$(declare -f arm_upgrade_idle | sed '1s/arm_upgrade_idle/fixture_arm_upgrade_idle/')"
arm_upgrade_idle() { fixture_arm_upgrade_idle "$FIXTURE/upgrade-unit"; }
FGGLD= RESET= FGGRN= FGRED= MOVE_UP= CLEAR_LINE=
logD() { :; }
logI() { printf '%s\n' "$1" >>"$FIXTURE/messages"; }
logE() { printf '%s\n' "$1" >>"$FIXTURE/messages"; }
exec_command() {
    printf '%s\n' "$1" >>"$FIXTURE/messages"
    shift
    local args=() arg
    for arg in "$@"; do
        [[ -z "$arg" || "$arg" == debug ]] || args+=("$arg")
    done
    "${args[@]}"
}
install() {
    local destination="${@: -1}"
    if [[ "$1" == -d ]]; then
        [[ "$destination" == /usr/local/share/licenses/wsprrypi ]] || return 97
        command mkdir -p "$FIXTURE/licenses"
        return
    fi
    if [[ "$destination" == /usr/local/share/licenses/wsprrypi/BOTAN-LICENSE.txt ]]; then
        destination="$FIXTURE/licenses/BOTAN-LICENSE.txt"
    fi
    [[ "$destination" == "$FIXTURE/"* ]] || return 98
    command cp "${@: -2:1}" "$destination"
}
systemctl() {
    case "$1" in
        is-active) [[ "${!#}" == "$WSPR_SERVICE" && $(cat "$FIXTURE/active") == 1 ]];;
        stop) printf 0 >"$FIXTURE/active";;
        daemon-reload) return 0;;
        list-unit-files) printf 'wsprrypi.service enabled\n';;
        start)
            printf 1 >"$FIXTURE/active";;
        *) return 99;;
    esac
}
for step in capture_install_sem_ver remove_legacy_services remove_legacy_files_and_dirs \
    prepare_install_executable validate_application_state_executable manage_support_bundle_runtime manage_pico_usb_runtime \
    manage_application_state manage_maintenance_service manage_i2c manage_udp_logging \
    manage_web manage_apache validate_wsprrypi_runtime manage_sound \
    cleanup_files_in_directories complete_application_ownership flag_need_reboot; do
    eval "$step() { :; }"
done
manage_service() {
    # Inject the original installation failure after candidate preparation.
    return 17
}
finish_script() { printf '%s\n' "$1" >"$FIXTURE/finish-status"; }
if manage_wsprry_pi; then exit 91; else status=$?; fi
printf '%s\n' "$status" >"$FIXTURE/status"
# Repeated exit recovery must not replace/delete the restored executable.
rollback_executable
rollback_executable
printf '%s\n' "$BINARY_INSTALLED" >"$FIXTURE/binary-state"
'''


class Tests(unittest.TestCase):
    def test_failed_upgrade_restores_binary_without_restart(self):
        for backend in ('gpio', 'si5351', 'rp1-gpclk'):
            for selection in ('build', 'local', 'release'):
                with self.subTest(backend=backend, selection=selection), tempfile.TemporaryDirectory() as raw:
                    root = Path(raw)
                    for name in ('bin', 'stage', 'repo/executables', 'repo/docs/licenses/botan', 'upgrade-unit'):
                        (root/name).mkdir(parents=True)
                    notice = (ROOT/'docs/licenses/botan/BSD-2-Clause.txt').read_bytes()
                    (root/'repo/docs/licenses/botan/BSD-2-Clause.txt').write_bytes(notice)
                    old = b'older application without restoration markers'
                    new = b'WSPRRYPI_UPGRADE_IDLE'
                    (root/'bin/wsprrypi').write_bytes(old)
                    (root/'stage/wsprrypi').write_bytes(new)
                    (root/'repo/executables/wsprrypi').write_bytes(new)
                    config = (ROOT/'config/wsprrypi.ini').read_bytes().replace(
                        b'Transmit Backend = gpio', b'Transmit Backend = '+backend.encode())
                    if backend != 'rp1-gpclk':
                        config = config.replace(b'Transmit = False', b'Transmit = True').replace(
                            b'Enable on Boot = Never', b'Enable on Boot = Always')
                        self.assertIn(b'Transmit = True', config)
                        self.assertIn(b'Enable on Boot = Always', config)
                    (root/'wsprrypi.ini').write_bytes(config)
                    (root/'active').write_text('1')
                    result = subprocess.run(['bash', '-c', HARNESS], capture_output=True, text=True, timeout=30,
                        env={**os.environ, 'SOURCE': str(ROOT), 'FIXTURE': str(root),
                             'SELECTION': selection,
                             'PYTHONDONTWRITEBYTECODE': '1'})
                    self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                    self.assertEqual((root/'bin/wsprrypi').read_bytes(), old)
                    self.assertEqual((root/'licenses/BOTAN-LICENSE.txt').read_bytes(), notice)
                    self.assertEqual((root/'wsprrypi.ini').read_bytes(), config)
                    self.assertEqual((root/'status').read_text().strip(), '1')
                    self.assertEqual((root/'finish-status').read_text().strip(), '1')
                    self.assertEqual((root/'binary-state').read_text().strip(), 'false')
                    self.assertFalse(list((root/'bin').glob('*.previous.*')))
                    messages = (root/'messages').read_text()
                    self.assertIn('failed with status 17', messages)
                    self.assertEqual((root/'active').read_text(), '0')
                    self.assertIn('Automatic restart of the previous executable is withheld', messages)
                    self.assertNotIn('Restart wsprrypi', messages)
                    self.assertEqual((root/'upgrade-unit/90-wsprrypi-upgrade-idle.conf').read_bytes(),
                                     (ROOT/'systemd/upgrade-idle.conf').read_bytes())


if __name__ == '__main__':
    unittest.main()
