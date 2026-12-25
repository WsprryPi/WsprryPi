#!/bin/bash
# SPDX-License-Identifier: MIT
# No network, real station or host mounts. Only use a disposable test container.
set -euo pipefail
[[ $EUID == 0 && -f /.dockerenv && ! -e /sys/class/net/eth0 && ! -e /etc/rpi-issue &&
   ! -e /proc/device-tree && ! -e /usr/bin/wsprrypi ]]
root=$(mktemp -d)
chmod 755 "$root"
cd "$root"
cp /src/{install.sh,station_bootstrap.py} .
touch /etc/rpi-issue
refuse() {
    if "$@" >out 2>&1; then echo "Unexpected success: $*"; exit 1; fi
    grep -F "$expected" out >/dev/null || { cat out; exit 1; }
}
bash install.sh --help | grep 'mandatory\|converts eligible'
bash -s -- --version <install.sh | grep -F 'revision 7'
expected='Build from a local checkout'
refuse bash install.sh --binary-source build
refuse env SUDO_USER=root SUDO_UID=0 bash install.sh --binary-source build
expected='No changes made'
refuse env DRY_RUN=true bash install.sh
expected='unrecognized arguments'
refuse bash install.sh --channel stable
refuse bash install.sh --reset
refuse bash install.sh --binary-source release --release-tag v4.0.0-rc.2.2 --reset
# A streamed copy reads the companion from an HTTPS fixture. Never invoke APT.
cat >curl <<'EOF'
#!/bin/bash
set -eu
[[ ${!#} == /var/tmp/wsprrypi-bootstrap.*/bootstrap.py ]]
cp "$(dirname "$0")/station_bootstrap.py" "${!#}"
EOF
chmod 755 curl
export PATH="$root:$PATH"
mkdir empty
(cd empty && refuse bash -s -- --channel stable <../install.sh)
expected="Build from a local checkout"
(cd empty && refuse bash -s -- --binary-source build <../install.sh)
mkdir -p /var/lib/wsprrypi-apt
touch /var/lib/wsprrypi-apt/enrollment.json
expected='managed by APT'
refuse bash install.sh --binary-source release --release-tag v4.0.0-rc.2.3
refuse bash install.sh --uninstall
echo 'raise SystemExit("unverified companion executed")' >station_bootstrap.py
if (cd empty && bash -s <../install.sh) >out 2>&1; then exit 1; fi
grep -F 'checksum mismatch' out
test -z "$(find /var/tmp -name 'wsprrypi-bootstrap.*' -print -quit)"
# Substitute only the builder to inspect the real privilege boundary.
cat >build_station_debs.py <<'EOF'
import os,sys
assert os.getuid()==65534 and os.geteuid()==65534
assert sys.argv[1:]==['--output',os.path.join(os.environ['HOME'],'wsprrypi-packages'),'--debug']
assert 'DEB_BUILD_OPTIONS' not in os.environ
print('unprivileged build invoked')
sys.exit(17)
EOF
expected='unprivileged build invoked'
refuse env DEB_BUILD_OPTIONS=nocheck SUDO_USER=nobody SUDO_UID=65534 bash install.sh --binary-source build --debug
echo PASS-station-dispatch
