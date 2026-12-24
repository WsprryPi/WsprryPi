# Sourced only by guest_test.sh after isolated enrollment.
# Clean APT lists for each rejection. Retained lists would hide an authentication failure.
negative(){
 local mode=$1 pattern=$2
 echo "$mode" >/run/mode
 local lists
 lists=$(mktemp -d /run/lists.XXXXXXXX)
 chmod 755 "$lists"
 if apt-get -o Dir::Etc::sourcelist="$src" -o Dir::Etc::sourceparts=- -o Dir::State::lists="$lists" -o Acquire::Retries=0 -o APT::Update::Error-Mode=any update >/run/rejected 2>&1;then
  cat /run/rejected;exit 1
 fi
 grep -Ei "$pattern" /run/rejected || { cat /run/rejected;exit 1; }
 test -z "$(find "$lists" -maxdepth 1 -name '*Packages*')"
 test ! -e /usr/bin/wsprrypi
 echo PASS-reject-"$mode"
 echo valid >/run/mode
}
original=$src
sed '/Signed-By:/d' "$src" >/run/unrelated.sources
src=/run/unrelated.sources
negative unrelated 'NO_PUBKEY|missing key|no public key|not available'
src=$original
if grep -qw releasecase /proc/cmdline;then
 negative unsigned 'clearsigned|NOSPLIT|not signed'
 negative index 'hash sum mismatch'
 cp /input/untrusted /run/snapshot
 negative unknown 'NO_PUBKEY|missing key|not bound|not available|no public key'
 cp /input/new /run/snapshot
 refresh
 echo payload >/run/mode
 if apt-get -o Acquire::Retries=0 -y --download-only install "$target" >/run/rejected 2>&1;then exit 1;fi
 grep -i 'hash sum mismatch' /run/rejected || { tail -12 /run/rejected;exit 1; }
 for app in "${apps[@]}" rp1-gpclk-dkms picotool;do
  if dpkg-query -W "$app";then exit 1;fi
 done
 echo PASS-reject-package
 echo valid >/run/mode
 return
fi
negative expired 'expired'
cp /input/switch /run/snapshot
negative missed 'NO_PUBKEY|missing key|not available|not bound|not live|invalid signature|not valid'
cp /input/old /run/snapshot
negative unsigned 'clearsigned|NOSPLIT|not signed'
negative downgrade 'redirect.*(forbidden|not permitted|invalid|blocked)|forbidden.*redirect|redirection loop'
negative index 'hash sum mismatch'
cp /input/switch /run/snapshot
negative unknown 'NO_PUBKEY|missing key|not bound|not available|no public key'
cp /input/new /run/snapshot
refresh
echo payload >/run/mode
if apt-get -o Acquire::Retries=0 -y install station-demo >/run/rejected 2>&1;then exit 1;fi
grep -i 'hash sum mismatch' /run/rejected || { cat /run/rejected;exit 1; }
if dpkg-query -W station-demo;then exit 1;fi
echo PASS-reject-package
echo valid >/run/mode
apt-get -y install station-demo
apt-mark hold station-demo
cp /input/overlap /run/snapshot
refresh
apt-get -y --only-upgrade install wsprrypi-archive-keyring
test "$(dpkg-query -W -f='${Version}' wsprrypi-archive-keyring)" = 1~test2
cp /input/switch /run/snapshot
refresh
echo PASS-successor
cp /input/retired /run/snapshot
refresh
apt-get -y --only-upgrade install wsprrypi-archive-keyring
test "$(dpkg-query -W -f='${Version}' wsprrypi-archive-keyring)" = 1~test4
cp /input/new /run/snapshot
negative retired 'NO_PUBKEY|missing key|not available|revoked|REVKEYSIG|not bound|not live|invalid signature|not valid'
cp /input/rescue /run/snapshot
refresh
apt-mark showhold |grep -x station-demo
apt-mark unhold station-demo
apt-get -y remove station-demo
apt-get -y install insights-demo
test ! -e /usr/bin/wsprrypi
echo PASS-emergency
before=$(sha256sum "$src" /usr/share/keyrings/wsprrypi-archive-keyring.gpg)
enroll
test "$before" = "$(sha256sum "$src" /usr/share/keyrings/wsprrypi-archive-keyring.gpg)"
echo PASS-rotated-reenrollment
