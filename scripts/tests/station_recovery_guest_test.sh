#!/bin/bash
# SPDX-License-Identifier: MIT
# Disposable systemd qualification guest only. No external network or radios.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive LC_ALL=C WSPRRYPI_DISABLE_HARDWARE_ACCESS=1
[[ $EUID == 0 && ${1:-} == --disposable-guest && $(ls /sys/class/net) == lo ]]
[[ $(cat /proc/1/comm) == systemd && $(findmnt -no SOURCE /input) == /dev/vdb ]]
grep -qw systemd.unit=check.target /proc/cmdline
grep -q 'root=/dev/vda ' /proc/cmdline
grep -aq 'linux,dummy-virt' /sys/firmware/devicetree/base/compatible
[[ ! -e /dev/gpiomem && ! -e /dev/i2c-1 ]]
if grep -qw round=2 /proc/cmdline;then
 grep -qw restart /proc/cmdline
 test -f /root/phase4-boot
 test "$(cat /root/phase4-boot)" != "$(cat /proc/sys/kernel/random/boot_id)"
 test -f /var/lib/wsprrypi-apt/transaction.json
else
 [[ ! -e /usr/bin/wsprrypi && ! -e /var/lib/wsprrypi-apt ]]
fi
trap 'echo FAILED-at-$LINENO' ERR
trap 'rc=$?;echo RESULT=$rc LINE=$LINENO;systemctl --failed --no-pager; journalctl --no-pager -b -u "wsprrypi*" -u "rp1-*" -u apache2 |tail -50;ls -la /var/lib/wsprrypi*' EXIT
systemctl set-environment WSPRRYPI_DISABLE_HARDWARE_ACCESS=1
[[ $(dpkg --print-architecture) == "$3" ]]
. /etc/os-release
[[ $VERSION_CODENAME == "$2" ]]
mkdir /run/pi
printf 'Raspberry Pi 4 Model B Rev 1.1\0' >/run/pi/model
printf '00000000aabbccdd\0' >/run/pi/serial-number
printf "raspberrypi,4-model-b\0brcm,bcm2711\0" >/run/pi/compatible
mount --bind /run/pi /sys/firmware/devicetree/base
cat /proc/device-tree/model;echo
web=enabled
target=wsprrypi
if grep -q 'profile=core' /proc/cmdline;then web=disabled;target=wsprrypi-core;fi
pkgs=(wsprrypi-core)
units=(wsprrypi-maintenance wsprrypi)
if [[ $web == enabled ]];then pkgs+=(wsprrypi-web wsprrypi);units+=(wsprrypi-web);fi
candidate_provider=$(dpkg-deb -f /input/rp1-gpclk-dkms_*.deb Version)
test "$candidate_provider" = 2.0.6-1
echo "11944bde8f91903333ea523368235c9a09dcffc84ea04e32d1b8659dbe059325  /input/rp1-gpclk-dkms_2.0.6-1_all.deb" | sha256sum -c -
check_provider(){
 test "$(dpkg-query -W -f='${Status} ${Version}' rp1-gpclk-dkms)" = "install ok installed $candidate_provider"
 test "$(python3 -I /usr/libexec/rp1-gpclk-dkms/package_preflight.py policy)" = inactive
 test ! -e /var/lib/rp1-gpclk-dkms/provider-installation.json
}
version=$(dpkg-deb -f /input/new/wsprrypi-core_*.deb Version)
upstream=${version%-*}
prior=$(dpkg-deb -f /input/old/wsprrypi-core_*.deb Version)
dpkg --compare-versions "$version" gt "$prior"
sha256sum /input/{old,new}/*.deb /input/*.deb
if grep -qw round=2 /proc/cmdline;then
 cp -R /root/fixture.d /run/systemd/system/wsprrypi.service.d
 systemctl daemon-reload
 for unit in "${units[@]}";do
  systemctl start "$unit" || true
  test "$(systemctl is-active "$unit")" = inactive
 done
 dpkg --configure -a
 test -z "$(dpkg --audit)"
 test ! -e /var/lib/wsprrypi-apt/transaction.json
 test ! -e /var/lib/wsprrypi-apt/handback
 for unit in "${units[@]}";do systemctl is-active "$unit";done
 test "$(systemctl is-enabled wsprrypi)" = disabled
 wsprrypi --route-observation |grep -F '"transmit":false'
 python3 /input/state |cmp /root/before-reboot -
 echo PASS-final-reboot
 exit 0
fi
export GNUPGHOME=$(mktemp -d)
gpg --batch --passphrase '' --quick-gen-key 'Disposable guest <guest@example.invalid>' ed25519 sign 1d
fp=$(gpg --with-colons --list-keys|awk -F: '/^fpr/{print $10;exit}')
gpg --export >/run/key.gpg
mkdir /feed
feed(){
 cd /feed
 mkdir -p "$1";cp /input/"$1"/*.deb "$1/"
 if [[ $1 == old ]] && grep -qw joint /proc/cmdline;then
  cp /input/picotool*.deb "$release" .
 else
  cp /input/*.deb .
 fi
 arch=$(dpkg --print-architecture)
 dir=dists/$VERSION_CODENAME
 f=main/binary-$arch/Packages
 mkdir -p "$dir/main/binary-$arch"
 dpkg-scanpackages . /dev/null >"$dir/$f"
 cd "$dir"
 printf 'Suite: %s\nCodename: %s\nArchitectures: %s\nComponents: main\nDate: %s\nSHA256:\n %s %s %s\n' "$VERSION_CODENAME" "$VERSION_CODENAME" "$arch" "$(date -Ru)" "$(sha256sum $f|cut -d' ' -f1)" "$(stat -c%s $f)" "$f" >Release
 gpg --batch --yes --clearsign -o InRelease Release
 cd /
 apt-get -o Dir::Etc::sourcelist=sources.list.d/wsprrypi.sources -o Dir::Etc::sourceparts=- --no-list-cleanup update
}
if grep -qw provider /proc/cmdline;then
 # This Pi 4 fixture has no selected provider, installation receipt or route.
 # Start from a released package with its own maintainer scripts.
 if [[ $web == disabled ]];then
  previous=1.1.5-1
 else
  previous=2.0.5-1
 fi
 provider=rp1-gpclk-dkms
 release=/input/providers/${provider}_${previous}_all.deb
 if [[ $previous == 2.0.5-1 ]];then
  echo "d086c95da5c785f4ceef0b732d2f27213b7a695bc0b51747848e73956fb600fd  $release" | sha256sum -c -
 fi
 sha256sum "$release"
 apt-get -y --no-install-recommends install "$release"
 python3 /input/apt_enrollment.py enroll --repo file:/feed --key /run/key.gpg --fingerprint "$fp" --web "$web" --rp1 disabled
 feed new
 if [[ $previous == 1.* ]];then
  sha256sum /var/lib/dpkg/status /var/lib/wsprrypi-apt/enrollment.json >/run/before
  if apt-get -y --no-install-recommends install "$provider" >/run/refused 2>&1;then exit 1;fi
  grep -F 'remove RP1 1.x through its original owner first' /run/refused
  sha256sum -c /run/before
  test ! -e /var/lib/wsprrypi-apt/transaction.json
  echo PASS-final-refuse-1x
  exit 0
 fi
 apt-get -y --no-install-recommends install "$provider"
 test "$(dpkg-query -W -f='${Version}' "$provider")" = "$candidate_provider"
 test ! -e /var/lib/rp1-gpclk-dkms/provider-installation.json
 test ! -e /var/lib/wsprrypi-apt/transaction.json
 test -z "$(dpkg --audit)"
 check_provider
 echo PASS-final-passive-upgrade
 exit 0
fi
if grep -qw takeover /proc/cmdline;then
# Install dependencies with no application or enrollment.
apt-get -y --no-install-recommends install /input/*.deb
apt-get -y --no-install-recommends satisfy "$(dpkg-deb -f /input/old/wsprrypi-core*.deb Depends)"
mkdir /tmp/previous
for file in /input/old/*.deb;do dpkg-deb -x "$file" /tmp/previous;done
bin=/usr/local/bin/wsprrypi
lib=/usr/local/lib/wsprrypi
previous=/tmp/previous/usr/bin/wsprrypi
if grep -qw published /proc/cmdline;then
 (cd /input && sha256sum -c RC.sha256)
 previous=/input/rc-binary
fi
install -D -m755 "$previous" "$bin"
mkdir -p "$lib"
cp /input/{runtime_reconcile,route_application,rp1_gpclk_dkms_install,rp1_qualification}.py "$lib/"
mkdir -p /etc/systemd/system/wsprrypi.service.d
cp /input/92-rp1-reconcile.conf /etc/systemd/system/wsprrypi.service.d/
files=("$bin" "$lib/runtime_reconcile.py" "$lib/route_application.py" /etc/systemd/system/wsprrypi.service.d/92-rp1-reconcile.conf)
if grep -qw paired /proc/cmdline;then
 (
  source /input/install.sh
  init_colors
  DRY_RUN=false
  render(){
   install_systemd_service_unit "/input/$1.service" "/etc/systemd/system/$2.service" "/run/systemd/system/$2.service" "$2.service" guest "$2" "/usr/local/bin/wsprrypi $3" "$2" /dev/null
  }
  flags="-J --state-directory /var/lib/wsprrypi/application-state"
  if [[ $web == disabled ]];then flags+=" --no-web";fi
  render generic wsprrypi "$flags"
  render maintenance wsprrypi-maintenance "--maintenance-worker --role pi"
  render browser wsprrypi-web "--web-service"
 )
 for name in wsprrypi-maintenance wsprrypi-web wsprrypi;do
  file=/etc/systemd/system/$name.service
  files+=("$file")
 done
else
 if [[ $web == disabled ]];then
  file=/etc/systemd/system/wsprrypi-web.service
  sed 's|/usr/bin/wsprrypi|/usr/local/bin/wsprrypi|g' /tmp/previous/usr/lib/systemd/system/wsprrypi-web.service > "$file"
  files+=("$file")
 fi
 for u in "${units[@]}";do
  file=/etc/systemd/system/$u.service
  sed 's|/usr/bin/wsprrypi|/usr/local/bin/wsprrypi|g' "/tmp/previous/usr/lib/systemd/system/$u.service" > "$file"
  if [[ $u == wsprrypi && $web == enabled ]];then sed -i 's/ --no-web$//' "$file";fi
  files+=("$file")
 done
fi
systemctl daemon-reload
systemctl enable wsprrypi
mkdir -m700 /var/lib/wsprrypi
sed 's/Grid Square = EM18/Grid Square = EM19/' /input/station.ini >/root/station.ini
chmod 600 /root/station.ini
"$bin" --migrate-state --state-directory /var/lib/wsprrypi/application-state --ini-source /root/station.ini
pair_check(){
 if grep -qw paired /proc/cmdline;then
  if [[ $1 == seed ]];then
   (umask 077;head -c32 /dev/urandom >/run/guest-peer)
   cp /var/lib/wsprrypi/application-state/authority.json /run/initial-authority
  fi
  cmp /run/initial-authority /var/lib/wsprrypi/application-state/authority.json
  python3 /input/station_peer.py "$1"
  if [[ $arch == armhf ]];then
   test ! -e /var/lib/wsprrypi-history
   return
  fi
  python3 - "$1" "${2:-stopped}" <<'PY'
import hashlib, json, pathlib, sqlite3, sys
base = pathlib.Path('/var/lib/wsprrypi-history/history-receipts.sqlite3')
db = sqlite3.connect(f'file:{base}?mode=ro', uri=True)
if db.execute('pragma integrity_check').fetchone()!=('ok',) or not db.execute('select 1 from meta').fetchone():
    raise SystemExit('missing History metadata')
proof = pathlib.Path('/run/previous-history')
incarnation = (base.parent/'incarnation').read_text()
identity = json.loads(pathlib.Path('/run/initial-authority').read_text())['identity']
if db.execute('select pi,incarnation,fence from meta').fetchall()!=[(identity, incarnation, 0)]:
    raise SystemExit('History authority changed')
rows = list(db.iterdump())
def fingerprint(data):
    return hashlib.sha256(repr(data).encode()).hexdigest()
session, = db.execute('select process,clean,loss,uncertain from native_session').fetchall()
stable = [row for row in rows if not row.startswith(('INSERT INTO "native_session"', 'INSERT INTO "age_clock"'))]
saved = [base.stat().st_ino, fingerprint(stable), fingerprint(session[1:])]
if session[1] != 1:
    raise SystemExit('unclean History session')
if sys.argv[1]=='seed':
    proof.write_text(json.dumps([saved, fingerprint(rows), session[0]]))
elif sys.argv[2]=='reopened':
    previous, _, process = json.loads(proof.read_text())
    if previous != saved or process == session[0]:
        raise SystemExit('History failed to reopen cleanly')
    print('PASS-history-reopened')
elif json.loads(proof.read_text()) != [saved, fingerprint(rows), session[0]]:
    raise SystemExit('History changed')
PY
 fi
}
if grep -qw paired /proc/cmdline;then
 arch=$3
 observation=()
 if [[ $arch == arm64 ]];then
  observation=(--history-observation)
  # The script installer provisions this group before History binds its socket.
  groupadd --system wsprrylog
  useradd --system --gid wsprrylog --home-dir /nonexistent --shell /usr/sbin/nologin wsprrylog
  if grep -qw insights-on /proc/cmdline || grep -qw insights-off /proc/cmdline;then
   source /input/station_insights_guest_test.sh takeover-functions
   install_history_station
   scenario=insights-off
   if grep -qw insights-on /proc/cmdline;then scenario=insights-on;fi
  else
   groupadd --system wsprry-history-observe
   useradd -r -U -M -s /usr/sbin/nologin -G wsprry-history-observe wsprry-history-reader
   useradd -r -U -M -s /usr/sbin/nologin wsprry-history-forwarder
  fi
 fi
 systemd-run --unit=guest-history -p Group=www-data -p RuntimeDirectory=wsprrypi -p RuntimeDirectoryMode=0750 -p UMask=0077 \
  "$bin" -J --state-directory /var/lib/wsprrypi/application-state --backend simulated "${observation[@]}" --no-web
 for ((n=0;n<60;n++));do
  if [[ $arch == armhf || -S /run/wsprrypi-history-ingress/enrollment.sock ]] && "$bin" --route-observation >/run/rc-observation 2>/dev/null;then
   grep -q '"transmit":false' /run/rc-observation
   break
  fi
  systemctl is-active --quiet guest-history || { journalctl -u guest-history --no-pager;exit 1; }
  sleep 1
 done
 grep -q '"transmit":false' /run/rc-observation
 if [[ $arch == arm64 ]];then
  "$bin" history-enrollment initialize || { journalctl -b -u guest-history --no-pager;exit 1; }
  test -S /run/wsprrypi-observation/producer.sock
  echo PASS-history-initialized
 else
  echo PASS-standalone-armhf
 fi
 systemctl stop guest-history
 test "$(systemctl show --value -p Result guest-history || true)" != exit-code
fi
pair_check seed
if [[ ${scenario:-} == insights-* ]];then
 base=/etc/wsprry-history
 drop=/etc/systemd/system/wsprrypi.service.d/60-history-observation.conf
 id=$(python3 -c 'import sqlite3;print(sqlite3.connect("file:/var/lib/wsprrypi-history/history-receipts.sqlite3?mode=ro",uri=True).execute("select pi from meta").fetchone()[0])')
 seed_history /input/history_install.py
 if [[ $scenario == insights-off ]];then helper disable;fi
 legacy_snapshot(){
  for unit in wsprry-history-{reader,forwarder};do
   systemctl show -p ActiveState -p UnitFileState -p MainPID -p NRestarts "$unit"
  done
  find /etc/wsprry-history -type f ! -name backend-activation.json -exec sha256sum {} + |sort
  sha256sum /var/lib/wsprrypi-history/incarnation
 }
 legacy_snapshot >/run/legacy-before
 echo PASS-legacy-history
fi
python3 /input/state|grep -E '^(records|metadata|record_versions|CUSTOM)' >/run/prior-state
entry=/input/apt_enrollment.py
manifest(){
python3 - "${files[@]}" > /root/manifest <<'PY'
import sys,hashlib,json,pathlib
print(json.dumps({f:hashlib.sha256(pathlib.Path(f).read_bytes()).hexdigest() for f in sys.argv[1:]}))
PY
chmod 600 /root/manifest
}
enroll(){
 python3 "$entry" enroll --repo file:/feed --key /run/key.gpg --fingerprint "$fp" --web preserve --rp1 disabled --rp1-predecessor-manifest /root/manifest
}
manifest
if grep -qw published /proc/cmdline;then
 # The published RC predates the durable takeover inhibit. Prove that
 # direct enrollment fails without touching the release or its data.
 sha256sum "${files[@]}" >/run/prior-files
 if enroll >/run/direct 2>&1;then exit 1;fi
 grep -F 'lacks the persistent driver takeover inhibit' /run/direct
 sha256sum -c /run/prior-files
 test ! -e /var/lib/wsprrypi-apt/enrollment.json
 test ! -e /usr/bin/wsprrypi
 python3 /input/state|grep -E '^(records|metadata|record_versions|CUSTOM)' |cmp /run/prior-state -
 pair_check verify
 echo PASS-direct-refusal
 if ! grep -qw bridge /proc/cmdline;then echo PASS-final-refusal;exit 0;fi
 # Replace only script-owned software, leaving the original database in place.
 (cd /input/bridge && sha256sum -c SHA256SUMS)
 if grep -qw paired /proc/cmdline;then
  (
   source /input/install.sh
   init_colors
   IS_REPO=true
   LOCAL_REPO_DIR=/input
   LOCAL_SYSTEMD_DIR=/input/systemd
   WSPR_EXE=wsprrypi
   ACTION=install
   SUDO_USER=nobody
   DRY_RUN=false
   BINARY_SOURCE=local
   BINARY_PATH=/input/bridge/wsprrypi
   prepare_precompiled_executable
   validate_precompiled_runtime
   cmp "$BINARY_PATH" "$BINARY_STAGE/wsprrypi"
   manage_exe "$WSPR_EXE"
   cmp "$BINARY_PATH" "$BINARY_DESTINATION"
   cmp "$BINARY_PREVIOUS" /input/rc-binary
   manage_application_state
   finish_upgrade_idle
   cleanup_precompiled_executable
   echo "PASS-script-stage $BINARY_VERSION"
  )
  cmp "$bin" /input/bridge/wsprrypi
 else
  install -m755 /input/bridge/wsprrypi "$bin"
 fi
 cp /input/bridge/{runtime_reconcile,route_application,rp1_gpclk_dkms_install,rp1_qualification}.py "$lib/"
 cp /input/bridge/92-rp1-reconcile.conf /etc/systemd/system/wsprrypi.service.d/
 systemctl daemon-reload
 "$bin" --check-state --state-directory /var/lib/wsprrypi/application-state
 python3 /input/state|grep -E '^(records|metadata|record_versions|CUSTOM)' |cmp /run/prior-state -
 manifest
 if enroll >/run/stale 2>&1;then exit 1;fi
 grep -F 'enrollment coordinator differs' /run/stale
 test ! -e /var/lib/wsprrypi-apt/enrollment.json
 entry=/input/bridge/apt_enrollment.py
 pair_check verify
 echo PASS-intermediate
fi
enroll
cmp "$entry" /usr/local/lib/wsprrypi-apt/enrollment.py
cmp "$lib/runtime_reconcile.py" /usr/local/lib/wsprrypi-apt/rp1_coordinator.py
feed new
systemctl show wsprrypi-web -p UnitFileState -p DropInPaths -p ActiveState || true
cp -p "$file" /run/original
echo '# operator edit' >>"$file"
if apt-get -y --no-install-recommends install "$target" >/run/refused 2>&1;then exit 1;fi
grep -F 'unrecognized installer file' /run/refused || { tail -15 /run/refused; exit 1; }
test -x "$bin"
test ! -e /usr/bin/wsprrypi
cp -p /run/original "$file"
systemctl daemon-reload
if [[ ${scenario:-} == insights-* ]];then
 if apt-get -y --no-install-recommends -o DPkg::Pre-Install-Pkgs::=/bin/false install "$target";then exit 1;fi
 test -s /var/lib/wsprrypi-apt/transaction.json
 test ! -e "$bin"
 test ! -e /usr/bin/wsprrypi
 legacy_snapshot |cmp /run/legacy-before -
 echo PASS-takeover-held
fi
apt-get -y --no-install-recommends install "$target"
test ! -e "$bin"
test -e /var/lib/wsprrypi-apt/rp1-application-takeover.json
test -z "$(dpkg --audit)"
test "$(command -v wsprrypi)" = /usr/bin/wsprrypi
test "$(systemctl is-enabled wsprrypi)" = enabled
for u in "${units[@]}";do
 test "$(systemctl show --value -p FragmentPath "$u"|xargs realpath)" = "/usr/lib/systemd/system/$u.service"
 test "$(systemctl is-active "$u")" = inactive
done
python3 /input/state|grep -E '^(records|metadata|record_versions|CUSTOM)' |cmp /run/prior-state -
check_provider
pair_check verify
if grep -qw paired /proc/cmdline;then
 cmp /usr/local/etc/wsprrypi-listeners.json /var/lib/wsprrypi/listeners.json
 for pkg in "${pkgs[@]}";do
  test "$(dpkg-query -W -f='${Status} ${Version}' "$pkg")" = "install ok installed $version"
 done
 test "$(systemctl is-enabled wsprrypi)" = enabled
 test "$(stat -c %a /root/guest-client/client.key)" = 600
 # Verify the installed station in simulation, then restore the stopped state.
 mkdir -p /run/systemd/system/wsprrypi.service.d
 extra=
 if [[ $web == disabled ]];then extra=--no-web;fi
 if [[ ${scenario:-} == insights-* ]];then
  legacy_snapshot |cmp /run/legacy-before -
  python3 -EsB /usr/lib/wsprrypi/provision.py check
  systemctl show --value -p ExecStart wsprrypi >/run/installed-command
  grep -F 'argv[]=/usr/bin/wsprrypi ' /run/installed-command
  if [[ $scenario == insights-on ]];then
   grep -F -- '--history-observation' /run/installed-command
   grep '^ExecStart=/usr/bin/wsprrypi .*--history-observation' "$drop"
  else
   test ! -e "$drop"
   if grep -F -- '--history-observation' /run/installed-command;then exit 1;fi
  fi
 fi
 if [[ $arch == arm64 && ${scenario:-} != insights-off ]];then extra="--history-observation $extra";fi
 printf '[Service]\nExecStartPre=\nExecStartPost=\nExecStart=\nExecStart=/usr/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state --backend simulated %s\n' "$extra" >/run/systemd/system/wsprrypi.service.d/99-test.conf
 systemctl daemon-reload
 systemctl start "${units[@]}"
 # A running service may still be acquiring its local control lock.
 deadline=$((SECONDS+30))
 until wsprrypi --route-observation --scheduling-intent >/run/observed 2>/run/query-error;do
  test ! -s /run/observed
  case "$(cat /run/query-error)" in
   'Local backend is unavailable'|'{"error":"busy","ok":false}') ;;
   *) cat /run/query-error;exit 1 ;;
  esac
  systemctl is-active --quiet wsprrypi
  test "$(systemctl show --value -p NRestarts wsprrypi)" = 0
  test "$SECONDS" -lt "$deadline"
  echo "Waiting for local observation: $(cat /run/query-error)"
  sleep 1
 done
 python3 - <<'PY'
import json
state = json.load(open('/run/observed'))
if state['transmit'] is not False or state['effective'] is not False:
    raise SystemExit('unexpected scheduling intent')
PY
 for unit in "${units[@]}";do
  systemctl is-active --quiet "$unit"
  test "$(systemctl show --value -p NRestarts "$unit")" = 0
  test "$(readlink /proc/$(systemctl show --value -p MainPID "$unit")/exe)" = /usr/bin/wsprrypi
 done
 if [[ ${scenario:-} == insights-off ]];then
  test ! -e /run/wsprrypi-observation/producer.sock
 elif [[ $arch == arm64 ]];then
  test -S /run/wsprrypi-observation/producer.sock
  if [[ ${scenario:-} == insights-on ]];then history_head;deliver_history;fi
 fi
 systemctl stop "${units[@]}"
 if [[ ${scenario:-} == insights-off ]];then
  pair_check verify
  echo PASS-history-stopped
 else
  pair_check verify reopened
 fi
 echo PASS-migration-profile-"$web"
fi
/usr/bin/wsprrypi --check-state --state-directory /var/lib/wsprrypi/application-state
echo PASS-final-takeover
exit 0
fi
if grep -qw joint /proc/cmdline;then
 release=/input/providers/rp1-gpclk-dkms_2.0.4-1_all.deb
 sha256sum "$release"
 apt-get -y --no-install-recommends install "$release"
fi
python3 /input/apt_enrollment.py enroll --repo file:/feed --key /run/key.gpg --fingerprint "$fp" --web "$web" --rp1 auto
feed old
cmp /input/apt_enrollment.py /usr/local/lib/wsprrypi-apt/enrollment.py
apt-get -y --no-install-recommends -o Acquire::Retries=0 install "$target"
# ExecStartPost queues a separate oneshot. Do not move its state tree
# until it has finished inspecting the freshly installed station.
wait_reconcile(){
 local unit=wsprrypi-rp1-reconcile.service end=$((SECONDS+185)) jobs
 while (( SECONDS < end ));do
  jobs=$(systemctl list-jobs --no-legend --no-pager --plain)
  if [[ $jobs != *"$unit"* ]];then
   case $(systemctl show --value -p ActiveState "$unit") in
    failed) break ;;
    inactive)
     journalctl -b -u "$unit" --no-pager
     echo PASS-reconcile-idle
     return 0 ;;
   esac
  fi
  sleep 1
 done
 journalctl -b -u "$unit" --no-pager
 return 1
}
wait_reconcile
for u in "${units[@]}";do systemctl is-active "$u";systemctl show -p ExecStart "$u";done
systemctl stop "${units[@]}"
mv /var/lib/wsprrypi /var/lib/fresh
mv /var/lib/wsprrypi-maintenance /var/lib/first-maint
mkdir -m700 /var/lib/wsprrypi
sed 's/Grid Square = EM18/Grid Square = EM19/' /input/station.ini >/root/station.ini
chmod 600 /root/station.ini
wsprrypi --migrate-state --state-directory /var/lib/wsprrypi/application-state --ini-source /root/station.ini
python3 -EsB /usr/lib/wsprrypi/provision.py core
mkdir -p /run/systemd/system/wsprrypi.service.d
expected=false
if grep -qw scheduled /proc/cmdline;then expected=true;fi
extra=; if [[ $web == disabled && $expected == false ]];then extra=--no-web;fi
if grep -qw wal /proc/cmdline;then
 groupadd --system wsprry-history-observe
 useradd -r -U -M -s /usr/sbin/nologin -G wsprry-history-observe wsprry-history-reader
 useradd -r -U -M -s /usr/sbin/nologin wsprry-history-forwarder
 extra="--history-observation $extra"
fi
printf '[Service]\nExecStartPre=\nExecStartPost=\nExecStart=\nExecStart=/usr/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state --backend simulated %s\n' "$extra" >/run/systemd/system/wsprrypi.service.d/99-test.conf
systemctl disable wsprrypi
echo '# preserved' >/etc/wsprrypi/operator.conf
if [[ $web == enabled ]];then echo '# local policy' >> /etc/wsprrypi/apache-network-policy.conf;fi
systemctl daemon-reload
systemctl start "${units[@]}"
sleep 5
check(){
 for pkg in "${pkgs[@]}";do
  echo DPKG "$pkg" "$(dpkg-query -W -f='${Version}' "$pkg")"
  test "$(dpkg-query -W -f='${Status} ${Version}' "$pkg")" = "install ok installed $1"
 done
 for u in "${units[@]}";do
  systemctl is-active "$u"
  test "$(systemctl show --value -p NRestarts "$u")" = 0
  cmp /proc/$(systemctl show --value -p MainPID "$u")/exe /usr/bin/wsprrypi
 done
 test "$(systemctl is-enabled wsprrypi)" = disabled
 test -z "$(dpkg --audit)"
 test ! -e /var/lib/wsprrypi-apt/transaction.json
 test ! -e /var/lib/wsprrypi-apt/handback
 test ! -e /var/lib/rp1-gpclk-dkms/provider-installation.json
 if [[ $2 != before ]] || ! grep -qw joint /proc/cmdline;then check_provider;fi
 wsprrypi --route-observation --scheduling-intent |tee "/tmp/$2.json"
 grep -F '"effective":'$expected "/tmp/$2.json"
 grep -F '"transmit":'$expected "/tmp/$2.json"
 wsprrypi --maintenance jobs
 if [[ $web == enabled ]];then
  apache2ctl configtest
  curl -fsS --retry 15 --retry-delay 1 --retry-connrefused --max-time 25 http://127.0.0.1/wsprrypi/api/control/v1/host/readiness |grep '"state":"ready"'|cut -c1-110
  curl -fsS --retry 15 --retry-delay 1 --retry-connrefused --max-time 25 http://127.0.0.1/wsprrypi/config >/tmp/config
  grep -q EM19 /tmp/config
  # Use an external port in Host to detect Apache replacing it with the
  # internal socket listener. A foreign origin must still be denied.
  if [[ $1 == "$version" ]];then
   python3 - <<'PY'
import base64, os, socket
for origin, code in (('http://outside.invalid', 403), ('http://127.0.0.1:19519', 101)):
    with socket.create_connection(('127.0.0.1', 80), timeout=5) as connection:
        key = base64.b64encode(os.urandom(16)).decode()
        connection.sendall(('GET /wsprrypi/socket HTTP/1.1\r\nHost: 127.0.0.1:19519\r\n'
                            f'Origin: {origin}\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n'
                            f'Sec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {key}\r\n\r\n').encode())
        status = connection.makefile('rb').readline(512).split()
        if len(status) < 2 or status[1] != str(code).encode():
            raise SystemExit(f'unexpected WebSocket response for {origin}: {status}')
print('PASS-websocket-origins')
PY
  fi
  test "$(grep -c '^Alias ' /etc/wsprrypi/apache-proxy.conf)" = 1
 else
  test ! -e /usr/sbin/apache2
  test ! -e /usr/bin/php
  test ! -e /usr/share/wsprrypi/web
 fi
 python3 /input/state >"/tmp/$2"
 cat "/tmp/$2"
 grep -q CUSTOM "/tmp/$2"
}
if [[ $expected == true ]];then
 if [[ $web == disabled ]];then
  systemd-run --unit=seed-only -p User=www-data -p Group=www-data -p StateDirectory=wsprrypi-web -p StateDirectoryMode=0700 /usr/bin/wsprrypi --web-service
  sleep 4
 fi
tr '\000' ' ' </proc/$(systemctl show --value -p MainPID wsprrypi)/cmdline |grep -F -- '--backend simulated'
python3 - <<'PY'
import http.client,json
def req(method,path,data=None):
 c=http.client.HTTPConnection('127.0.0.1',31415,timeout=10)
 c.request(method,'/api/control/v1/host/'+path,None if data is None else json.dumps(data),headers)
 r=c.getresponse();d=r.read()
 assert r.status==200,r.status
 return r.headers,json.loads(d)
headers={'Origin':'http://127.0.0.1:31415','Content-Type':'application/json','X-WsprryPico-Request':'1'}
s,_=req('POST','management-session',{'contract':'Wsprry-Control/1','schema':'controller-browser-session'})
h,b=req('GET','config')
headers.update({'Cookie':s['Set-Cookie'].split(';')[0],'X-WsprryPi-CSRF':s['X-WsprryPi-CSRF'],'If-Match':h['ETag']})
_,d=req('POST','local-output/enable',{})
assert d['local_effective']
PY
wsprrypi --route-observation --scheduling-intent
 if [[ $web == disabled ]];then systemctl stop seed-only;fi
fi
if grep -qw wal /proc/cmdline;then wsprrypi history-enrollment initialize;fi
check "$prior" before
echo PASS-seed
feed new
if grep -qw joint /proc/cmdline;then
 test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.4-1
 if grep -qw driveronly /proc/cmdline;then
  pid=$(systemctl show --value -p MainPID wsprrypi)
  apt-get -y --no-install-recommends install rp1-gpclk-dkms
  test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = "$candidate_provider"
  check "$prior" driveronly
  cmp /tmp/before /tmp/driveronly
  test "$pid" = "$(systemctl show --value -p MainPID wsprrypi)"
  echo PASS-final-driver
  exit 0
 fi
 apt-get -y --no-install-recommends install "${pkgs[@]}" rp1-gpclk-dkms
 test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = "$candidate_provider"
 check "$version" joint
 if [[ $expected == false ]];then cmp /tmp/before /tmp/joint;fi
 pid=$(systemctl show --value -p MainPID wsprrypi)
 apt-get -y --no-install-recommends --reinstall install rp1-gpclk-dkms
 check "$version" driver
 cmp /tmp/joint /tmp/driver
 test "$pid" = "$(systemctl show --value -p MainPID wsprrypi)"
 apt-get -y --no-install-recommends --reinstall install "${pkgs[@]}" rp1-gpclk-dkms
 check "$version" both
 cmp /tmp/joint /tmp/both
 test "$pid" = "$(systemctl show --value -p MainPID wsprrypi)"
 echo PASS-final-joint
 exit 0
fi
# Fail the last pre-unpack hook after the real enrolled hook acquired custody.
if apt-get -y --no-install-recommends -o 'DPkg::Pre-Install-Pkgs::=/bin/false' install "${pkgs[@]}";then exit 1;fi
test -f /var/lib/wsprrypi-apt/transaction.json
test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" = "$prior"
for unit in "${units[@]}";do
 systemctl start "$unit" || true
 test "$(systemctl is-active "$unit")" = inactive
done
echo PASS-before-unpack
if grep -qw wal /proc/cmdline;then
 # In a stopped disposable fixture only, place the owner-created rows in
 # committed WAL frames. The immutable main file alone must lack those rows.
 python3 - <<'PY'
import hashlib, json, os, pathlib, sqlite3
os.umask(0o077)
paths = [next(pathlib.Path('/var/lib/wsprrypi/application-state').glob('generation-*/state.sqlite3')),
         pathlib.Path('/var/lib/wsprrypi-history/history-receipts.sqlite3')]
