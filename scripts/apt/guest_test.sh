#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
[[ ${1:-} == --disposable-guest && -f /input/roles && -b /dev/vdb ]] || exit 2
[[ ${WSPRRYPI_DISABLE_HARDWARE_ACCESS:-} == 1 && $(id -u) == 0 ]] || exit 2
grep -qw systemd.unit=check.target /proc/cmdline || exit 2
[[ $(findmnt -n -o SOURCE --target /input) == /dev/vdb && $(cat /sys/block/vdb/ro) == 1 ]] || exit 2
trap 'echo FAILED-line-$LINENO' ERR
mount --bind /input/model /proc/device-tree/model
cd /var/tmp
. /etc/os-release
arch=$(dpkg --print-architecture)
echo "$VERSION_CODENAME $arch $(uname -r)"
echo '127.0.0.1 candidate.invalid objects.invalid' >>/etc/hosts
openssl req -newkey rsa:2048 -x509 -nodes -days 2 -keyout /run/key -out /run/cert -subj /CN=candidate.invalid -addext subjectAltName=DNS:candidate.invalid,DNS:objects.invalid 2>/dev/null
for host in candidate.invalid objects.invalid;do
 echo "Acquire::https::$host::CaInfo \"/run/cert\";" >> /etc/apt/apt.conf.d/99test
done
echo valid >/run/mode
if grep -qw fresh /proc/cmdline;then cp /input/new /run/snapshot;else cp /input/old /run/snapshot;fi
python3 /input/guest_endpoint.py >/run/hops &
server=$!
trap 'kill "$server" || true;cat /run/hops' EXIT
key=(/input/wsprrypi-archive*.deb)
fp=$(head -1 /input/roles)
enroll(){
 python3 /input/apt_enrollment.py enroll --repo https://candidate.invalid --key /input/test.gpg --fingerprint "$fp" --archive-keyring "$key" --archive-sha256 "$(cat /input/digest)" "$@"
}
src=/etc/apt/sources.list.d/wsprrypi.sources
refresh(){
 apt-get -o Dir::Etc::sourcelist="$src" -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=false -o Acquire::Retries=0 -o APT::Update::Error-Mode=any update
}
policy(){ apt-cache policy "$1" | awk '/Candidate:/{print $2}'; }
if grep -qw takeover /proc/cmdline;then source /input/guest_takeover.sh;exit 0;fi
test ! -e "$src"
test ! -e /var/lib/wsprrypi-controller-install
touch /var/lib/wsprrypi-controller-install
if enroll >/run/bad 2>&1;then exit 1;fi
grep 'station required' /run/bad
unlink /var/lib/wsprrypi-controller-install
test ! -e /usr/bin/wsprrypi
test ! -e /usr/share/keyrings/wsprrypi-archive-keyring.gpg
if enroll --archive-sha256 "$(printf '%064d' 0)" > /run/bad 2>&1;then exit 1;fi
grep 'archive digest mismatch' /run/bad
if enroll --fingerprint "$(printf '%040d' 0)" >/run/bad 2>&1;then exit 1;fi
grep 'fingerprint mismatch' /run/bad
test ! -e "$src"
test ! -e /usr/share/keyrings/wsprrypi-archive-keyring.gpg
if grep -qw profile=core /proc/cmdline;then enroll --rp1 disabled --web disabled;else enroll --rp1 disabled;fi
enroll
refresh
apt-cache policy station-demo insights-demo wsprrypi
test "$(policy station-demo)" = 1.0-1
test -z "$(policy wsprrypi)"
test ! -e /usr/bin/wsprrypi
echo PASS-stable
enroll --channel development --insights-channel testing
refresh
test "$(policy station-demo)" = 3.0~alpha.1-1
test "$(policy insights-demo)" = 2.0~rc.10-1
enroll --channel stable --insights-channel development
refresh
test "$(policy station-demo)" = 1.0-1
test "$(policy insights-demo)" = 3.0~alpha.1-1
echo PASS-development
enroll --channel testing
refresh
apt-cache policy station-demo insights-demo wsprrypi
test "$(policy station-demo)" = 2.0~rc.10-1
test "$(policy insights-demo)" = 3.0~alpha.1-1
echo PASS-testing
if grep -qw profile=trust /proc/cmdline;then source /input/guest_trust.sh;exit 0;fi
target=wsprrypi
if grep -qw profile=core /proc/cmdline;then target=wsprrypi-core;fi
apt-get -o Acquire::Retries=1 update >/run/stock 2>&1 || { tail -12 /run/stock;exit 1; }
old=$(policy wsprrypi-core)
if ! grep -qw fresh /proc/cmdline;then
test "$old" = "4.0.0~rc.2.2-1+$VERSION_CODENAME.local1797519900000000001"
# An old client must still obtain the exact authenticated pool objects.
if grep -qw combined /proc/cmdline;then cp /input/new /run/snapshot;else cp /input/provider /run/snapshot;fi
fi
cat >/etc/apt/apt.conf.d/99capture <<'HOOK'
DPkg::Pre-Install-Pkgs { "xargs -r -d '\n' sha256sum >>/run/fetched"; };
HOOK
sudo apt install -y "$target" >/run/install 2>&1 || { tail -18 /run/install;exit 1; }
dpkg-query -W wsprrypi-core rp1-gpclk-dkms picotool
echo PASS-install
dpkg-query -W -f='${Package} ${Version} ${Architecture} ${Status}\n' wsprrypi-core rp1-gpclk-dkms picotool
systemctl is-active wsprrypi wsprrypi-maintenance
if [[ $target == wsprrypi ]];then systemctl is-active wsprrypi-web;fi
if grep -qw fresh /proc/cmdline;then
 test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.3-1
 echo PASS-fresh
