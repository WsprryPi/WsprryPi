#!/bin/bash
# Run inside the disposable populated QEMU runner; no host devices or network.
set -euo pipefail
test -f /.dockerenv
test -x /guest/usr/lib/systemd/systemd
mkdir -p /guest/{src/scripts,src/src,input,previous,release,var/lib/wsprrypi}
cp -R /src/{config,systemd,docs} /guest/src/
cp -R /src/scripts/. /guest/src/scripts/
cp -R /src/src/{application_recovery,history_udp} /guest/src/src/
cp -R /provider /guest/
cp -R /release/. /guest/release/
cp /previous/rp1-gpclk-dkms-installation-manifest-v1.json /guest/previous/
cp /input/{station,age,rc,history-owner,rp1-gpclk-dkms-installation-manifest-v1.json} /guest/input/
touch /guest/fixture/populated-test-only /guest/etc/rpi-issue
ln -sf /usr/lib/systemd/systemd /guest/sbin/init
cat > /guest/etc/systemd/system/phase1-guest.service <<'UNIT'
[Unit]
Description=Disposable populated station qualification
After=basic.target
[Service]
Type=oneshot
ExecStart=/bin/bash /fixture/test.sh
StandardOutput=journal+console
StandardError=journal+console
TimeoutStartSec=0
UNIT
cat > /guest/etc/systemd/system/phase1-guest.target <<'UNIT'
[Unit]
Requires=basic.target phase1-guest.service
After=basic.target
UNIT
cat > /guest/fixture/test.sh <<'GUEST'
set -euo pipefail
action=poweroff
trap 'result=$?; if ((result)); then echo POPULATED_TEST_FAILED; fi; journalctl -b --no-pager -u wsprrypi -u wsprrypi-maintenance -u wsprrypi-rp1-reconcile -u "rp1-*.service" || action=poweroff; systemctl --no-block "$action"' EXIT
export HOME=/root
git config --global --add safe.directory /release
git config --global --add safe.directory /provider
export WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 DEBIAN_FRONTEND=noninteractive
fixture=/src/docs/development/apt-phase-1-fixture/populated.py
if test -f /fixture/populated/reboot-id; then
    python3 -Bu "$fixture" resume
    if test -f /fixture/populated/reboot-next; then action=reboot; fi
else
    python3 -Bu "$fixture" prepare
    python3 -Bu "$fixture" test
    action=reboot
fi
GUEST
expected=POPULATED_TAKEOVER_VERIFIED
schedule=
migration=
if [[ ${1:-} =~ ^migration-(fresh|gpio4|gpio20|clear|app|joint|disabled|si5351)$ ]]; then
    migration=${BASH_REMATCH[1]}
    set -- driver
