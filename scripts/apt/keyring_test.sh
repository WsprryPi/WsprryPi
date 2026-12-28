#!/bin/bash
# SPDX-License-Identifier: MIT
# Disposable Debian containers only. Installs the keyring and a scoped source.
set -euo pipefail
test -f /.dockerenv && test ! -e /etc/rpi-issue || exit 1
cd "$(dirname "$0")/.."
export SYSTEMD_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
touch /etc/rpi-issue
test -s /etc/machine-id || printf '%032d\n' 1 >/etc/machine-id
deb=/tmp/wsprrypi-archive-keyring_1_all.deb
key=wsprrypi-archive-keyring.gpg
python3 apt/build_keyring.py /tmp
python3 - "$deb" <<'PY'
import sys
from pathlib import Path
from apt.candidate import check_bootstrap
from station_bootstrap import PRODUCTION_PRIMARY
for signer in ('02F24037ECC775EC99755A4CEB6D6A4B63063E32', 'B79AACD948BD04B07DAFCA571A068FAD97F3FD53'):
    check_bootstrap(Path(sys.argv[1]), PRODUCTION_PRIMARY, signer)
PY
mkdir /tmp/mock
cat >/tmp/mock/curl <<'SH'
#!/bin/bash
set -eu
case "$*" in
    *https://raw.githubusercontent.com/WsprryPi/WsprryPi/refs/heads/devel/scripts/station_bootstrap.py*)
        cp station_bootstrap.py "${!#}" ;;
    *https://apt.wsprrypi.net/pool/*)
        while [[ $1 != -o ]];do shift;done
        cp "$fixture" "$2" ;;
    *) exit 2 ;;
esac
SH
chmod 755 /tmp/mock/curl
export PATH=/tmp/mock:$PATH
enroll(){ bash install.sh --repository-only "$@"; }
source_file=/etc/apt/sources.list.d/wsprrypi.sources
export fixture=/tmp/bad.deb
cp "$deb" "$fixture"
echo changed >>"$fixture"
if enroll >/tmp/refusal 2>&1; then exit 1; fi
grep -F 'Unexpected bootstrap' /tmp/refusal
test ! -e "$source_file"
export fixture="$deb"
REPO_BRANCH=devel bash -s -- --repository-only <install.sh
grep -Fx "Signed-By: /usr/share/keyrings/$key" "$source_file"
grep -Fx 'Components: main testing node node-testing' "$source_file"
for channel in stable development testing; do
    rm "$source_file"
    enroll --channel "$channel"
    case $channel in
        stable) expected='main node' ;;
        testing) expected='main testing node node-testing' ;;
        development) expected='main testing development node node-testing node-development' ;;
    esac
    grep -Fx "Components: $expected" "$source_file"
done
cmp apt/"$key" /usr/share/keyrings/"$key"
test ! -e /etc/apt/apt.conf.d/92wsprrypi-admission
test ! -e /etc/dpkg/dpkg.cfg.d/92wsprrypi-admission
sed -i '/^Components:/s/$/ insights-testing/' "$source_file"
dpkg-deb -R "$deb" /tmp/next
sed -i 's/^Version: 1$/Version: 2/' /tmp/next/DEBIAN/control
dpkg-deb -b /tmp/next /tmp/next.deb
dpkg -i /tmp/next.deb
export fixture=/tmp/bad.deb
cp "$source_file" /tmp/original
if enroll --channel stable >/tmp/refusal 2>&1; then exit 1; fi
grep -F 'Existing channel differs' /tmp/refusal
enroll --channel testing
enroll
cmp "$source_file" /tmp/original
grep -Fx 'Components: main testing node node-testing insights-testing' "$source_file"
# Real dispatch, dpkg queries and key verification. Record APT intent only.
cat >/tmp/mock/apt-cache <<'SH'
#!/bin/bash
[[ $1 == policy && $2 == "$target" ]] || exit 1
echo '  Candidate: 4.0.0~rc.2.8-5'
SH
cat >/tmp/mock/apt-get <<'SH'
#!/bin/bash
echo "$*" >>/tmp/transactions
SH
chmod 755 /tmp/mock/apt-{cache,get}
for option in --full --core-only --no-web; do
    export target=wsprrypi-core
    if [[ $option == --full ]]; then target=wsprrypi; fi
    : >/tmp/transactions
    REPO_BRANCH=devel bash -s -- "$option" --no-rp1 --channel testing <install.sh
    diff - /tmp/transactions <<EXPECTED
-o APT::Update::Error-Mode=any update
-y --no-install-recommends --simulate install $target=4.0.0~rc.2.8-5
-y --no-install-recommends --no-remove install $target=4.0.0~rc.2.8-5
EXPECTED
    cmp "$source_file" /tmp/original
done
echo tamper >>/usr/share/keyrings/"$key"
if enroll >/tmp/refusal 2>&1; then exit 1; fi
grep -F 'Review installed archive keyring' /tmp/refusal
mv /usr/share/keyrings/"$key" /tmp/missing.gpg
if enroll >/tmp/refusal 2>&1; then exit 1; fi
grep -F 'Restore the installed archive keyring' /tmp/refusal
test ! -e /usr/share/keyrings/"$key"
test "$(dpkg-query -W -f='${Version}' wsprrypi-archive-keyring)" = 2
echo PASS
