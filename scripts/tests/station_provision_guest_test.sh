#!/bin/bash
# SPDX-License-Identifier: MIT
# Destructive test inside a dedicated disconnected QEMU guest only.
set -euo pipefail
[[ $EUID == 0 && ${1:-} == --disposable-guest && -d /input/new ]]
[[ $(cat /proc/1/comm) == systemd && $(ls /sys/class/net) == lo ]]
grep -qw 'systemd.unit=check.target' /proc/cmdline
grep -q 'root=/dev/vda ' /proc/cmdline
[[ ! -e /dev/gpiomem && ! -e /dev/i2c-1 ]]
grep -aq 'linux,dummy-virt' /sys/firmware/devicetree/base/compatible
[[ $(findmnt -no SOURCE /input) == /dev/vdb ]]
export DEBIAN_FRONTEND=noninteractive LC_ALL=C WSPRRYPI_DISABLE_HARDWARE_ACCESS=1
scenario=${2:?expected a scenario}
case "$scenario" in
    live|mask|upgrade|insights-on|insights-off|insights-alone) web=enabled; target=wsprrypi ;;
    offline|deny|retry) web=disabled; target=wsprrypi-core ;;
    *) exit 2 ;;
esac
# shellcheck source=/dev/null
. /etc/os-release
[[ $VERSION_CODENAME == "$3" && $(dpkg --print-architecture) == "$4" ]]
if [[ $scenario != offline ]] || grep -qw round=1 /proc/cmdline; then
    [[ ! -e /usr/bin/wsprrypi && ! -e /var/lib/wsprrypi-apt && ! -e /usr/sbin/policy-rc.d ]]