elif [[ ${1:-} =~ ^migration-((app|joint|driver)-on-(Always|Never)(-interrupt)?|(joint|driver)-on-(Always|Never)-module|policy-app|policy-joint|unattended)$ ]]; then
    migration=${BASH_REMATCH[1]}
    set -- driver
    if [[ $migration == unattended ]]; then
        # Mount the stock Debian unattended-upgrades dependency set read-only.
        mkdir -p /guest/fixture/unattended
        cp /unattended/*.deb /guest/fixture/unattended/
        sed -i '/^export WSPRRYPI_DISABLE_HARDWARE_ACCESS/a dpkg -i /fixture/unattended/*.deb' /guest/fixture/test.sh
    fi
    cp /schedule-station /guest/input/station
    sed -i '/^export HOME/a rm -f /dev/gpiochip0; test ! -e /dev/gpiomem; systemctl set-environment WSPRRYPI_DISABLE_HARDWARE_ACCESS=1' /guest/fixture/test.sh
fi
if [[ ${1:-} =~ ^(provider|combined)-(on|off)-(Always|Never)(-(busy(-same|-replace|-clear|-external)?|retry|edit|stop|interrupt|dpkg|retry-edit|retry-stop|boot|boot-edit|boot-stop|boot-dpkg|stale-ack|config-fail|unpack-fail|release-cuts|gap-reboot|accept-cut|ready-cut|grant-cut))?$ ]]; then
    case "$1" in
        *-gap-reboot|*-release-cuts) [[ $1 == provider-on-* ]] || exit 2 ;;
        *-off-*-grant-cut) exit 2 ;;
    esac
    schedule=$1
    set -- "${BASH_REMATCH[1]}"
    test -x /schedule-station
    cp /schedule-station /guest/input/schedule-station
    # The virt machine emulates PL061. No host devices are passed through.
    sed -i '/^export HOME/a grep -q "systemd.unit=phase1-guest.target" /proc/cmdline; test -f /fixture/populated-test-only; rm -f /dev/gpiochip0; test ! -e /dev/gpiomem; systemctl set-environment WSPRRYPI_DISABLE_HARDWARE_ACCESS=1' /guest/fixture/test.sh
fi
case ${1:-} in
    ''|ack) ;;
    provider|provider-terminal|provider-retry|provider-busy|combined|combined-ack|combined-retry|app|driver|driver-apt)
        echo "30fd5b49902bbf7aff522d21794776dfd7fa54f4fb2f6f94f3a80ccd766f1da6  /guest/fixture/released.deb" | sha256sum -c -
        echo "895e926bbc363b0371f8ba23faa936e0b17588f3b587beb646622e4ee05870dd  /candidate/rp1-gpclk-dkms_1.1.5-1_all.deb" | sha256sum -c -
        cp /candidate/rp1-gpclk-dkms_1.1.5-1_all.deb /guest/input/current.deb
        ;;
    *) echo 'Unknown populated guest scenario' >&2; exit 2 ;;
esac
if [[ ${1:-} =~ ^(driver|driver-apt|provider|provider-terminal|provider-retry|provider-busy|combined|combined-ack|combined-retry)$ ]]; then
    mkdir /guest/fixture/mirror
    cp /candidate/{SHA256SUMS,rp1-gpclk-dkms-installation-manifest-v1.json,rp1-gpclk-dkms_1.1.5-1_all.deb} /guest/fixture/mirror/
    cp /publication/published.json /guest/fixture/release.json
    cp /publication/refs.txt /guest/fixture/
fi
if [[ ${1:-} =~ ^(ack|combined-ack)$ ]]; then
    test -x /ack-station
    cp /ack-station /guest/input/ack-station
fi
if [[ ${1:-} == ack ]]; then
    expected=APPLICATION_ACK_VERIFIED
    sed -i '/^fixture=/,$d' /guest/fixture/test.sh
    echo 'python3 -Bu /src/docs/development/apt-phase-1-fixture/application_ack.py' >> /guest/fixture/test.sh
elif [[ ${1:-} =~ ^(provider|provider-terminal|provider-retry|provider-busy|combined|combined-ack|combined-retry|app)$ ]]; then
    if [[ $1 != app ]]; then
        echo "a7bc8732c5b6ef4151759c3520062e9e28f41155e0747b9fb135fc0f44a5a12a  /baseline/rp1-gpclk-dkms_1.1.4-1_all.deb" | sha256sum -c -
        cp /guest/fixture/released.deb /guest/fixture/initial.deb
        cp /baseline/rp1-gpclk-dkms_1.1.4-1_all.deb /guest/fixture/released.deb
        cp /baseline/rp1-gpclk-dkms-installation-manifest-v1.json /guest/input/
    fi
    if [[ -n $schedule ]]; then set -- "$schedule"; fi
    echo "$1" > /guest/fixture/ordinary
    expected="ORDINARY_VERIFIED $1"
elif [[ ${1:-} == driver || ${1:-} == driver-apt ]]; then
    if [[ $1 == driver-apt ]]; then touch /guest/fixture/apt-retry; fi
    expected=DIRECT_DRIVER_VERIFIED
    cp /candidate/rp1-gpclk-dkms-installation-manifest-v1.json /guest/input/
    sed -i '/^fixture=/,$d' /guest/fixture/test.sh
    if [[ -n $migration ]]; then
        echo "$migration" >/guest/fixture/migration
        expected="MIGRATED $migration"
        cat >> /guest/fixture/test.sh <<'MIGRATION'
python3 -Bu /src/docs/development/apt-phase-1-fixture/migration.py
if test -f /fixture/populated/pending-module.json; then action=reboot; exit 0; fi
if grep -Eq -- '-on-|^policy-|^unattended$' /fixture/migration; then exit 0; fi
if ! test -f /fixture/migrated.json; then exit 1; fi
if ! test -f /fixture/migration-reboot; then touch /fixture/migration-reboot; action=reboot; fi
MIGRATION
    else
        cat >> /guest/fixture/test.sh <<'DRIVER'
if ! test -f /fixture/populated/selection-boot; then action=reboot; fi
python3 -Bu /src/docs/development/apt-phase-1-fixture/direct_driver.py || { action=poweroff; exit 1; }
DRIVER
    fi
fi
truncate -s 3G /tmp/populated.ext4
mkfs.ext4 -q -d /guest /tmp/populated.ext4
kernel=$(basename /boot/vmlinuz-*)
timeout 1600 qemu-system-aarch64 -machine virt -cpu max -accel tcg -m 2048 -smp 4 -nographic -no-user-config -nic none -monitor none -serial stdio -kernel /boot/"$kernel" -initrd /boot/initrd.img-"${kernel#vmlinuz-}" -append 'console=ttyAMA0 root=/dev/vda rw rootwait systemd.unit=phase1-guest.target quiet panic=-1' -drive file=/tmp/populated.ext4,format=raw,if=virtio | tee /tmp/populated-serial
grep -q "$expected" /tmp/populated-serial
if grep -q 'POPULATED_TEST_FAILED' /tmp/populated-serial; then exit 1; fi
