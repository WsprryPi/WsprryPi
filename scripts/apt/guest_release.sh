# SPDX-License-Identifier: MIT
# Sourced by guest_test.sh in a disposable guest with an RC-only test archive.
test -z "$(policy wsprrypi-core)"
echo PASS-stable
if grep -qw developer /proc/cmdline;then
 # Install the final provider before taking holds. Any later dpkg change
 # invalidates hold ownership and must prevent automatic unhold.
 cp /input/provider /run/snapshot
fi
enroll --channel testing
refresh
target=wsprrypi
profile=full
if grep -qw profile=core /proc/cmdline;then target=wsprrypi-core;profile=core;fi
expected=$(cat /input/version-"$VERSION_CODENAME")
candidate=$(policy wsprrypi-core)
if grep -qw fresh /proc/cmdline;then
 test "$candidate" = "$expected"
elif grep -qw revision4 /proc/cmdline;then
 test "$candidate" = "4.0.0~rc.2.7-1+$VERSION_CODENAME.4"
else
 [[ $candidate == *"+$VERSION_CODENAME.local"* ]]
fi
apps=(wsprrypi-core)
if [[ $profile == full ]];then apps+=(wsprrypi-web wsprrypi);fi
apt-get -o Acquire::Retries=1 -o APT::Update::Error-Mode=any update >/run/stock 2>&1 || { tail -12 /run/stock;exit 1; }
cat >/etc/apt/apt.conf.d/99capture <<'HOOK'
DPkg::Pre-Install-Pkgs { "xargs -r -d '\n' sha256sum >>/run/fetched"; };
HOOK
if grep -qw fresh /proc/cmdline;then
 if grep -qw negatives /proc/cmdline;then source /input/guest_trust.sh;fi
 if grep -qw bootstrap /proc/cmdline;then
  install_command=(python3 -EsB /usr/local/lib/wsprrypi-apt/enrollment.py fresh-install --profile "$profile")
 else
  install_command=(sudo apt install -y "$target")
 fi
 "${install_command[@]}" >/run/install 2>&1 || { tail -20 /run/install;exit 1; }
elif grep -qw developer /proc/cmdline;then
 tool=(python3 -EsB /usr/local/lib/wsprrypi-apt/enrollment.py)
 "${tool[@]}" developer-install --profile "$profile" --version "$candidate" --hold
else
 apt-get -y install "$target=$candidate" >/run/install 2>&1 || { tail -20 /run/install;exit 1; }
fi
test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" = "$candidate"
if ! grep -qw fresh /proc/cmdline;then
 if ! grep -qw developer /proc/cmdline;then
  test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.5-1
  verify_provider_bytes 2.0.5-1
 fi
 state(){ python3 /input/station_state_probe.py |grep -E '^(metadata|records|record_versions)'; }
 if grep -qw schedulecase /proc/cmdline;then
  release_version=$expected
  old=$candidate
  source /input/guest_schedule.sh
  for app in "${apps[@]}";do test "$(dpkg-query -W -f='${Version}' "$app")" = "$release_version";done
  exit 0
 fi
 state >/run/start
 if ! grep -qw developer /proc/cmdline;then
  cp /input/provider /run/snapshot
  refresh
  before=$(sha256sum /usr/bin/wsprrypi)
  apt-get -y --only-upgrade install rp1-gpclk-dkms
  test "$before" = "$(sha256sum /usr/bin/wsprrypi)"
  test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" = "$candidate"
  test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.6-1
  verify_provider_bytes 2.0.6-1
  echo PASS-provider
 fi
 cp /input/new /run/snapshot
 refresh
 test "$(policy wsprrypi-core)" = "$expected"
 if grep -qw servicepolicy /proc/cmdline;then
  old=$candidate
  hash=$(sha256sum /usr/bin/wsprrypi)
  source /input/guest_policy.sh
 fi
 if grep -qw developer /proc/cmdline;then
  for app in "${apps[@]}";do apt-mark showhold |grep -Fx "$app";done
  "${tool[@]}" developer-return --profile "$profile" --version "$expected"
  for app in "${apps[@]}";do if apt-mark showhold |grep -Fx "$app";then exit 1;fi;done
  echo PASS-developer-return
 elif grep -qw interrupt /proc/cmdline;then
  source /input/guest_recovery.sh
 else
  apt-get -o Dir::Etc::sourcelist="$src" -o Dir::Etc::sourceparts=- -y upgrade
  echo PASS-ordinary
 fi
 state |cmp /run/start -
else
 echo PASS-fresh
fi
for app in "${apps[@]}";do test "$(dpkg-query -W -f='${Version}' "$app")" = "$expected";done
test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.6-1
verify_provider_bytes 2.0.6-1
if grep -qw servicepolicy /proc/cmdline;then
 source /input/guest_verify.sh
 source /input/guest_postcheck.sh
 echo PASS-release
 return
fi
systemctl is-active wsprrypi
systemctl is-active wsprrypi-maintenance
if [[ $profile == full ]];then systemctl is-active wsprrypi-web;fi
pid=$(systemctl show -p MainPID --value wsprrypi)
test "$pid" -gt 1
apt-get -y --reinstall install "${apps[@]}" >/run/reinstall 2>&1 || { tail -20 /run/reinstall;exit 1; }
test "$pid" = "$(systemctl show -p MainPID --value wsprrypi)"
echo PASS-reinstall
source /input/guest_verify.sh
source /input/guest_postcheck.sh
echo PASS-release