fi
systemctl set-environment WSPRRYPI_DISABLE_HARDWARE_ACCESS=1
echo GUEST "$(cat /proc/1/comm)" "$(dpkg --print-architecture)"
echo "PLATFORM $PRETTY_NAME $(uname -r) $(getconf LONG_BIT)"
mkdir /run/pi
printf 'Raspberry Pi 4 Model B Rev 1.1\0' >/run/pi/model
printf '00000000aabbccdd\0' >/run/pi/serial-number
printf "raspberrypi,4-model-b\0brcm,bcm2711\0" >/run/pi/compatible
mount --bind /run/pi /sys/firmware/devicetree/base
cat /proc/device-tree/model;echo
i2c_policy=/usr/lib/modules-load.d/wsprrypi-core.conf
check_i2c_policy(){
 test "$(cat "$i2c_policy")" = i2c-dev
 test "$(dpkg-query -S "$i2c_policy")" = "wsprrypi-core: $i2c_policy"
 # Minimal guest kernels may omit i2c-dev. Check the live interface when supplied.
 if [[ -d /sys/module/i2c_dev ]] || modinfo i2c-dev >/dev/null 2>&1; then
  test -d /sys/class/i2c-dev
 fi
}
check_independent(){
 dpkg-query -W -f='${Package} ${db:Status-Status}\n' >/run/package-states
 if [[ $scenario == upgrade ]];then
  test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.6-1
  test ! -e /var/lib/rp1-gpclk-dkms/provider-installation.json
 elif grep '^rp1-gpclk-dkms ' /run/package-states | grep -vx 'rp1-gpclk-dkms not-installed';then exit 1
 fi
 test ! -e /usr/lib/wsprrypi/runtime_reconcile.py
 test ! -e /etc/systemd/system/wsprrypi.service.d/92-rp1-reconcile.conf
 test ! -e /run/route-requested
}
# Type=simple becomes active before the local control socket is accepting requests.
check_idle(){
 local value
 for _ in {1..30};do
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
 check_i2c_policy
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
 check_i2c_policy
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
if [[ $scenario == live ]];then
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
 # shellcheck disable=SC2016 # Expand arguments inside the guest policy script.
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
GNUPGHOME=$(mktemp -d)
export GNUPGHOME
gpg --batch --passphrase '' --quick-gen-key 'Disposable guest <guest@example.invalid>' ed25519 sign 1d
fp=$(gpg --with-colons --list-keys|awk -F: '/^fpr/{print $10;exit}')
gpg --export >/run/key.gpg
mkdir /feed
source_file=/etc/apt/sources.list.d/wsprrypi.sources
key=/etc/apt/keyrings/wsprrypi.gpg
mkdir -p /run/ring/DEBIAN /run/ring/etc/apt/keyrings
printf 'Package: wsprrypi-archive-keyring\nArchitecture: all\nVersion: 2\nMaintainer: Fixture <guest@example.invalid>\nDescription: guest keyring\n' >/run/ring/DEBIAN/control
cp /run/key.gpg "/run/ring$key"
(cd /run/ring; md5sum "${key#/}" >DEBIAN/md5sums)
dpkg-deb -b /run/ring /run/ring.deb
dpkg -i /run/ring.deb
boot_station(){ (cd /input; python3 -B -c 'import station_bootstrap as b; b.PRODUCTION_REPO="file:/feed"; b.ARCHIVE_KEY=b.Path("/etc/apt/keyrings/wsprrypi.gpg"); b.main()'); }
if [[ $scenario == upgrade ]];then
 python3 /input/apt_enrollment.py enroll --repo file:/feed --key /run/key.gpg --fingerprint "$fp" --web "$web" --rp1 disabled
else
 printf 'Types: deb\nURIs: file:/feed\nSuites: %s\nComponents: main node\nArchitectures: %s\nSigned-By: /etc/apt/keyrings/wsprrypi.gpg\n' "$VERSION_CODENAME" "$4" >"$source_file"
fi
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
 components=main
 if [[ $1 != old ]];then
  components='main node'
  mkdir -p "node/binary-$arch"
  mv "$f" "node/binary-$arch/Packages"
  : >"$f"
 fi
 printf 'Suite: %s\nCodename: %s\nArchitectures: %s\nComponents: %s\nDate: %s\nSHA256:\n' "$VERSION_CODENAME" "$VERSION_CODENAME" "$arch" "$components" "$(date -Ru)" >Release
 for index in */binary-"$arch"/Packages;do
  printf ' %s %s %s\n' "$(sha256sum "$index"|cut -d' ' -f1)" "$(stat -c%s "$index")" "$index" >>Release
 done
 gpg --batch --yes --clearsign -o InRelease Release
 cd /
 apt-get -o Dir::Etc::sourcelist=sources.list.d/wsprrypi.sources -o Dir::Etc::sourceparts=- --no-list-cleanup update
}
install_station(){ apt-get -y --no-install-recommends -o Acquire::Retries=0 install "$@"; }
root=/var/lib/wsprrypi
aptroot=/var/lib/wsprrypi-apt
record=$root/hardware-setup.json
if [[ $scenario == insights-* ]];then
 # Container-derived virt guests can start with a private /run. systemd
 # needs mount propagation there to deliver credentials to service users.
 mount --make-shared /run
 systemd-run --wait --pipe -p User=nobody -p LoadCredential=probe:/etc/os-release \
  /bin/sh -c 'cmp /etc/os-release "$CREDENTIALS_DIRECTORY/probe"'
 # shellcheck source=/dev/null
 source /input/station_insights_guest_test.sh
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
 grep 'api/rp1-gpclk-route' /etc/wsprrypi/apache-proxy.conf
 feed new
 hook=/etc/apt/apt.conf.d/92wsprrypi-admission
 sha256sum "$hook" /etc/dpkg/dpkg.cfg.d/92wsprrypi-admission "$source_file" /usr/local/lib/wsprrypi-apt/enrollment.py >/run/old
 # Real upgrades on an unmodified legacy source must never enter admission.
 apt-get -y --no-remove upgrade
 systemctl is-active wsprrypi
 test ! -e "$aptroot/transaction.json"
 sha256sum -c /run/old
 apt-mark hold wsprrypi-core rp1-gpclk-dkms
 if boot_station >/run/err 2>&1;then exit 1;fi
 grep 'Review station package holds' /run/err
 sha256sum -c /run/old
 apt-mark unhold wsprrypi-core
 # A passive predecessor is allowed. A managed or interrupted owner must keep its client.
 receipt=/var/lib/rp1-gpclk-dkms/provider-installation.json
 mkdir -p "${receipt%/*}"
 test ! -e "$receipt" && test ! -L "$receipt"
 ln -s /run/missing-owner "$receipt"
 if boot_station >/run/err 2>&1;then exit 1;fi
 grep 'Managed RP1' /run/err
 sha256sum -c /run/old
 for deb in /input/new/wsprrypi*.deb;do
  control=$(mktemp -d)
  dpkg-deb -e "$deb" "$control"
  test -x "$control/preinst"
  if sh "$control/preinst" upgrade >/run/err 2>&1;then exit 1;fi
  grep -F "Cannot replace station packages with $receipt present" /run/err
 done
 unlink "$receipt"
 # Core can advance while the requested metapackage stays on the old scripts.
 pin=/etc/apt/preferences.d/station-test
 old=$(dpkg-query -W -f='${Version}' wsprrypi)
 new=$(dpkg-deb -f /input/new/wsprrypi-core_*.deb Version)
 printf 'Package: wsprrypi\nPin: version %s\nPin-Priority: -1\n' "$new" >"$pin"
 apt-cache policy wsprrypi | grep -F "Candidate: $old"
 apt-cache policy wsprrypi-core | grep -F "Candidate: $old"
 if boot_station >/run/err 2>&1;then exit 1;fi
 grep 'No hook-free station candidate' /run/err
 sed 's/^Components: main$/Components: main node/' "$source_file" >/run/review.sources
 apt-cache -o Dir::Etc::sourcelist=/run/review.sources -o Dir::Etc::sourceparts=- policy wsprrypi-core | grep -F "Candidate: $new"
 apt-cache policy wsprrypi-core | grep -F "Candidate: $old"
 sha256sum -c /run/old
 rm "$pin"
 cp -p "$hook" /run/original
 echo '// admin' >>"$hook"
 if boot_station >/run/err 2>&1;then exit 1;fi
 grep 'Review changed' /run/err
 cp -p /run/original "$hook"
 sha256sum -c /run/old
 signed=/feed/dists/$VERSION_CODENAME/InRelease
 cp -p "$signed" /run/signed
 sed -i 's/^Suite: /Suite: corrupted-/' "$signed"
 if boot_station >/run/err 2>&1;then exit 1;fi
 grep -Ei 'signature|BADSIG|verification' /run/err
 sha256sum -c /run/old
 cp -p /run/signed "$signed"
 apt-mark showauto | grep -x wsprrypi-core
 boot_station
 grep -Fx 'Components: main node' "$source_file"
 apt-mark showauto | grep -x wsprrypi-core
 apt-mark showhold | grep -x rp1-gpclk-dkms
 if grep 'api/rp1-gpclk-route' /etc/wsprrypi/apache-proxy.conf;then exit 1;fi
 grep '# admin' /etc/wsprrypi/apache-network-policy.conf
 test -f /etc/systemd/system/wsprrypi.service.d/95-admin.conf
 test ! -e /usr/local/lib/wsprrypi-apt/enrollment.py
 test ! -e /etc/systemd/system/wsprrypi-apt-recovery.service
 test ! -e /etc/apt/apt.conf.d/92wsprrypi-admission
 test ! -e /etc/dpkg/dpkg.cfg.d/92wsprrypi-admission
 test "$(systemctl is-enabled wsprrypi)" = disabled
 systemctl start wsprrypi