else
test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" = "$old"
test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.2-1
if grep -qw schedulecase /proc/cmdline;then source /input/guest_schedule.sh;exit 0;fi
hash=$(sha256sum /usr/bin/wsprrypi)
apt-get -y --reinstall install "$target=$old" "wsprrypi-core=$old" >/run/reinstall 2>&1 || { tail -15 /run/reinstall;exit 1; }
echo PASS-reinstall
refresh
if grep -qw servicepolicy /proc/cmdline;then source /input/guest_policy.sh;fi
upgrade(){
 apt-get -y --only-upgrade install "$@" >/run/upgrade 2>&1 || { tail -22 /run/upgrade;exit 1; }
 grep -E 'Unpacking |Setting up ' /run/upgrade |tail -10
}
if grep -qw combined /proc/cmdline;then
 # Stock sources were refreshed and used for the initial install. Restrict
 # this upgrade to the signed project repository to exclude OS churn.
 apt-get -o Dir::Etc::sourcelist="$src" -o Dir::Etc::sourceparts=- -y upgrade >/run/upgrade 2>&1 || { tail -25 /run/upgrade;exit 1; }
 grep -E 'Unpacking |Setting up ' /run/upgrade |tail -10
 test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.3-1
 echo PASS-combined
else
upgrade rp1-gpclk-dkms
test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.3-1
test "$hash" = "$(sha256sum /usr/bin/wsprrypi)"
echo PASS-provider
cp /input/new /run/snapshot
refresh
if grep -qw interrupt /proc/cmdline;then source /input/guest_recovery.sh;else upgrade "$target";fi
fi
fi
test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" = "4.0.0~rc.2.2-1+$VERSION_CODENAME.local1797528390145687994"
test -z "$(dpkg --audit)"
test -x /usr/bin/wsprrypi
/usr/bin/wsprrypi --backend simulated --version
dpkg-query -L wsprrypi-core |grep '/wsprrypi.service'
if [[ $target == wsprrypi-core ]];then test ! -e /usr/lib/systemd/system/wsprrypi-web.service;fi
test ! -d /var/lib/dkms/rp1-gpclk
python3 - "$target" <<'PYEND'
import json,sys,pathlib
P=pathlib.Path
hashes={x.split()[0] for x in P('/run/fetched').read_text().splitlines()}
for name in ('wsprrypi-core','rp1-gpclk-dkms','picotool') + (() if sys.argv[1]=='wsprrypi-core' else ('wsprrypi','wsprrypi-web')):
 import subprocess
 version=subprocess.check_output(['dpkg-query','-W','-f=${Version}',name],text=True)
 arch=subprocess.check_output(['dpkg-query','-W','-f=${Architecture}',name],text=True)
 f=P('/input/feed/snapshots')/P('/input/new').read_text().strip()/'inventory.json'
 expected={i['sha256'] for i in json.loads(f.read_text())['packages'] if i['file']==f'pool/{name}_{version}_{arch}.deb'}
 assert len(expected)==1 and expected<=hashes,(name,version,arch)
 print('PASS-bytes',name,version,arch,*expected)