evidence = {}
keepers = []
for path,table in zip(paths, ['records','meta']):
    db = sqlite3.connect(f'file:{path}?mode=rw', uri=True)
    assert db.execute('pragma journal_mode').fetchone()==('wal',)
    saved = sqlite3.connect(':memory:')
    db.backup(saved)
    assert saved.execute(f'select count(*) from {table}').fetchone()[0] > 0
    db.execute('pragma wal_autocheckpoint=0')
    with db:
        db.execute(f'delete from {table}')
    assert db.execute('pragma wal_checkpoint(truncate)').fetchone()==(0,0,0)
    saved.backup(db)
    assert pathlib.Path(str(path)+'-wal').stat().st_size > 32
    raw = sqlite3.connect(f'file:{path}?immutable=1', uri=True)
    assert raw.execute(f'select count(*) from {table}').fetchone()==(0,)
    assert list(saved.iterdump()) == list(db.iterdump())
    evidence[str(path)] = [path.stat().st_ino,hashlib.sha256(repr(list(saved.iterdump())).encode()).hexdigest()]
    if table == 'meta':
        # A live producer appends new rows and advances its session clock.
        rows = saved.execute('select * from native_record order by position').fetchall()
        evidence[str(path)].extend([saved.execute('select * from meta').fetchone(),
                                    len(rows),hashlib.sha256(repr(rows).encode()).hexdigest()])
    keepers.append(db)
