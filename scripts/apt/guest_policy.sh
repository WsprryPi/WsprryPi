# Isolated signed-feed policy checks, after installation of the predecessor.
source_hash=$(sha256sum "$src")
# Simulate an interrupted channel change before writing its replacement source.
mv "$src" /run/previous.sources
enroll
test "$(sha256sum "$src")" = "$source_hash"
enroll --channel stable
refresh
test "$(policy wsprrypi-core)" = "$old"
enroll --channel testing
refresh
test "$(policy wsprrypi-core)" != "$old"
apt-mark hold wsprrypi-core
apt-get -s -o Dir::Etc::sourcelist="$src" -o Dir::Etc::sourceparts=- upgrade >/run/proposal
if grep -E '^Inst wsprrypi(-web|-core)? ' /run/proposal;then exit 1;fi
apt-mark showhold |grep -x wsprrypi-core
apt-mark unhold wsprrypi-core
if [[ $target == wsprrypi ]];then
 # Withhold the exact matching web version. Keep stock package lists available.
 printf 'Package: wsprrypi-web\nPin: version %s\nPin-Priority: -1\n' "$(policy wsprrypi-core)" >/etc/apt/preferences.d/test-missing
 if apt-get -s install "wsprrypi=$(policy wsprrypi-core)" >/run/solver 2>&1;then exit 1;fi
 grep 'wsprrypi-web' /run/solver
 unlink /etc/apt/preferences.d/test-missing
 systemctl stop wsprrypi-web
 systemctl mask wsprrypi-web
fi
systemctl stop wsprrypi
test "$(sha256sum /usr/bin/wsprrypi)" = "$hash"
echo PASS-policy
