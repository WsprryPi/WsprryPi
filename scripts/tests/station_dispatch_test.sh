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
refuse() {
    if "$@" >out 2>&1; then echo "Unexpected success: $*"; exit 1; fi
    grep -F "$expected" out >/dev/null || { cat out; exit 1; }
}
expected='requires Raspberry Pi OS'
refuse bash install.sh
touch /etc/rpi-issue
expected='Select one station channel'
refuse bash install.sh --channel stable --channel development
expected='Historical release pins'
refuse env BINARY_RELEASE_TAG=v4.0.0-rc.2.2 bash install.sh
expected='Use --core-only'
refuse env NO_WEB=true bash install.sh
bash install.sh --help | grep 'Enroll new stations'
bash -s -- --version <install.sh | grep -F 'v4.0.0-rc.2.8'
expected='Build from a local checkout'
refuse bash install.sh --binary-source build
refuse env SUDO_USER=root SUDO_UID=0 bash install.sh --binary-source build
expected='No changes made'
refuse env DRY_RUN=true bash install.sh
refuse env DRY_RUN=true bash install.sh --controller-only install
refuse env ACTION=remove bash install.sh --controller-only install
expected='invalid choice'
refuse bash install.sh --channel other
expected='Select one station channel'
refuse bash install.sh --channel stable --channel testing
expected='unrecognized arguments'
refuse bash install.sh --reset
expected='not allowed with argument'
refuse bash install.sh --repository-only --core-only
refuse bash install.sh --full --no-web
expected='Historical release pins'
refuse bash install.sh --release-tag=v4.0.0-rc.2.7
refuse bash install.sh --binary-source release --release-tag v4.0.0-rc.2.2 --reset
# A streamed copy reads the companion from an HTTPS fixture. Never invoke APT.
cat >curl <<'EOF'
#!/bin/bash
set -eu
[[ ${!#} == /var/tmp/wsprrypi-bootstrap.*/bootstrap.py ]]
[[ " $* " == *" https://raw.githubusercontent.com/WsprryPi/WsprryPi/refs/heads/devel/scripts/station_bootstrap.py "* ]]
cp "$(dirname "$0")/station_bootstrap.py" "${!#}"
EOF
chmod 755 curl
export PATH="$root:$PATH"
mkdir empty
rc=(--binary-source release --release-tag v4.0.0-rc.2.7)
expected='Historical release pins'
refuse env REPO_BRANCH=main bash -s -- "${rc[@]}" <install.sh
refuse env REPO_BRANCH=devel bash -s -- "${rc[@]}" --reset <install.sh
refuse env REPO_BRANCH=devel bash -s -- "${rc[@]}" --channel stable <install.sh
refuse env REPO_BRANCH=devel bash -s -- --binary-source release --release-tag v4.0.0-rc.2.3 <install.sh
refuse env REPO_BRANCH=devel bash -s -- "${rc[@]}" <install.sh
refuse env REPO_BRANCH=devel bash -s -- "${rc[@]}" --no-web <install.sh
expected='Controller installation requires a local checkout'
refuse bash -s -- --controller-only <install.sh
expected='Use main or devel'
refuse env REPO_BRANCH=other bash -s <install.sh
expected="invalid choice"
(cd empty && refuse bash -s -- --channel other <../install.sh)
expected="Build from a local checkout"
(cd empty && refuse bash -s -- --binary-source build <../install.sh)
mkdir -p /var/lib/wsprrypi-apt
touch /var/lib/wsprrypi-apt/enrollment.json
expected='Historical release pins'
refuse bash install.sh --binary-source release --release-tag v4.0.0-rc.2.3
expected='Use APT'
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
