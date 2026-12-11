#!/bin/bash
# Inside a disposable arm64 container. No KVM, networking, or host disks.
set -euo pipefail
test -f /.dockerenv
work=$(mktemp -d)
tree=$work/root
mkdir -p "$tree"/{bin,dev,proc,sys,tmp,usr/bin,usr/lib,src/scripts/tests}
touch "$tree/fixture-guest"
mkdir -p "$tree"/{sbin,var/lib/dpkg,fixture}
ln -s busybox "$tree/bin/sh"
# A package with a configure script only. Keep the actual dpkg database on a
# private ext4 disk across the kernel reboot, independent of the probe record.
pkg=$work/package
mkdir -p "$pkg/DEBIAN" "$pkg/usr/bin"
printf '#!/bin/sh\nexit 0\n' > "$pkg/usr/bin/wsprrypi"
chmod +x "$pkg/usr/bin/wsprrypi"
cat > "$pkg/DEBIAN/control" <<'CONTROL'
Package: wsprrypi
Version: 1
Architecture: all
Maintainer: Fixture <fixture@example.invalid>
Description: Phase 1 disposable interrupted-configure probe
CONTROL
cat > "$pkg/DEBIAN/postinst" <<'POSTINST'
#!/bin/sh
if [ -e /interrupt ]; then
    echo "INTERRUPTED before install route reconciliation"
    exit 73
fi
exec /usr/bin/python3 -B /probe.py configure
POSTINST
chmod +x "$pkg/DEBIAN/postinst"
dpkg-deb --build "$pkg" "$tree/fixture/probe.deb" >/dev/null
truncate -s 32M "$work/dpkg.disk"
mkfs.ext4 -q "$work/dpkg.disk"
for bin in /usr/bin/{dpkg,dpkg-query,dpkg-deb,dpkg-split,tar,rm,diff} /usr/sbin/{start-stop-daemon,ldconfig}; do
    cp -L --parents "$bin" "$tree/"
done
cp /usr/bin/busybox "$tree/bin/"
python=$(readlink -f /usr/bin/python3)
cp "$python" "$tree/usr/bin/python3"
stdlib=$(/usr/bin/python3 -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')
cp -a "$stdlib" "$tree/usr/lib/"
# Include dynamic dependencies of Python and its extension modules.
while read -r lib; do
    cp -L --parents "$lib" "$tree/"
done < <(ldd "$python" "$stdlib"/lib-dynload/*.so /usr/bin/{dpkg,dpkg-query,dpkg-deb,dpkg-split,tar,rm,diff} /usr/sbin/{start-stop-daemon,ldconfig} | awk '/=> \// {print $3} NF == 2 && $1 ~ /^\/lib\// {print $1}' | sort -u)
cp /src/scripts/{apt_enrollment,runtime_reconcile,route_application,rp1_gpclk_dkms_install}.py "$tree/src/scripts/"
mkdir -p "$tree/src/src" "$tree/etc/dpkg/dpkg.cfg.d" "$tree/var/lib/wsprrypi-apt"
echo 11111111111111111111111111111111 > "$tree/etc/machine-id"
# This guest has no service manager. Represent absent units for the native hook.
cat > "$tree/usr/bin/systemctl" <<'UNIT'
#!/bin/sh
echo LoadState=not-found
echo ActiveState=inactive
exit 4
UNIT
chmod +x "$tree/usr/bin/systemctl"
cp -R /src/src/application_recovery "$tree/src/src/"
cat > "$tree/etc/dpkg/dpkg.cfg.d/92wsprrypi-admission" <<'HOOK'
pre-invoke=/usr/bin/python3 -EsB /src/scripts/apt_enrollment.py dpkg-before
status-logger=/usr/bin/python3 -EsB /src/scripts/apt_enrollment.py status
post-invoke=/usr/bin/python3 -EsB /src/scripts/apt_enrollment.py dpkg-finish
HOOK
cp /src/scripts/tests/runtime_reconcile_test.py "$tree/src/scripts/tests/"
cp /src/docs/development/apt-phase-1-fixture/reboot_probe.py "$tree/probe.py"
kernel=$(basename "$(ls /boot/vmlinuz-*)" | sed 's/^vmlinuz-//')
mkdir "$tree/drivers"
for driver in virtio_mmio virtio_blk ext4; do
    modprobe --set-version "$kernel" --show-depends "$driver" | while read -r op file rest; do
        if [[ $op == insmod ]]; then
            cp "$file" "$tree/drivers/"
            echo "/bin/busybox insmod /drivers/$(basename "$file")" >> "$tree/load-drivers"
        fi
    done
done
cat > "$tree/init" <<'INIT'
#!/bin/busybox sh
export PATH=/bin:/usr/bin:/usr/sbin:/sbin
busybox mount -t devtmpfs devtmpfs /dev
busybox mount -t proc proc /proc
busybox mount -t sysfs sysfs /sys
[ ! -f /load-drivers ] || . /load-drivers
for dev in /sys/block/vd*; do
    case "$(busybox cat "$dev/size")" in
        2048) busybox ln -s "/dev/${dev##*/}" /dev/fixture-record ;;
        65536) dbdev="/dev/${dev##*/}" ;;
    esac
done
busybox mount -t ext4 "$dbdev" /var/lib/dpkg || { echo MOUNT_FAILED; busybox poweroff -f; }
busybox mkdir -p /var/lib/dpkg/enrollment
busybox mount -o bind /var/lib/dpkg/enrollment /var/lib/wsprrypi-apt || { echo MOUNT_FAILED; busybox poweroff -f; }
[ ! -f /var/lib/dpkg/fixture-executable ] || busybox cp -p /var/lib/dpkg/fixture-executable /usr/bin/wsprrypi
if /usr/bin/python3 -B /probe.py >/trace 2>&1; then
    busybox cat /trace
    if busybox grep -qx REBOOT /trace; then
        busybox cp -p /usr/bin/wsprrypi /var/lib/dpkg/fixture-executable
        busybox sync
        busybox reboot -f
    fi
else
    busybox cat /trace
    echo PROBE_FAILED
fi
busybox poweroff -f
INIT
chmod +x "$tree/init"
(cd "$tree" && find . -print0 | cpio --null -o --format=newc 2>/dev/null | gzip -1) > "$work/initrd.gz"
truncate -s 1M "$work/state.disk"
timeout 180 qemu-system-aarch64 -machine virt -cpu cortex-a57 -accel tcg -m 512 -smp 2 -nographic -no-user-config -nic none -monitor none -serial stdio -kernel "/boot/vmlinuz-$kernel" -initrd "$work/initrd.gz" -append 'console=ttyAMA0 rdinit=/init quiet panic=-1' -drive "file=$work/state.disk,format=raw,if=none,id=data" -device virtio-blk-device,drive=data -drive "file=$work/dpkg.disk,format=raw,if=none,id=dpkg" -device virtio-blk-device,drive=dpkg | tee "$work/serial"
test "$(grep -c '^GUEST_BOOT ' "$work/serial")" -eq 2
grep -q '^TAKEOVER_VERIFIED' "$work/serial"
grep -q '^MAINTENANCE_RETRY_VERIFIED' "$work/serial"