pathlib.Path('/root/wal.json').write_text(json.dumps(evidence))
os._exit(0)
PY
 echo PASS-wal-seed
fi
# Configure without invoking the archive hook again.
dpkg --configure -a
test -e /var/lib/wsprrypi-apt/transaction.json
# Stop the APT front end at actual dpkg boundaries. dpkg still receives
# its original control fd, hooks, archive bytes, and parent lock.
cat >/root/dpkg-step <<'WRAPPER'
#!/bin/bash
set -eu
case " $* " in
 *" --unpack "*)
    if [[ -f /run/one-core ]];then
        args=()
        for arg in "$@";do
            case "$arg" in
                *.deb) [[ $arg == *wsprrypi-core* ]] || continue;;
            esac
            args+=("$arg")
        done
        /usr/bin/dpkg "${args[@]}"
        exit 42
    fi
    /usr/bin/dpkg "$@"
    exit 43
    ;;
esac
exec /usr/bin/dpkg "$@"
WRAPPER
chmod 700 /root/dpkg-step
interrupted(){
 if apt-get -y --no-install-recommends -o Dir::Bin::dpkg=/root/dpkg-step install "${pkgs[@]}";then exit 1;fi
 test -f /var/lib/wsprrypi-apt/transaction.json
 test "$(dpkg-query -W -f='${db:Status-Status} ${Version}' wsprrypi-core)" = "unpacked $version"
 for unit in "${units[@]}";do
  systemctl start "$unit" || true
  test "$(systemctl is-active "$unit")" = inactive
 done
}
if [[ $web == enabled ]];then
 touch /run/one-core
 interrupted
 test "$(dpkg-query -W -f='${Version}' wsprrypi-web)" = "$prior"
 unlink /run/one-core
 echo PASS-between-unpacks