PYEND
echo PASS-upgrade
cp /input/emergency /run/snapshot
refresh
cp /input/old /run/snapshot
refresh
test "$(policy wsprrypi-core)" = "$(dpkg-query -W -f='${Version}' wsprrypi-core)"
echo PASS-rollback
if grep -qw repair /proc/cmdline;then
 # An installed client missed the overlap. The repair packet is carried on
 # independent read-only bootstrap media, never obtained via the suspect feed.
 before=$(sha256sum "$src" /var/lib/wsprrypi-apt/enrollment.json /usr/bin/wsprrypi)
 records(){ python3 /input/station_state_probe.py |grep -E '^(metadata|records|record_versions)'; }
 records >/run/previous
 cp /input/retired /run/snapshot
 if refresh >/run/missed 2>&1;then exit 1;fi
 grep -Ei 'NO_PUBKEY|missing key|not bound|not available|no public key|not live|invalid signature|not valid' /run/missed
 (cd /input && sha256sum -c repair.sha256)
 dpkg -i /input/repair.deb
 refresh
 test "$before" = "$(sha256sum "$src" /var/lib/wsprrypi-apt/enrollment.json /usr/bin/wsprrypi)"
 records |cmp /run/previous -
 cp /input/rescue /run/snapshot
 refresh
 echo PASS-independent-repair
fi

if grep -qw servicepolicy /proc/cmdline;then
 test "$(systemctl is-active wsprrypi)" = inactive
 if [[ $target == wsprrypi ]];then
  test "$(systemctl is-enabled wsprrypi-web)" = masked
  test "$(systemctl is-active wsprrypi-web)" = inactive
 fi
 systemctl is-active wsprrypi-maintenance
 echo PASS-stopped-policy
fi
if grep -qw hooks /proc/cmdline;then
 # Replay distribution DKMS hooks only on the inactive synthetic station.
 # This does not install a new kernel or qualify an eligible RP1 module.
 abi=$(uname -r)
 before=$(sha256sum /usr/bin/wsprrypi /var/lib/wsprrypi-apt/enrollment.json)
 for hook in /etc/kernel/postinst.d/dkms /etc/kernel/header_postinst.d/dkms;do
  test -x "$hook"
  "$hook" "$abi"
  test ! -d /var/lib/dkms/rp1-gpclk
  /usr/sbin/dkms status >/run/dkms-status
  if grep -i rp1 /run/dkms-status;then exit 1;fi
  if grep -i rp1 /proc/modules;then exit 1;fi
  test -z "$(find /lib/modules -name '*rp1*gpclk*.ko*' -print -quit)"
  test "$before" = "$(sha256sum /usr/bin/wsprrypi /var/lib/wsprrypi-apt/enrollment.json)"
  echo PASS-hook "$hook" "$abi"
 done
fi
if grep -qw workerchecks /proc/cmdline;then
 # Import the actual installed worker before the tests add their own paths.
 python3 -IB - <<'WORKER'
from pathlib import Path
import sys, unittest
sys.path[:0] = ['/usr/lib/wsprrypi', '/input']
import runtime_reconcile, apt_enrollment
assert Path(runtime_reconcile.__file__) == Path('/usr/lib/wsprrypi/runtime_reconcile.py')
assert Path(apt_enrollment.__file__).read_bytes() == Path('/usr/local/lib/wsprrypi-apt/enrollment.py').read_bytes()
import apt_retry_test, apt_reboot_test
suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m)
                           for m in (apt_retry_test, apt_reboot_test))
if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
    sys.exit(1)
WORKER
 echo PASS-installed-worker
fi