elif [[ $scenario == retry ]];then
 feed new
 useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /bin/false wsprrylog
 if install_station "$target" >/tmp/err 2>&1;then exit 1;fi
 tail -20 /tmp/err
 grep 'unrecognized logging account' /tmp/err
 ! systemctl is-active --quiet wsprrypi || exit 1
 usermod -s /usr/sbin/nologin wsprrylog
 dpkg --configure -a
 echo PASS-retry
elif [[ $scenario == offline ]];then
 feed new
 unshare -m bash -ec 'mount -t tmpfs tmpfs /run/systemd; export SYSTEMD_OFFLINE=1;apt-get -y --no-install-recommends install wsprrypi-core'
 test "$(cat "$i2c_policy")" = i2c-dev
 grep pending "$record"
 test "$(systemctl is-active wsprrypi)" != active
 test "$(cat /etc/modprobe.d/alsa-blacklist.conf)" = '# custom'
 echo "$boot" >/root/boot1
 echo PASS-deferred
 exit 0
elif [[ $scenario == live ]];then
 feed new
 boot_station
else
 feed new
 install_station "$target"
fi
check_independent
check_i2c_policy
test ! -e "$aptroot/transaction.json"
# Bookworm's build-only lib link must never become a package-owned path.
for package in wsprrypi-core wsprrypi-web;do
 if [[ $package == wsprrypi-web && $web != enabled ]];then continue;fi
 dpkg-query -L "$package" >/run/station-files
 grep -Fx "/usr/lib/systemd/system/${package%-core}.service" /run/station-files
 if grep -E '^/lib(/|$)' /run/station-files;then exit 1;fi
