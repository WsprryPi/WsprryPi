#!/bin/bash
# SPDX-License-Identifier: MIT
# Real APT ordering with inert packages in a disposable, disconnected container.
set -eu
test -f /.dockerenv && test ! -e /sys/class/net/eth0 && test ! -e /etc/rpi-issue || exit 1
test ! -e /usr/libexec/rp1-gpclk-dkms && test ! -e /usr/bin/wsprrypi || exit 1
export LC_ALL=C DEBIAN_FRONTEND=noninteractive
mkdir /tmp/rp1-pool
cd /tmp/rp1-pool
pkg() {
    mkdir -p "$1/DEBIAN"
    printf 'Package: %s\nVersion: %s\nArchitecture: all\nMaintainer: Test <test@example.org>\nDescription: inert fixture\n' "$1" "$2" >"$1/DEBIAN/control"
    dpkg-deb -b "$1" >/dev/null
}
kernel=6.12.1+rpt-rpi-2712
for name in linux-headers-$kernel linux-headers-rpi-2712 dkms make gcc-aarch64-linux-gnu device-tree-compiler; do
    if ! dpkg-query -W -f='${Status}' "$name" 2>/dev/null | grep -q ' installed$'; then pkg "$name" 999; fi
done
driver=rp1-gpclk-dkms
mkdir -p "$driver/DEBIAN" "$driver/usr/libexec/$driver" wsprrypi-core/DEBIAN
cat >"$driver/DEBIAN/preinst" <<'SH'
#!/bin/sh
set -eu
# The tracking metapackage can itself be mid-upgrade. The driver checks
# concrete build inputs, not the configuration state of that metapackage.
if [ "$1" = install ]; then
    test "$(dpkg-query -W -f='${Status}' linux-headers-rpi-2712)" = 'install ok installed'
fi
for p in linux-headers-6.12.1+rpt-rpi-2712 dkms make gcc-aarch64-linux-gnu device-tree-compiler; do
    test "$(dpkg-query -W -f='${Status}' "$p")" = 'install ok installed'
done
SH
cat >"$driver/usr/libexec/$driver/package_preflight.py" <<'PY'
import sys
from pathlib import Path
assert sys.argv[1] in ('policy', 'installed')
if sys.argv[1] == 'policy':
    print('eligible')
else:
    Path('/tmp/rp1-verified').touch()
PY
printf '#!/bin/sh\ntest -f /tmp/rp1-verified\n' >wsprrypi-core/DEBIAN/preinst
chmod 755 "$driver/DEBIAN/preinst" wsprrypi-core/DEBIAN/preinst
pkg "$driver" 3.0.0-1
pkg wsprrypi-core '4.0.0~rc.2.8-1'
dpkg-scanpackages . >Packages
echo 'deb [trusted=yes] file:/tmp/rp1-pool ./' >/tmp/rp1.list
python3 -B - <<'PY'
import os
import sys
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, '/src/scripts')
import station_bootstrap as b

b.SYSTEM = Path('/tmp/fixture')
b.DEVICE_TREE = b.SYSTEM/'proc/device-tree'
b.DEVICE_TREE.mkdir(parents=True)
(b.DEVICE_TREE/'model').write_bytes(b'Raspberry Pi 5 Model B Rev 1.0\0')
(b.DEVICE_TREE/'compatible').write_bytes(b'raspberrypi,5-model-b\0brcm,bcm2712\0')
kernel = '6.12.1+rpt-rpi-2712'
(b.SYSTEM/'lib/modules'/kernel).mkdir(parents=True)
options = ['-o', 'Dir::Etc::sourceparts=-', '-o', 'Dir::Etc::sourcelist=/tmp/rp1.list']
os.environ.pop('SYSTEMD_OFFLINE', None)
with patch.object(os, 'uname', return_value=Namespace(release=kernel)), \
     patch.object(b, 'platform_info', return_value=('trixie', 'arm64')):
    result = b.install_node(Namespace(no_rp1=False, core_only=True), (), [], False, options)
    assert result == ('Raspberry Pi 5', None)
    assert b.station(False) == ('wsprrypi-core',)
    assert b.DRIVER in b.output('apt-mark', 'showmanual').splitlines()
    assert 'linux-headers-rpi-2712' in b.output('apt-mark', 'showmanual').splitlines()
print('PASS RP1 bootstrap APT ordering')
PY
# A later APT upgrade needs no bootstrap rerun or WsprryPi dependency.
pkg "$driver" 3.0.1-1
pkg linux-headers-rpi-2712 1000
dpkg-scanpackages . >Packages
options=(-o Dir::Etc::sourceparts=- -o Dir::Etc::sourcelist=/tmp/rp1.list)
apt-get "${options[@]}" update
apt-get "${options[@]}" --no-remove -y upgrade
test "$(dpkg-query -W -f='${Version}' "$driver")" = 3.0.1-1
test "$(dpkg-query -W -f='${Version}' linux-headers-rpi-2712)" = 1000
echo 'PASS independent APT upgrades'