fi
interrupted
echo PASS-after-unpack
if grep -qw restart /proc/cmdline;then
 cat /proc/sys/kernel/random/boot_id >/root/phase4-boot
 cp -R /run/systemd/system/wsprrypi.service.d /root/fixture.d
 python3 /input/state >/root/before-reboot
 echo PASS-held
 exit 0
fi
# A validation failure must retain the compatible unpacked binary.
mkdir -p /etc/wsprrypi
ln -s /root/station.ini.sqlite-migrated /etc/wsprrypi/ambiguous
if dpkg --configure -a;then exit 1;fi
test -f /var/lib/wsprrypi-apt/transaction.json
test "$(systemctl is-active wsprrypi)" = inactive
verify_wal(){
 python3 - "$1" <<'PY'
import hashlib, json, pathlib, sqlite3, sys
for name,(inode,expected,*history) in json.loads(pathlib.Path('/root/wal.json').read_text()).items():
    db = sqlite3.connect(f'file:{name}?mode=ro', uri=True)
    assert db.execute('pragma integrity_check').fetchone()==('ok',)
    assert pathlib.Path(name).stat().st_ino == inode
    if sys.argv[1]=='offline' or not history:
        assert hashlib.sha256(repr(list(db.iterdump())).encode()).hexdigest()==expected,name
    if history:
        meta,count,digest=history
        assert list(db.execute('select * from meta').fetchone())==meta
        rows=db.execute('select * from native_record order by position limit ?', (count,)).fetchall()
        assert hashlib.sha256(repr(rows).encode()).hexdigest()==digest
PY
}
if grep -qw wal /proc/cmdline;then verify_wal offline;fi
unlink /etc/wsprrypi/ambiguous
if grep -qw admission /proc/cmdline;then
 # Simulate the administrator denying startup only after unpack.
 test ! -e /usr/sbin/policy-rc.d
 printf '%s\n' '#!/bin/sh' 'case "$1:$2" in wsprrypi.service:start|wsprrypi:start) exit 101;; esac' 'exit 0' >/usr/sbin/policy-rc.d
 chmod 755 /usr/sbin/policy-rc.d
 dpkg --configure -a || true
 test -s /var/lib/wsprrypi-apt/handback/transaction.json
 test ! -e /var/lib/wsprrypi-apt/transaction.json
 test "$(systemctl is-active wsprrypi)" = inactive
 test -z "$(dpkg --audit)"
 python3 /input/state >/run/admitted
 grep -q CUSTOM /run/admitted
 unlink /usr/sbin/policy-rc.d
 echo PASS-after-admission