done
systemctl is-failed foreign-error
if [[ $scenario == mask ]];then
 test "$(systemctl is-enabled wsprrypi)" = masked
 test "$(systemctl is-active wsprrypi)" != active
elif [[ $scenario == deny ]];then
 check_idle
 grep wsprrypi-maintenance /run/policy.log
 test "$(systemctl is-active wsprrypi-maintenance)" != active
else
 check_idle
 grep complete "$record"
 if [[ $web == enabled ]];then
  curl -fsS --retry 10 --retry-delay 1 --max-time 5 --retry-connrefused http://127.0.0.1/wsprrypi/version >/dev/null
  if [[ $scenario == live ]];then
   grep -qx KEEP /run/reboot-required
   grep -qx unrelated /run/reboot-required.pkgs
   grep -qx wsprrypi-core /run/reboot-required.pkgs
   grep -qx '# custom' /etc/modprobe.d/alsa-blacklist.conf
   test "$(systemctl is-enabled wsprrypi-log)" = disabled
   test "$(systemctl is-active wsprrypi-log)" = inactive
   systemctl is-active wsprrypi-maintenance
   wsprrypi --maintenance jobs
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
    headers gzip "$probe" |grep -i '^Content-Encoding: gzip'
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
  fi
  if [[ $scenario == live ]];then
   # An opted-in log service must stop before its executable disappears.
   mkdir -p /run/systemd/system/wsprrypi-log.service.d
   printf '[Service]\nExecStart=\nExecStart=/bin/sleep infinity\n' >/run/systemd/system/wsprrypi-log.service.d/test.conf
   systemctl daemon-reload
   systemctl enable --now wsprrypi-log
   systemctl is-active wsprrypi-log
  fi
  install_station --reinstall wsprrypi-core wsprrypi-web wsprrypi
  check_i2c_policy
  check_idle
  curl -fsS --retry 10 --retry-delay 1 --max-time 5 --retry-connrefused http://127.0.0.1/wsprrypi/version >/dev/null
  apt-get -y remove wsprrypi wsprrypi-web
  check_idle
  test ! -e /etc/wsprrypi/apache-proxy.conf
  test -L /etc/apache2/sites-enabled/custom.conf
  if [[ $scenario == live ]];then
   pid=$(systemctl show -p MainPID --value wsprrypi)
   grep -zFxq -- --no-web "/proc/$pid/cmdline"
   install_station wsprrypi
   check_idle
   curl -fsS --retry 10 --retry-delay 1 --max-time 5 --retry-connrefused http://127.0.0.1/wsprrypi/version >/dev/null
  fi
 fi
fi
apt-get -y purge wsprrypi-core wsprrypi-web wsprrypi
test ! -e "$i2c_policy"
test -s "$source_file"
test ! -e /usr/bin/wsprrypi
test "$(systemctl is-active wsprrypi-log)" != active
test -z "$(dpkg --audit)"
if [[ $scenario == live ]];then
 test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 99-2
 apt-get -y purge rp1-gpclk-dkms
 python3 -IB /input/station_factory_reset.py >/run/reset-preview
 grep -F 'DELETE /var/lib/wsprrypi/application-state/authority.json' /run/reset-preview
 test -f /var/lib/wsprrypi/application-state/authority.json
fi
check_independent
