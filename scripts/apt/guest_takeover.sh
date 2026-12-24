# Sourced only by the disposable RC.2.2 migration guest.
cd /home/pi
target=wsprrypi
extra=
if grep -qw profile=core /proc/cmdline;then extra=--no-web;target=wsprrypi-core;fi
export extra
state(){ python3 /input/station_state_probe.py|grep -E '^(metadata|records|record_versions)'; }
bin=/usr/local/bin/wsprrypi
entry=/input/apt_enrollment.py
review(){
 python3 - <<'PY'
import sys
sys.path.insert(0,'/input')
import apt_enrollment as e
for p in (*e.PREDECESSOR,*e.COMPANIONS):
 if p.exists():print(p)
PY
}
manifest(){
python3 - "${files[@]}" > /root/manifest <<'PY'
import sys,hashlib,json,pathlib
print(json.dumps({f:hashlib.sha256(pathlib.Path(f).read_bytes()).hexdigest() for f in sys.argv[1:]}))
PY
chmod 600 /root/manifest
}
release=/input/release
if grep -qw seedrc /proc/cmdline;then
 cpu=aarch64
 if [[ $arch == armhf ]];then cpu=armv6;fi
 release=/input/wsprrypi-$cpu-$VERSION_CODENAME
 test ! -e "$bin"
 # Some extracted guest images lack package special mode bits.
 if [[ ! -u /usr/bin/sudo ]];then
  apt-get update >/run/stock
  apt-get -y --reinstall install sudo
 fi
 echo 'pi ALL=(ALL) NOPASSWD: ALL' >/etc/sudoers.d/99-guest
 chmod 440 /etc/sudoers.d/99-guest
 runuser -u pi -- bash -eo pipefail -c 'rm -f ~/finished;curl -fsSL https://raw.githubusercontent.com/WsprryPi/WsprryPi/refs/heads/devel/scripts/install.sh | sudo env REPO_BRANCH=devel bash -s -- --binary-source release --release-tag v4.0.0-rc.2.2 $extra && touch ~/finished; test -f ~/finished'
 systemctl stop wsprrypi-maintenance wsprrypi
 if [[ -z $extra ]];then systemctl stop wsprrypi-web;fi
 test ! -e /root/initial-state
 mv /var/lib/wsprrypi/application-state /root/initial-state
 sed 's/Grid Square = EM18/Grid Square = EM19/' /input/station.ini >/root/station.ini
 chmod 600 /root/station.ini
 "$bin" --migrate-state --state-directory /var/lib/wsprrypi/application-state --ini-source /root/station.ini
 python3 /input/station_state_probe.py |grep -Fx CUSTOM
 echo PASS-populated
fi
"$bin" --check-state --state-directory /var/lib/wsprrypi/application-state
state >/run/before
mapfile -t files < <(review)
manifest
if enroll --web preserve --rp1 disabled --rp1-predecessor-manifest /root/manifest --channel testing >/run/reject 2>&1;then exit 1;fi
cat /run/reject
grep -Fq 'lacks the persistent driver takeover inhibit' /run/reject
test ! -e /var/lib/wsprrypi-apt/enrollment.json
echo PASS-direct-refusal
test -s "$release"
if [[ -z $extra ]];then systemctl start apache2;fi
runuser -u pi -- bash -eo pipefail -c 'rm -f ~/finished;curl -fsSL https://raw.githubusercontent.com/WsprryPi/WsprryPi/refs/heads/devel/scripts/install.sh | sudo env REPO_BRANCH=devel bash -s -- --binary-source release --release-tag v4.0.0-rc.2.3 $extra && touch ~/finished; test -f ~/finished'
systemctl stop wsprrypi-maintenance wsprrypi
if [[ -z $extra ]];then systemctl stop wsprrypi-web;fi
cmp "$bin" "$release"
"$bin" --check-state --state-directory /var/lib/wsprrypi/application-state
state |diff /run/before -
echo PASS-public-installer
mapfile -t files < <(review)
manifest
cp /input/new /run/snapshot
enroll --web preserve --rp1 disabled --rp1-predecessor-manifest /root/manifest --channel testing
refresh
# Satisfy unrelated dependencies separately before the protected joint unpack.
prerequisites=(dkms picotool)
# The protected first takeover accepts only the reviewed station and provider.
if [[ $arch == armhf ]];then prerequisites+=(gcc-aarch64-linux-gnu);fi
apt-get -y --no-install-recommends install "${prerequisites[@]}"
if grep -qw migratecut /proc/cmdline;then
 # A changed script file must prevent admission before any replacement.
 cp -p "$bin" /root/saved-executable
 printf 'unexpected' >> "$bin"
 if apt-get -y --no-install-recommends install "$target" >/run/rejected 2>&1;then exit 1;fi
 grep -F 'unrecognized installer file' /run/rejected || { tail -18 /run/rejected;exit 1; }
 test ! -e /usr/bin/wsprrypi
 cp -p /root/saved-executable "$bin"
 state |diff /run/before -
 echo PASS-migration-conflict
 if apt-get -y --no-install-recommends -o DPkg::Pre-Install-Pkgs::=/bin/false install "$target";then exit 1;fi
 test -s /var/lib/wsprrypi-apt/transaction.json
 test ! -e "$bin"
 test ! -e /usr/bin/wsprrypi
 state |diff /run/before -
 echo PASS-migration-custody
fi
apt-get -y --no-install-recommends install "$target" || {
 systemctl show wsprrypi-log -p FragmentPath -p UnitFileState -p ActiveState
 exit 1
}
systemctl show wsprrypi-log -p FragmentPath -p UnitFileState -p ActiveState
test -z "$(dpkg --audit)"
test ! -e "$bin"
test -e /var/lib/wsprrypi-apt/rp1-application-takeover.json
/usr/bin/wsprrypi --check-state --state-directory /var/lib/wsprrypi/application-state
state |diff /run/before -
dpkg-query -W wsprrypi-core
echo PASS-takeover
