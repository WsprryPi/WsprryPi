#!/bin/bash
# SPDX-License-Identifier: MIT
# Disposable Debian containers only. Installs the keyring and enrollment hooks.
set -euo pipefail
test -f /.dockerenv && test ! -e /etc/rpi-issue || exit 1
cd "$(dirname "$0")/.."
export SYSTEMD_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
touch /etc/rpi-issue
test -s /etc/machine-id || printf '%032d\n' 1 >/etc/machine-id
deb=/tmp/wsprrypi-archive-keyring_1_all.deb
key=wsprrypi-archive-keyring.gpg
repo=https://apt.wsprrypi.net
python3 apt/build_keyring.py /tmp
python3 - "$deb" <<'PY'
import sys
from pathlib import Path
from apt.candidate import check_bootstrap
from apt_enrollment import PRODUCTION_PRIMARY
for signer in ('02F24037ECC775EC99755A4CEB6D6A4B63063E32', 'B79AACD948BD04B07DAFCA571A068FAD97F3FD53'):
    check_bootstrap(Path(sys.argv[1]), PRODUCTION_PRIMARY, signer)
PY
enroll() { python3 -EsB apt_enrollment.py enroll "$@"; }
reject() {
    local reason=$1
    shift
    if enroll "$@" >/tmp/refusal 2>&1; then echo "Accepted invalid inputs"; exit 1; fi
    grep -F "$reason" /tmp/refusal
    test ! -e /usr/share/keyrings/"$key"
    test ! -e /etc/apt/sources.list.d/wsprrypi.sources
    test ! -e /etc/apt/keyrings/wsprrypi.gpg
    test ! -e /var/lib/wsprrypi-apt/enrollment.json
}
cp "$deb" /tmp/bad.deb
echo changed >>/tmp/bad.deb
reject 'bootstrap archive digest mismatch' --repo "$repo" --archive-keyring /tmp/bad.deb
reject 'production package override' --repo "$repo" --archive-keyring /tmp/bad.deb --archive-sha256 "$(sha256sum /tmp/bad.deb | cut -d' ' -f1)"
reject 'production fingerprint override' --repo "$repo" --archive-keyring "$deb" --fingerprint 0000000000000000000000000000000000000000
reject 'production keyring mismatch' --repo "$repo" --archive-keyring "$deb" --key /dev/null
reject 'production keyring package required' --repo "$repo" --key apt/"$key" --fingerprint 4AF5999703D84086E3881119F1FC18BB1890DC46
reject 'noncanonical production repository' --repo "$repo":443 --archive-keyring "$deb"
dpkg-deb -R "$deb" /tmp/obsolete
sed -i 's/^Version: 1$/Version: 1~test29/' /tmp/obsolete/DEBIAN/control
dpkg-deb -b /tmp/obsolete /tmp/obsolete.deb
dpkg -i /tmp/obsolete.deb
if enroll --repo "$repo" --archive-keyring "$deb" >/tmp/refusal 2>&1; then exit 1; fi
grep -F 'obsolete production keyring package' /tmp/refusal
test ! -e /etc/apt/sources.list.d/wsprrypi.sources
dpkg --purge wsprrypi-archive-keyring
enroll --repo "$repo" --archive-keyring "$deb"
enroll --repo "$repo" --archive-keyring "$deb"
source_file=/etc/apt/sources.list.d/wsprrypi.sources
grep -Fx "Signed-By: /usr/share/keyrings/$key" "$source_file"
grep -Fx 'Components: main' "$source_file"
cmp apt/"$key" /usr/share/keyrings/"$key"
test "$(stat -c %u:%g:%a /usr/share/keyrings/"$key")" = 0:0:644
test -z "$(dpkg -V wsprrypi-archive-keyring)"
enroll --repo "$repo" --archive-keyring "$deb" --channel testing
grep -Fx 'Components: main testing' "$source_file"
dpkg-deb -R "$deb" /tmp/next
sed -i 's/^Version: 1$/Version: 2/' /tmp/next/DEBIAN/control
dpkg-deb -b /tmp/next /tmp/next.deb
dpkg -i /tmp/next.deb
enroll --repo "$repo" --archive-keyring "$deb"
grep -Fx 'Components: main testing' "$source_file"
mv /usr/share/keyrings/"$key" /tmp/missing.gpg
if enroll --repo "$repo" --archive-keyring "$deb" >/tmp/refusal 2>&1; then exit 1; fi
grep -F 'cannot replace newer archive keyring' /tmp/refusal
test ! -e /usr/share/keyrings/"$key"
test "$(dpkg-query -W -f='${Version}' wsprrypi-archive-keyring)" = 2
echo PASS
