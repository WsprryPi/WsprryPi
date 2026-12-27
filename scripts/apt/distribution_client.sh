#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
repo=$1
tag=$2
# Historical revision 7 download replay only.
[[ $tag == apt-20261224.1 ]]
[[ -f /.dockerenv && $repo == /tmp/apt-test && ! -e /sys/class/net/eth0 ]]
for suite in bookworm trixie; do
 for arch in arm64 armhf; do
  for components in main "main testing" "main testing development"; do
   dir=$(mktemp -d)
   chmod 755 "$dir"
   mkdir -p "$dir/lists/partial" "$dir/download"
   chown _apt "$dir/download"
   cd "$dir/download"
   opts=(-o Acquire::https::CaInfo="$repo/cert" -o Acquire::Retries=0 -o APT::Architecture="$arch" -o Dir::Etc::sourcelist="$dir/source.list"
         -o Dir::Etc::sourceparts=- -o Dir::State::lists="$dir/lists" -o Dir::State::status=/dev/null
         -o Dir::Cache::pkgcache="" -o Dir::Cache::srcpkgcache="" -o APT::Update::Error-Mode=any)
   echo "deb [arch=$arch signed-by=$repo/test.gpg] https://127.0.0.1:$3 $suite $components" >"$dir/source.list"
   apt-get "${opts[@]}" update
   if [[ $components == main ]]; then
    candidates=$(apt-cache "${opts[@]}" madison wsprrypi-core wsprrypi-web wsprrypi)
    test -z "$candidates"
   else
    for pkg in wsprrypi-core wsprrypi-web wsprrypi rp1-gpclk-dkms picotool wsprrypi-archive-keyring; do
     apt-get "${opts[@]}" download "$pkg" >"$dir/download.log"
     file=$(basename "${pkg}"_*.deb)
     cmp "$file" "$repo/downloads/$tag/${file/\~rc./.rc.}"
    done
    test "$(dpkg-deb -f wsprrypi-core_*.deb Architecture)" = "$arch"
    for pkg in wsprrypi-core wsprrypi-web wsprrypi; do
     test "$(dpkg-deb -f "${pkg}"_*.deb Version)" = "4.0.0~rc.2.7-1+$suite.7"
    done
    test "$(dpkg-deb -f rp1-gpclk-dkms_*.deb Version)" = "2.0.6-1"
   fi
   echo PASS "$suite $arch $components"
  done
 done
done
