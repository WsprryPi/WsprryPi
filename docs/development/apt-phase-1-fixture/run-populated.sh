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
trap 'result=$?; if ((result)); then journalctl --no-pager -u wsprrypi -u wsprrypi-maintenance -n 30; echo POPULATED_TEST_FAILED; fi; systemctl --no-block "$action"' EXIT
export HOME=/root
git config --global --add safe.directory /release
export WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 DEBIAN_FRONTEND=noninteractive
fixture=/src/docs/development/apt-phase-1-fixture/populated.py
if test -f /fixture/populated/reboot-id; then
    python3 -Bu "$fixture" resume
else
    python3 -Bu "$fixture" prepare
    python3 -Bu "$fixture" test
    action=reboot
fi
GUEST
expected=POPULATED_TAKEOVER_VERIFIED
if [[ ${1:-} == driver || ${1:-} == driver-apt ]]; then
    if [[ $1 == driver-apt ]]; then touch /guest/fixture/apt-retry; fi
    expected=DIRECT_DRIVER_VERIFIED
    mkdir /guest/fixture/mirror
    cp /candidate/{SHA256SUMS,rp1-gpclk-dkms-installation-manifest-v1.json,rp1-gpclk-dkms_1.1.3-1_all.deb} /guest/fixture/mirror/
    cp /publication/published.json /guest/fixture/release.json
    cp /publication/refs.txt /guest/fixture/
    cp /candidate/rp1-gpclk-dkms_1.1.3-1_all.deb /guest/input/current.deb
    cp /candidate/rp1-gpclk-dkms-installation-manifest-v1.json /guest/input/
    sed -i '/^fixture=/,$d' /guest/fixture/test.sh
    cat >> /guest/fixture/test.sh <<'DRIVER'
if ! test -f /fixture/populated/reboot-id; then action=reboot; fi
python3 -Bu /src/docs/development/apt-phase-1-fixture/direct_driver.py || { action=poweroff; exit 1; }
DRIVER
fi
truncate -s 3G /tmp/populated.ext4
mkfs.ext4 -q -d /guest /tmp/populated.ext4
kernel=$(basename /boot/vmlinuz-*)
timeout 1600 qemu-system-aarch64 -machine virt -cpu max -accel tcg -m 2048 -smp 4 -nographic -no-user-config -nic none -monitor none -serial stdio -kernel /boot/"$kernel" -initrd /boot/initrd.img-"${kernel#vmlinuz-}" -append 'console=ttyAMA0 root=/dev/vda rw rootwait systemd.unit=phase1-guest.target quiet panic=-1' -drive file=/tmp/populated.ext4,format=raw,if=virtio | tee /tmp/populated-serial
grep -q "$expected" /tmp/populated-serial
! grep -q 'POPULATED_TEST_FAILED' /tmp/populated-serial
