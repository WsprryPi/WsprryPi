# SPDX-License-Identifier: MIT
# Shared post-install checks for the disposable signed-feed guests.
test -z "$(dpkg --audit)"
test -x /usr/bin/wsprrypi
/usr/bin/wsprrypi --backend simulated --version
dpkg-query -L wsprrypi-core |grep '/wsprrypi.service'
if [[ $target == wsprrypi-core ]];then test ! -e /usr/lib/systemd/system/wsprrypi-web.service;fi
test ! -d /var/lib/dkms/rp1-gpclk
python3 - "$target" <<'PYEND'
import json,sys,pathlib
P=pathlib.Path
hashes={x.split()[0] for x in P('/run/fetched').read_text().splitlines()}
for name in ('wsprrypi-core','rp1-gpclk-dkms','picotool') + (() if sys.argv[1]=='wsprrypi-core' else ('wsprrypi','wsprrypi-web')):
 import subprocess
 version=subprocess.check_output(['dpkg-query','-W','-f=${Version}',name],text=True)
 arch=subprocess.check_output(['dpkg-query','-W','-f=${Architecture}',name],text=True)
 f=P('/input/feed/snapshots')/P('/input/new').read_text().strip()/'inventory.json'
 inventory=json.loads(f.read_text())
 tag=inventory['release_tag']
 expected={i['sha256'] for i in inventory['packages'] if i['file']==f'pool/{tag}/{name}_{version}_{arch}.deb'}
 assert len(expected)==1 and expected<=hashes,(name,version,arch)
 print('PASS-bytes',name,version,arch,*expected)
PYEND
if grep -qw hooks /proc/cmdline;then
 # Replay distribution DKMS hooks only on the inactive synthetic station.
 # This does not install a new kernel or qualify an eligible RP1 module.
 abi=$(uname -r)
 before=$(sha256sum /usr/bin/wsprrypi /var/lib/wsprrypi-apt/enrollment.json)
 for hook in /etc/kernel/postinst.d/dkms /etc/kernel/header_postinst.d/dkms;do
  test -x "$hook"
  "$hook" "$abi"
  test ! -d /var/lib/dkms/rp1-gpclk
  /usr/sbin/dkms status >/run/dkms-status
  if grep -i rp1 /run/dkms-status;then exit 1;fi
  if grep -i rp1 /proc/modules;then exit 1;fi
  test -z "$(find /lib/modules -name '*rp1*gpclk*.ko*' -print -quit)"
  test "$before" = "$(sha256sum /usr/bin/wsprrypi /var/lib/wsprrypi-apt/enrollment.json)"
  echo PASS-hook "$hook" "$abi"
 done
fi
if grep -qw distrohooks /proc/cmdline;then
 # Only the opted-out virtual Pi 4 is eligible for this guest-only test.
 grep -aq 'Raspberry Pi 4' /proc/device-tree/model
 test ! -d /var/lib/dkms/rp1-gpclk
 before=$(sha256sum /usr/bin/wsprrypi /var/lib/wsprrypi-apt/enrollment.json)
 dpkg-query -W 'linux-image-*' 'linux-headers-*' || true
 # Bookworm armhf cannot satisfy the v8 headers' native gcc-12:arm64
 # dependency from Raspbian. Use its Pi 4 armhf image/header pair.
 flavour=rpi-v8
 if [[ $VERSION_CODENAME == bookworm && $arch == armhf ]];then flavour=rpi-v7l;fi
 apt-cache policy "linux-image-$flavour" "linux-headers-$flavour"
 image=$(apt-cache depends "linux-image-$flavour" |awk '/Depends: linux-image-[0-9]/{print $2;exit}')
 header=$(apt-cache depends "linux-headers-$flavour" |awk '/Depends: linux-headers-[0-9]/{print $2;exit}')
 test -n "$image" && test -n "$header"
 # A mixed armhf system can resolve both packages with :arm64.
 abi=${image#linux-image-}
 test "$header" = "linux-headers-$abi"
 abi=${abi%:*}
 apt-get -y --no-install-recommends --no-remove --reinstall install "$header" "$image" >/run/kernel 2>&1 || { tail -24 /run/kernel;exit 1; }
 grep -E 'Setting up linux-|dkms|DKMS' /run/kernel
 test -d "/lib/modules/$abi/build"
 test -z "$(dpkg --audit)"
 for hook in /etc/kernel/postinst.d/dkms /etc/kernel/header_postinst.d/dkms;do
  "$hook" "$abi"
  test ! -d /var/lib/dkms/rp1-gpclk
  test -z "$(find /lib/modules -name '*rp1*gpclk*.ko*' -print -quit)"
  if grep -i rp1 /proc/modules;then exit 1;fi
  test "$before" = "$(sha256sum /usr/bin/wsprrypi /var/lib/wsprrypi-apt/enrollment.json)"
  echo PASS-distribution-hook "$hook" "$abi"
 done
fi
