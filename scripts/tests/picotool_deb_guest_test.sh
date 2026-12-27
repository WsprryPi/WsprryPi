#!/bin/bash
# SPDX-License-Identifier: MIT
# Run only in a fresh, offline Docker guest. See station-package-build.md.
set -euo pipefail
[[ ${1:-} == --disposable-guest && -f /.dockerenv && $EUID == 0 && $(wc -l </proc/net/route) == 1 && ! -e /sys/class/net/eth0 ]]
[[ -d /out && -d /archives && -d /station && -n ${2:-} ]]
export DEBIAN_FRONTEND=noninteractive LC_ALL=C PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=/src/scripts:/src/debian
cd "$(mktemp -d)"
chmod 755 .
mkdir feed bad
python3 /src/scripts/build_picotool_deb.py /archives /out
cp /src/config/picotool-release.json reviewed.json
# Model the source receipt from the export alongside the authenticated archive.
mkdir export
cp /archives/*.tar.gz export/
python3 - <<'PYTHON'
import json
from precompiled_binary import host_target
p = json.load(open('reviewed.json'))
with open('export/build.json', 'w') as f:
    json.dump(dict(target='-'.join(host_target()), picotool_revision=p['picotool_revision'],
                   sdk_revision=p['sdk_revision']), f)
PYTHON
build=(python3 /src/scripts/build_picotool_deb.py export --inputs reviewed.json)
(umask 077; "${build[@]}" feed)
cmp /out/picotool_*.deb feed/*.deb
for field in target picotool_revision sdk_revision; do
    cp export/build.json original
    sed -i "s/\"${field}\": \"/\"${field}\": \"wrong/" export/build.json
    if "${build[@]}" refused >error 2>&1; then exit 1; fi
    grep -q 'Unexpected picotool build identity' error
    mv original export/build.json
done
"${build[@]}" update --revision 2
version=$(dpkg-deb -f feed/*.deb Version)
# shellcheck source=/dev/null
. /etc/os-release
upstream=$(python3 -c 'import json; print(json.load(open("/src/config/picotool-release.json"))["version"])')
[[ $version == "$upstream-1+wsprrypi${VERSION_ID}u1" ]]
[[ $(dpkg-deb -f feed/*.deb Architecture) == "$(dpkg --print-architecture)" ]]
for f in /archives/*.tar.gz; do head -c 32 "$f" > "bad/${f##*/}"; done
if python3 /src/scripts/build_picotool_deb.py bad rejected >error 2>&1; then exit 1; fi
grep -q 'archive size/SHA-256 mismatch' error
[[ -z $(ls -A rejected) ]]

echo "deb [trusted=yes] file:$PWD/feed ./" >/etc/apt/sources.list.d/tool.list
(cd feed && dpkg-scanpackages . /dev/null > Packages)
apt-get -o Dir::Etc::sourcelist=sources.list.d/tool.list -o Dir::Etc::sourceparts=- --no-list-cleanup update
tool_apt() { apt-get -y --no-install-recommends "$@"; }
verify() {
    [[ $(dpkg-query -W -f='${Version}' picotool) == "${1:-$version}" ]]
    [[ $(cat /usr/local/bin/picotool) == sentinel ]]
    python3 - <<'PY'
from pathlib import Path
import json
import picotool_install as t
import provision
from precompiled_binary import host_target

target = '-'.join(host_target())
record = t.policy_record(json.loads(Path('/src/config/picotool-release.json').read_text()), target)
exe = Path('/usr/bin/picotool')
for name, expected in record['files'].items():
    if name.endswith('.cmake'):  # SDK exports point at the source install layout.
        continue
    path = exe if name == 'picotool' else Path('/usr/share/doc/picotool' if name.startswith('licenses/')
                                               else '/usr/share/picotool') / name
    assert t.sha(path.read_bytes()) == expected['sha256']
t.validate_elf(exe, target)
provision.check_picotool()
PY
}
resolve() {
    tool_apt -s install "$@" >plan
    if grep -q '^Inst rp1-gpclk-dkms ' plan; then exit 1; fi
    grep -q '^Inst wsprrypi-core ' plan
    if [[ $profile == full ]]; then
        grep -q '^Inst wsprrypi-web ' plan
        grep -q '^Inst wsprrypi ' plan
    elif grep -Eq '^Inst (wsprrypi-web|apache2|php)' plan; then
        exit 1
    fi
}
fixture() {
    if [[ -f $1.deb ]]; then tool_apt install "./$1.deb"; return; fi
    dpkg-deb -R feed/*.deb "tool-$1"
    sed -i "s/^Version:.*/Version: $1/" "tool-$1/DEBIAN/control"
    dpkg-deb -Zgzip -z1 -b "tool-$1" "$1.deb"
    tool_apt install "./$1.deb"
}

mkdir -p /usr/local/bin
set -C
echo sentinel >/usr/local/bin/picotool
echo unmanaged >/usr/bin/picotool
set +C
if tool_apt install picotool >error 2>&1; then exit 1; fi
grep -q 'Refusing to overwrite an unmanaged' error
[[ $(cat /usr/bin/picotool) == unmanaged ]]
rm /usr/bin/picotool
dpkg-divert --local --add --rename /usr/bin/picotool
if tool_apt install picotool >error 2>&1; then exit 1; fi
grep -q 'Refusing a diverted' error
dpkg-divert --local --remove --rename /usr/bin/picotool
candidate=$2
for profile in core full; do
    station=(/station/wsprrypi-core_*"$candidate"*.deb)
    if [[ $profile == full ]]; then station=(/station/wsprrypi*_*"$candidate"*.deb); fi
    apt-get -s --install-recommends install "${station[@]}" >recommended
    grep '^Inst picotool ' recommended | grep -F "$version"
    resolve "${station[@]}"
    grep '^Inst picotool ' plan | grep -F "$version"
    tool_apt install picotool
    verify
    resolve "${station[@]}"
    if grep '^Inst picotool ' plan; then exit 1; fi
    tool_apt reinstall picotool
    verify
    tool_apt install ./update/*.deb
    verify "${version%u1}u2"
    resolve "${station[@]}"
    if grep '^Inst picotool ' plan; then exit 1; fi
    tool_apt purge picotool
    [[ ! -e /usr/bin/picotool ]]
    if [[ $VERSION_CODENAME == trixie ]]; then
        dpkg -i /old/picotool_2.1.1+dfsg-1_*.deb
    else
        fixture 2.2.0-1
    fi
    resolve "${station[@]}"
    grep '^Inst picotool ' plan | grep -F "$version"
    tool_apt --only-upgrade install picotool
    verify
    tool_apt purge picotool
    echo "PASS $profile"
done
# A compatible installed package must not be downgraded by the station.
fixture "$upstream-99"
resolve "${station[@]}"
if grep '^Inst picotool ' plan; then exit 1; fi
python3 -c 'import provision; provision.check_picotool()'
chmod o+w /usr/bin/picotool
if python3 -c 'import provision; provision.check_picotool()' >error 2>&1; then exit 1; fi
grep -q 'expected a package-owned picotool' error
chmod o-w /usr/bin/picotool
fixture 3.0.0-1
if tool_apt -s install "${station[@]}" >error 2>&1; then exit 1; fi
grep -E 'picotool \(<{1,2} 3~\)' error
[[ $(cat /usr/local/bin/picotool) == sentinel ]]
echo "PASS $VERSION_CODENAME $(dpkg --print-architecture)"
