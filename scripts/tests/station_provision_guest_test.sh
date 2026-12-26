#!/bin/bash
# SPDX-License-Identifier: MIT
# Destructive test inside a dedicated disconnected QEMU guest only.
set -euo pipefail
[[ $EUID == 0 && ${1:-} == --disposable-guest && -r /input/apt_enrollment.py ]]
[[ $(cat /proc/1/comm) == systemd && $(ls /sys/class/net) == lo ]]
grep -qw 'systemd.unit=check.target' /proc/cmdline
grep -q 'root=/dev/vda ' /proc/cmdline
[[ ! -e /dev/gpiomem && ! -e /dev/i2c-1 ]]
grep -aq 'linux,dummy-virt' /sys/firmware/devicetree/base/compatible
[[ $(findmnt -no SOURCE /input) == /dev/vdb ]]
export DEBIAN_FRONTEND=noninteractive LC_ALL=C WSPRRYPI_DISABLE_HARDWARE_ACCESS=1
scenario=${2:?expected a scenario}
case "$scenario" in
    live|mask|upgrade|dev-full|insights-alone|insights-on|insights-off) web=enabled; target=wsprrypi ;;
    offline|deny|retry|dev-core) web=disabled; target=wsprrypi-core ;;
    *) exit 2 ;;
esac
. /etc/os-release
[[ $VERSION_CODENAME == "$3" && $(dpkg --print-architecture) == "$4" ]]
if [[ $scenario != offline ]] || grep -qw round=1 /proc/cmdline; then
    [[ ! -e /usr/bin/wsprrypi && ! -e /var/lib/wsprrypi-apt && ! -e /usr/sbin/policy-rc.d ]]
fi
systemctl set-environment WSPRRYPI_DISABLE_HARDWARE_ACCESS=1
echo GUEST $(cat /proc/1/comm) $(dpkg --print-architecture)
echo "PLATFORM $PRETTY_NAME $(uname -r) $(getconf LONG_BIT)"
mkdir /run/pi
printf 'Raspberry Pi 4 Model B Rev 1.1\0' >/run/pi/model
printf '00000000aabbccdd\0' >/run/pi/serial-number
printf "raspberrypi,4-model-b\0brcm,bcm2711\0" >/run/pi/compatible
mount --bind /run/pi /sys/firmware/devicetree/base
cat /proc/device-tree/model;echo
check_independent(){
 dpkg-query -W -f='${Package} ${db:Status-Status}\n' >/run/package-states
 if grep '^rp1-gpclk-dkms ' /run/package-states | grep -vx 'rp1-gpclk-dkms not-installed';then exit 1;fi
 test ! -e /usr/lib/wsprrypi/runtime_reconcile.py
 test ! -e /etc/systemd/system/wsprrypi.service.d/92-rp1-reconcile.conf
 test ! -e /run/route-requested
}
# Type=simple becomes active before the local control socket is accepting requests.
check_idle(){
 local attempt value
 for attempt in {1..30};do
  systemctl is-active --quiet wsprrypi
  if value=$(wsprrypi --route-observation 2>/run/observation-error);then
   echo "$value"
   python3 -c 'import json,sys; assert json.load(sys.stdin)["transmit"] is False' <<<"$value"
   return
  fi
  grep -qx "Local backend is unavailable" /run/observation-error || { cat /run/observation-error;return 1; }
  sleep 1
 done
 cat /run/observation-error
 return 1
}
if [[ $scenario == deny || $scenario == live ]];then
 printf 'Raspberry Pi 5 Model B Rev 1.0\0' >/run/pi/model
 printf 'raspberrypi,5-model-b\0brcm,bcm2712\0' >/run/pi/compatible
fi
if [[ $scenario == offline ]] && grep -q 'round=2' /proc/cmdline;then
 test "$(cat /root/boot1)" != "$(cat /proc/sys/kernel/random/boot_id)"
 cat /proc/sys/kernel/random/boot_id > /root/boot2
 rec=/var/lib/wsprrypi/hardware-setup.json
 systemctl is-enabled wsprrypi
 grep pending "$rec"
 rm /usr/sbin/policy-rc.d
 mv /etc/modprobe.d/alsa-blacklist.conf /root/sound
 ln -s /root/sound /etc/modprobe.d/alsa-blacklist.conf
 if systemctl start wsprrypi;then exit 1;fi
 systemctl stop wsprrypi
 grep pending "$rec"
 grep dtparam /boot/firmware/config.txt
 rm /etc/modprobe.d/alsa-blacklist.conf
 mv /root/sound /etc/modprobe.d/alsa-blacklist.conf
 systemctl start wsprrypi
 check_idle
 grep complete "$rec"
 grep -qx 'blacklist snd_bcm2835' /etc/modprobe.d/alsa-blacklist.conf
 grep -qx wsprrypi-core /run/reboot-required.pkgs
 test "$(grep -c dtparam=i2c_arm=on /boot/firmware/config.txt)" = 1
 echo '# administrator override' >/etc/modprobe.d/alsa-blacklist.conf
 sha256sum "$rec" /etc/modprobe.d/alsa-blacklist.conf /boot/firmware/config.txt >/root/proof
 echo PASS-resume
 exit 0