fi
dpkg --configure -a
echo PASS-configure-retry
check "$version" upgraded
pid=$(systemctl show --value -p MainPID wsprrypi)
apt-get -y --no-install-recommends --reinstall install "${pkgs[@]}"
check "$version" identical
test "$pid" = "$(systemctl show --value -p MainPID wsprrypi)"
echo PASS-upgrade-reinstall
if grep -qw wal /proc/cmdline;then
 verify_wal running
 echo PASS-wal
 if ! grep -qw lifecycle /proc/cmdline;then echo PASS-final-wal;exit 0;fi
fi
if [[ $expected == true ]];then
 systemctl stop "${units[@]}"
 echo PASS-final-scheduled
 exit 0
fi
if grep -qw official /proc/cmdline;then
profile=core
if [[ $target == wsprrypi ]];then profile=full;fi
tool=(python3 -IB /usr/local/lib/wsprrypi-apt/enrollment.py)
if ! grep -qw unheld /proc/cmdline;then
apt-mark hold wsprrypi-core
test "$(dpkg-query -W -f='${db:Status-Want}' wsprrypi-core)" = hold
if ! apt-mark showhold |grep -qx wsprrypi-core;then echo STALE-APT-CACHE;fi
if "${tool[@]}" developer-return --profile "$profile" --version "${upstream}-2+${VERSION_CODENAME}" >/run/administrator 2>&1;then exit 1;fi
apt-mark -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= showhold |grep -x wsprrypi-core
grep -F "administrator hold" /run/administrator
test ! -e /var/lib/wsprrypi-apt/developer-holds.json
apt-mark -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= unhold wsprrypi-core
test "$(dpkg-query -W -f='${db:Status-Want}' wsprrypi-core)" = install
"${tool[@]}" developer-hold --profile "$profile" --version "$version"
if "${tool[@]}" developer-return --profile "$profile" --version "${upstream}-1+${VERSION_CODENAME}";then exit 1;fi
apt-mark -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= showhold |grep -x wsprrypi-core
fi
official=${upstream}-$(date +%s%N)+${VERSION_CODENAME}
if ! grep -qw unheld /proc/cmdline;then
if "${tool[@]}" developer-return --profile "$profile" --version "$official";then exit 1;fi
apt-mark -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= showhold |grep -x wsprrypi-core
fi
# Private resolver fixture only. No upstream version claim or publication.
mkdir /feed/official
for file in /input/new/*.deb;do
 tmp=$(mktemp -d)
 dpkg-deb -R "$file" "$tmp"
 pkg=$(dpkg-deb -f "$file" Package)
 sed -i "s/$version/$official/g" "$tmp/DEBIAN/control"
 dpkg-deb -Zgzip -z1 -b "$tmp" "/feed/official/$pkg.deb"
done
sleep 1
feed new
if grep -qw unheld /proc/cmdline;then
 apt-get -y --no-install-recommends --no-remove install "${pkgs[@]}"
 check "$official" superseded
 cmp /tmp/identical /tmp/superseded
 echo PASS-final-unheld
 exit 0
fi
# Exercise real native admission against a disposable copy. Never edit the original.
systemctl stop "${units[@]}"
state=/var/lib/wsprrypi/application-state
mv "$state" /root/original-state
cp -a /root/original-state "$state"
python3 - "$state"/generation-1/state.sqlite3 <<'PY'
import sqlite3, sys
with sqlite3.connect(sys.argv[1]) as db:
    assert db.execute("PRAGMA user_version").fetchone() == (1,)
    db.execute("PRAGMA user_version=2147483647")
PY
sha256sum /var/lib/dpkg/status "$state"/generation-1/state.sqlite3 /var/lib/wsprrypi-apt/developer-holds.json >/run/unchanged
if "${tool[@]}" developer-return --profile "$profile" --version "$official" >/run/incompatible 2>&1;then exit 1;fi
grep -q -- '--check-state' /run/incompatible || { tail -4 /run/incompatible;exit 1; }
sha256sum -c /run/unchanged
apt-mark -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= showhold |grep -x wsprrypi-core
mv "$state" /root/incompatible
mv /root/original-state "$state"
systemctl start "${units[@]}"
sleep 4
echo PASS-incompatible
"${tool[@]}" developer-return --profile "$profile" --version "$official"
test -z "$(apt-mark -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= showhold)"
check "$official" returned
sha256sum /feed/official/*.deb
echo PASS-official
fi
bash /input/station_lifecycle_guest_test.sh "$target"
echo PASS-final
