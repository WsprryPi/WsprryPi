# Sourced by guest_test.sh on a fresh disposable station before application upgrade.
# Preserve the real APT hook and stop only after dpkg completed its unpack.
state(){
 python3 /input/station_state_probe.py |grep -E '^(metadata|records|record_versions)'
}
state >/run/seed
if grep -qw nativefault /proc/cmdline;then
 # Force a backup-link failure at a non-executable dpkg destination. Keep the signed
 # archive, package scripts, and admission records intact.
 doc=/usr/share/doc/wsprrypi-core/LICENSE.md
 mount --bind "$doc" "$doc"
 if apt-get -y install "$target" >/run/fault 2>&1;then exit 1;fi
 umount "$doc"
 grep -Ei 'LICENSE.md.*(device or resource busy|invalid cross-device link)' /run/fault || { tail -15 /run/fault;exit 1; }
 test -f /var/lib/wsprrypi-apt/transaction.json
 test "$(systemctl is-active wsprrypi)" = inactive
 echo PASS-native-unpack-error
fi
cat >/root/dpkg-unpack <<'WRAP'
#!/bin/bash
set -eu
case " $* " in
 *" --unpack "*) /usr/bin/dpkg "$@";touch /run/unpacked;exit 43 ;;
esac
exec /usr/bin/dpkg "$@"
WRAP
chmod 700 /root/dpkg-unpack
# A failed core unpack can leave the full metapackage at its new version.
# Request dependency repair and forbid the solver from removing the station.
retry=("$target")
if [[ $target == wsprrypi ]] && grep -qw nativefault /proc/cmdline;then retry=();fi
if apt-get -y --fix-broken --no-remove -o Dir::Bin::dpkg=/root/dpkg-unpack install "${retry[@]}" >/run/stop 2>&1;then exit 1;fi
test -f /run/unpacked || { tail -20 /run/stop;exit 1; }
test -f /var/lib/wsprrypi-apt/transaction.json
test "$(systemctl is-active wsprrypi)" = inactive
if grep -qw nativefault /proc/cmdline;then
 ln -s /root/no-such-input /etc/wsprrypi/ambiguous
 if dpkg --configure -a >/run/configure 2>&1;then exit 1;fi
 tail -10 /run/configure
 test -f /var/lib/wsprrypi-apt/transaction.json
 test "$(systemctl is-active wsprrypi)" = inactive
 unlink /etc/wsprrypi/ambiguous
 echo PASS-native-configure-error
fi
dpkg --configure -a
test ! -e /var/lib/wsprrypi-apt/transaction.json
state |cmp /run/seed -
systemctl is-active wsprrypi
echo PASS-interruption
for action in remove purge;do
 python3 -IB /usr/local/lib/wsprrypi-apt/enrollment.py remove-station
 test ! -e /usr/bin/wsprrypi
 if [[ $action == purge ]];then apt-get -y purge wsprrypi-core wsprrypi-web wsprrypi;fi
 state |cmp /run/seed -
 apt-get -y install "$target"
 state |cmp /run/seed -
 systemctl is-active wsprrypi
 test -z "$(dpkg --audit)"
 echo PASS-"$action"-return
done