fi
if [[ $scenario == offline ]] && grep -q 'round=3' /proc/cmdline;then
 test "$(cat /root/boot2)" != "$(cat /proc/sys/kernel/random/boot_id)"
 systemctl start wsprrypi
 systemctl is-active wsprrypi
 sha256sum -c /root/proof
 check_idle
 check_independent
 test -z "$(dpkg --audit)"
 echo PASS-final-boot
 exit 0
fi
if [[ $scenario == upgrade ]];then
 test ! -e /usr/sbin/rp1-route
 printf '#!/bin/sh\ntouch /run/route-requested\nexit 1\n' >/usr/sbin/rp1-route
 chmod 755 /usr/sbin/rp1-route
fi
mkdir -p /boot/firmware /etc/modprobe.d
printf '[all]\n# keep\n' >/boot/firmware/config.txt
echo '# custom' >/etc/modprobe.d/alsa-blacklist.conf
systemd-run --unit=foreign-error --wait /bin/false || :
systemctl is-failed foreign-error
boot=$(cat /proc/sys/kernel/random/boot_id)
if [[ $scenario == deny ]];then
 printf '#!/bin/sh\necho "$@" >>/run/policy.log\ncase "$1" in wsprrypi-maintenance*) exit 101;; esac\nexit 0\n' >/usr/sbin/policy-rc.d
 chmod 755 /usr/sbin/policy-rc.d
fi
echo unrelated >/run/reboot-required.pkgs
echo KEEP >/run/reboot-required
if [[ $scenario == offline ]];then
 printf '#!/bin/sh\nexit 101\n' >/usr/sbin/policy-rc.d
 chmod 755 /usr/sbin/policy-rc.d
fi
if [[ $scenario == mask ]];then
 systemctl mask wsprrypi.service
fi
if [[ $web == enabled ]];then
 mkdir -p /etc/apache2/sites-available /etc/apache2/sites-enabled
 echo '# admin site' >/etc/apache2/sites-available/custom.conf
 ln -s ../sites-available/custom.conf /etc/apache2/sites-enabled/custom.conf
