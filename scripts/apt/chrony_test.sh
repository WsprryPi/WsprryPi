#!/bin/bash
# SPDX-License-Identifier: MIT
# Only in a disposable, offline Debian container with scripts mounted at /src/scripts.
set -eu
test -f /.dockerenv && test ! -e /etc/rpi-issue || exit 1
test -f /src/scripts/station_bootstrap.py
export LC_ALL=C
for package in chrony systemd-timesyncd; do
    if dpkg-query -W -f='${Status}' "$package" 2>/dev/null | grep -q ' installed$'; then exit 1; fi
done
mkdir /tmp/pool
cd /tmp/pool
pkg(){
 mkdir -p "$1/DEBIAN"
 printf 'Package: %s\nVersion: %s\nArchitecture: all\nMaintainer: Test <test@example.org>\nDescription: fixture\n%b\n' "$1" "${3:-999}" "$2" > "$1/DEBIAN/control"
 dpkg-deb -b "$1" >/dev/null
}
pkg systemd-timesyncd 'Provides: time-daemon\nConflicts: time-daemon\nReplaces: time-daemon'
pkg chrony 'Provides: time-daemon\nConflicts: time-daemon\nReplaces: time-daemon'
case ${1:-fresh} in
    fresh) ;;
    upgrade)
        pkg fixture-core 'Depends: chrony | time-daemon' 998
        dpkg -i systemd-timesyncd.deb fixture-core.deb >/dev/null
        ;;
    *) exit 2 ;;
esac
pkg fixture-core 'Depends: chrony'
pkg unrelated ''
pkg unsafe 'Depends: chrony\nConflicts: unrelated'
dpkg -i systemd-timesyncd.deb unrelated.deb >/dev/null
dpkg-scanpackages . > Packages
echo 'deb [trusted=yes] file:/tmp/pool ./' > /tmp/fixture.list
python3 -B - <<'PY'
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, '/src/scripts')
import station_bootstrap as b

def installed(name):
    result = subprocess.run(['dpkg-query', '-W', '-f=${Status} ${Version}', name],
                            text=True, capture_output=True)
    return result.stdout if result.returncode == 0 else ''

options = ['-o', 'Dir::Etc::sourceparts=-', '-o', 'Dir::Etc::sourcelist=/tmp/fixture.list']
subprocess.check_call(['apt-get', *options, 'update'])
try:
    with b.station_install(options, 'unsafe=999'):
        raise AssertionError('Accepted unrelated removal')
except ValueError as error:
    assert 'Only replacement' in str(error)

# A site-owned Python hook using protocol 1 must still receive only filenames.
Path('/tmp/site.py').write_text("import sys\nassert all(line.startswith('/') for line in sys.stdin)\n")
options += ['-o', 'DPkg::Pre-Install-Pkgs::=/usr/bin/python3 /tmp/site.py']
with b.station_install(options, 'fixture-core=999') as cmd:
    assert '--no-remove' not in cmd
    subprocess.check_call([*cmd, '--download-only'])
    # Substitute a different request after simulation to exercise the actual hook.
    result = subprocess.run(cmd[:-1] + ['unsafe=999'], text=True, stderr=subprocess.PIPE)
    assert result.returncode and 'Only replacement' in result.stderr, result.stderr
    assert installed('systemd-timesyncd') == 'install ok installed 999'
    assert installed('unrelated') == 'install ok installed 999'
    assert not installed('chrony').startswith('install ok installed')
    subprocess.check_call(cmd)
with b.station_install(options, 'fixture-core=999') as cmd:
    assert '--no-remove' in cmd
assert not installed('systemd-timesyncd').startswith('install ok installed')
for package in ('chrony', 'unrelated', 'fixture-core'):
    assert installed(package) == 'install ok installed 999'
PY