fi
export GNUPGHOME=$(mktemp -d)
gpg --batch --passphrase '' --quick-gen-key 'Disposable guest <guest@example.invalid>' ed25519 sign 1d
fp=$(gpg --with-colons --list-keys|awk -F: '/^fpr/{print $10;exit}')
gpg --export >/run/key.gpg
mkdir /feed
python3 /input/apt_enrollment.py enroll --repo file:/feed --key /run/key.gpg --fingerprint "$fp" --web "$web"
feed(){
 cd /feed
 mkdir -p "$1";cp /input/"$1"/*.deb "$1/"
 cp /input/*.deb .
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
install_station(){ apt-get -y --no-install-recommends -o Acquire::Retries=0 install "$@"; }
fresh_snapshot(){
 local path
 for path in /etc/wsprrypi /var/lib/wsprrypi{,-apt,-maintenance,-controller-install} /usr/local/bin/wsprrypi /boot/firmware/config.txt /etc/modprobe.d/alsa-blacklist.conf /etc/systemd/system;do
  if [[ -e $path || -L $path ]];then
   find "$path" -printf '%p %m %u %g %l\n' -type f -exec sha256sum {} + | sort
  fi
 done
 systemctl list-units --all 'wsprrypi*' --no-legend --no-pager
 systemctl is-failed foreign-error
}
refuse(){
 fresh_snapshot >/run/pre-refusal
 if install_station "$target" >/tmp/err 2>&1;then echo 'unexpected success';exit 1;fi
 tail -9 /tmp/err
 grep -Ei "$1" /tmp/err
 test ! -e /usr/bin/wsprrypi
 test ! -e /var/lib/wsprrypi-apt/transaction.json
 fresh_snapshot >/run/post-refusal
 diff /run/pre-refusal /run/post-refusal
 echo PASS-refused "$1"
}
root=/var/lib/wsprrypi
aptroot=/var/lib/wsprrypi-apt
record=$root/hardware-setup.json
if [[ $scenario == insights-* ]];then
 source /input/station_insights_guest_test.sh
 exit 0
fi
if [[ $scenario == dev-* ]];then
 profile=${scenario#dev-}
 tool=(python3 -EsB /usr/local/lib/wsprrypi-apt/enrollment.py)
 names=(wsprrypi-core)
 if [[ $profile == full ]];then names+=(wsprrypi-web wsprrypi);fi
 holds(){ apt-mark showhold |sort; }
 developer(){ "${tool[@]}" "developer-$1" --profile "$profile" --version "$v" "${@:2}"; }
 fail(){
  if "$@" >/run/refusal 2>&1;then echo "unexpected success: $*";exit 1;fi
  cat /run/refusal
 }
 holds >/run/prior
 ! grep -Eq '^(bash|wsprrypi(-core|-web)?)$' /run/prior || exit 1
 apt-mark hold bash
 holds >/run/admin
 for variant in debug release;do
  feed "$variant"
  v=$(dpkg-deb -f /input/"$variant"/wsprrypi-core_*.deb Version)
  if [[ $variant == debug ]];then
   developer install
   diff /run/admin <(holds)
   test ! -e "$aptroot/developer-holds.json"
   test -s /usr/lib/debug/usr/bin/wsprrypi.debug
   previous=$v
   apt-mark hold wsprrypi-core
   developer hold
   if [[ $profile == full ]];then
    developer unhold
   else
    test ! -e "$aptroot/developer-holds.json"
   fi
   diff <(sort /run/admin <(echo wsprrypi-core)) <(holds)
  else
   dpkg --compare-versions "$v" gt "$previous"
   fail developer install
   grep -Ei 'held|hold' /run/refusal
   test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" = "$previous"
   apt-mark unhold wsprrypi-core
   developer install --hold
   test ! -e /usr/lib/debug/usr/bin/wsprrypi.debug
   test "$(stat -c%a "$aptroot/developer-holds.json")" = 600
   diff <(sort /run/admin <(printf '%s\n' "${names[@]}")) <(holds)
   developer unhold
   diff /run/admin <(holds)
   fail "${tool[@]}" developer-install --profile "$profile" --version "$previous"
   grep -q 'cannot downgrade' /run/refusal
   developer hold
   apt-mark unhold wsprrypi-core
   apt-mark hold wsprrypi-core
   fail developer unhold
   grep -q 'ownership changed' /run/refusal
   diff <(sort /run/admin <(printf '%s\n' "${names[@]}")) <(holds)
  fi
  for name in "${names[@]}";do
   test "$(dpkg-query -W -f='${Version}' "$name")" = "$v"
  done
  if [[ $profile == core ]];then
   ! dpkg-query -W wsprrypi-web || exit 1
  else
   systemctl is-active wsprrypi-web
   curl --retry 10 --retry-connrefused -fsS http://127.0.0.1/wsprrypi/version >/run/version.json
   python3 - "/input/$variant/manifest.json" <<'PYTHON'
import json, sys
from pathlib import Path
manifest = json.loads(Path(sys.argv[1]).read_text())
live = json.loads(Path('/run/version.json').read_text())
assert live['wspr_build_dirty'] == str(manifest['dirty']).lower()
assert live['wspr_commit'] == manifest['commit']
assert live['wspr_branch'] == manifest['branch']
print('PASS-identity', live['wspr_commit'], live['wspr_build_dirty'])
PYTHON
  fi
  systemctl is-active wsprrypi-maintenance
  check_idle
  test -z "$(dpkg --audit)"
  echo "PASS-$variant-$profile"
 done
 echo PASS-final-$scenario
 exit 0
fi
if [[ $scenario == upgrade ]];then
 feed old
 install_station "$target"
 systemctl is-active wsprrypi
 systemctl disable wsprrypi
 mkdir -p /etc/systemd/system/wsprrypi.service.d
 printf '[Service]\nEnvironment=KEEP_ADMIN_POLICY=1\n' >/etc/systemd/system/wsprrypi.service.d/95-admin.conf
 systemctl daemon-reload
 echo '# admin' >/etc/wsprrypi/operator.conf
 echo '# admin' >> /etc/wsprrypi/apache-network-policy.conf
 echo keep >/etc/modprobe.d/alsa-blacklist.conf
 sed -i 's/"web": "enabled"/"web": "disabled"/' "$aptroot/enrollment.json"
 grep -q '"web": "disabled"' "$aptroot/enrollment.json"
 systemctl is-active wsprrypi-web
 feed new
 snapshot(){
  sha256sum /etc/wsprrypi/* /etc/systemd/system/wsprrypi.service.d/*.conf /usr/bin/wsprrypi /var/lib/wsprrypi/listeners.json /etc/modprobe.d/alsa-blacklist.conf
  systemctl show -p MainPID,ActiveState,UnitFileState wsprrypi wsprrypi-web wsprrypi-maintenance
 }
 snapshot >/run/before
 upgrade(){ install_station wsprrypi-core wsprrypi-web wsprrypi; }
 reject(){
  if upgrade >/tmp/error 2>&1;then echo unexpected-success;exit 1;fi
  tail -7 /tmp/error
  grep -E "$1" /tmp/error
  snapshot >/run/after
  diff /run/before /run/after
  test ! -e "$aptroot/transaction.json"
  echo PASS-protected
 }
 printf '#!/bin/sh\nexit 101\n' >/usr/sbin/policy-rc.d
 chmod +x /usr/sbin/policy-rc.d
 reject 'policy prevents'
 rm /usr/sbin/policy-rc.d
 chmod 666 /etc/wsprrypi/operator.conf
 reject 'unsafe root-owned path'
 chmod 644 /etc/wsprrypi/operator.conf
 systemctl kill --kill-whom=main -s STOP wsprrypi-maintenance
 reject 'timed out|non-zero exit'
 systemctl kill --kill-whom=main -s CONT wsprrypi-maintenance
 wsprrypi --maintenance jobs
 upgrade
 snapshot >/run/after
 diff <(grep -vE 'MainPID|/usr/bin/wsprrypi' /run/before) <(grep -vE 'MainPID|/usr/bin/wsprrypi' /run/after)
 test "$(systemctl is-enabled wsprrypi)" = disabled
 systemctl is-active wsprrypi
 systemctl is-active wsprrypi-web
 systemctl is-active wsprrypi-maintenance
 test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" = "$(dpkg-deb -f /input/new/wsprrypi-core_*.deb Version)"
 curl -fsS --retry 10 --retry-connrefused http://127.0.0.1/wsprrypi/version >/dev/null
 check_idle
 systemctl is-failed foreign-error
 test ! -e "$aptroot/transaction.json"
 test ! -e "$aptroot/handback"
 test -z "$(dpkg --audit)"
 check_independent
 echo PASS-final-upgrade
 exit 0
fi
if [[ $scenario == retry ]];then
 feed new
 touch /var/lib/wsprrypi-controller-install
 refuse 'controller station'
 rm /var/lib/wsprrypi-controller-install
 touch /usr/local/bin/wsprrypi
 refuse 'script installation'
 rm /usr/local/bin/wsprrypi
 mkdir -p /etc/wsprrypi
 echo foreign >/etc/wsprrypi/apache-proxy.conf
 refuse 'ownership review'
 grep -qx foreign /etc/wsprrypi/apache-proxy.conf
 rm /etc/wsprrypi/apache-proxy.conf
 chmod 666 $aptroot/enrollment.json
 refuse 'unsafe file'
 chmod 600 $aptroot/enrollment.json
 mkdir -m700 /var/lib/wsprrypi-maintenance
 echo '{"schema":"recovery-jobs/1","role":"pi","active":"busy"}' >/var/lib/wsprrypi-maintenance/jobs.json
 refuse 'unfinished maintenance'
 rm /var/lib/wsprrypi-maintenance/jobs.json
 rmdir /var/lib/wsprrypi-maintenance
 useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /bin/false wsprrylog
 if install_station "$target" >/tmp/err 2>&1;then exit 1;fi
 tail -20 /tmp/err
 grep 'unrecognized logging account' /tmp/err
 test "$(stat -c%a $aptroot/transaction.json)" = 600
 ! systemctl is-active --quiet wsprrypi || exit 1
 usermod -s /usr/sbin/nologin wsprrylog
 dpkg --configure -a
 echo PASS-retry
elif [[ $scenario == offline ]];then
 feed new
 unshare -m bash -ec 'mount -t tmpfs tmpfs /run/systemd; export SYSTEMD_OFFLINE=1;apt-get -y --no-install-recommends install wsprrypi-core'
 grep pending "$record"
 test "$(systemctl is-active wsprrypi)" != active
 test "$(cat /etc/modprobe.d/alsa-blacklist.conf)" = '# custom'
 echo "$boot" >/root/boot1
 echo PASS-deferred
 exit 0
else
 feed new
 install_station "$target"
fi
sleep 4
systemctl is-failed foreign-error
grep complete "$record"
test "$(stat -c%a "$record")" = 600
test "$(grep -c dtparam=i2c_arm=on /boot/firmware/config.txt)" = 1
if [[ $scenario == deny || $scenario == live ]];then
 test "$(cat /etc/modprobe.d/alsa-blacklist.conf)" = '# custom'
else
 grep -qx 'blacklist snd_bcm2835' /etc/modprobe.d/alsa-blacklist.conf
fi
grep '# custom' /etc/modprobe.d/alsa-blacklist.conf
grep -qx KEEP /run/reboot-required
grep -qx unrelated /run/reboot-required.pkgs
test "$(grep -c wsprrypi-core /run/reboot-required.pkgs)" = 1
test "$boot" = "$(cat /proc/sys/kernel/random/boot_id)"
test ! -e "$aptroot/transaction.json"
test ! -e "$aptroot/handback"
test -z "$(dpkg --audit)"
check_independent
if [[ $scenario == deny ]];then
 test "$(systemctl is-active wsprrypi-maintenance)" = inactive
else
 systemctl is-active wsprrypi-maintenance
 wsprrypi --maintenance jobs
fi
if [[ $scenario == mask ]];then
 test "$(systemctl is-enabled wsprrypi)" = masked
 test "$(systemctl is-active wsprrypi)" = inactive
 test "$(systemctl is-active wsprrypi-web)" = inactive
else
 systemctl is-active wsprrypi
 check_idle
fi
if [[ $web == enabled ]];then
 grep -qx '# admin site' /etc/apache2/sites-enabled/custom.conf
 apache2ctl configtest
 if [[ $scenario != mask ]];then
  systemctl is-active wsprrypi-web
  curl -fsS http://127.0.0.1/wsprrypi/version |head -c160
 fi
fi
if [[ $scenario == live ]];then
 # The browser returns the proxy's ETag verbatim in If-Match. Exercise the
 # station LocationMatch and an unfiltered static control with the same file.
 (
  cd /usr/share/wsprrypi/web
  probe=$(mktemp revision-XXXXXX.txt)
  trap 'rm -f "$probe" "api/$probe"' EXIT
  if [[ ! -d api ]];then
   mkdir api
   trap 'rm -f "$probe" "api/$probe"; rmdir api' EXIT
  fi
  printf '%4096s' revision >"$probe"
  chmod 644 "$probe"
  ln "$probe" "api/$probe"
  headers(){ curl -fsS -H "Accept-Encoding: $1" -D - -o /dev/null "http://127.0.0.1/wsprrypi/$2"; }
  headers gzip "$probe" |grep -qi '^Content-Encoding: gzip'
  tag=$(headers identity "api/$probe" |grep -i '^ETag:')
  test -n "$tag"
  test "$tag" = "$(headers gzip "api/$probe" |grep -i '^ETag:')"
 )
 # Inert packages test ownership without a kernel driver or hardware.
 pids(){ systemctl show -p MainPID --value wsprrypi wsprrypi-web wsprrypi-maintenance; }
 before=$(pids)
 mkdir -p /run/driver/DEBIAN
 for revision in 1 2;do
  printf 'Package: rp1-gpclk-dkms\nArchitecture: all\nVersion: 99-%s\nMaintainer: Fixture <guest@example.invalid>\nDescription: inert package\n' "$revision" >/run/driver/DEBIAN/control
  dpkg-deb -b /run/driver /run/driver.deb
  install_station /run/driver.deb
  test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = "99-$revision"
  test "$(pids)" = "$before"
  test ! -e "$aptroot/transaction.json"
 done
 echo PASS-independent-driver
 install_station --reinstall wsprrypi-core wsprrypi-web wsprrypi
 test "$(pids)" = "$before"
 python3 -EsB /usr/local/lib/wsprrypi-apt/enrollment.py remove-station
 test ! -e /usr/bin/wsprrypi
 test "$(dpkg-query -W -f='${Status} ${Version}' rp1-gpclk-dkms)" = 'install ok installed 99-2'
 test ! -e "$aptroot/transaction.json"
 test -z "$(dpkg --audit)"
 echo PASS-independent-removal
fi
echo PASS-final-$scenario
