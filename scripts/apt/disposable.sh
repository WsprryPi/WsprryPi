#!/bin/bash
# SPDX-License-Identifier: MIT
# Fixture-only. Never run this builder with real credentials or a public endpoint.
set -euo pipefail
[[ -f /.dockerenv && ${GNUPGHOME:-} == /keys && $(stat -f -c %T /keys) == tmpfs ]]
[[ -z $(ls -A /keys) && ! -e /out/vm && ! -e /sys/class/net/eth0 ]]
cd /out
sha256sum -c reviewed.sha256
sha256sum inputs/*.deb | sort | diff - <(sort reviewed.sha256)
# Use only staged copies matching the independent review, even if inputs
# change while the test credentials are being created.
mkdir -p vm/input
uid='Disposable APT test <test@example.invalid>'
gpg_test(){ gpg --batch --pinentry-mode loopback --passphrase '' "$@"; }
gpg_test --quick-gen-key "$uid" ed25519 cert 10y
fingerprints(){ gpg --with-colons -k | awk -F: '$1=="fpr"{print $10}'; }
primary=$(fingerprints)
gpg_test --quick-add-key "$primary" ed25519 sign 2y
gpg_test --quick-add-key "$primary" ed25519 sign 700d
fingerprints > roles
gpg --export "$primary" > test.gpg
python3 /src/scripts/apt/test_packages.py inputs test.gpg
python3 - <<'PY'
import json,hashlib,pathlib
p=pathlib.Path
fp,a,b=p('roles').read_text().splitlines()
pins={name: digest for digest, name in (line.split() for line in p('reviewed.sha256').read_text().splitlines())}
providers={'rp1-gpclk-dkms_2.0.5-1_all.deb':'d086c95da5c785f4ceef0b732d2f27213b7a695bc0b51747848e73956fb600fd',
           'rp1-gpclk-dkms_2.0.6-1_all.deb':'11944bde8f91903333ea523368235c9a09dcffc84ea04e32d1b8659dbe059325'}
if {p(n).name:d for n,d in pins.items() if p(n).name.startswith('rp1-gpclk-dkms_')} != providers:
 raise ValueError('expected the two reviewed provider archives')
for stage in ['old','provider','new','emergency']:
 packages={}
 for f in p('inputs').glob('*.deb'):
  if stage in ('old','provider') and '179752839' in f.name:continue
  if f.name in providers and (stage=='old') != (f.name=='rp1-gpclk-dkms_2.0.5-1_all.deb'):continue
  if f.name.startswith(('station-demo_', 'insights-demo_', 'wsprrypi-archive-keyring_')):
   packages[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
  else:
   packages[f.name]=pins[str(f)]
 p(stage+'.json').write_text(json.dumps(dict(release_tag="apt-1-"+stage,primary=fp,signer=b if stage=='emergency' else a,authorized=True,packages=packages),sort_keys=True))
PY
for name in old provider new emergency;do
 signer=$(sed -n '2p' roles);if [[ $name == emergency ]];then signer=$(sed -n '3p' roles);fi
 python3 /src/scripts/apt/candidate.py inputs vm/input/feed $name.json "$(head -1 roles)" "$signer" >vm/input/$name
done
cp test.gpg roles inputs/wsprrypi-archive*.deb vm/input/
WSPRRYPI_TEST_ARCHIVE=/out python3 /src/scripts/apt/candidate_test.py -v
python3 /src/scripts/apt/rehearsal.py /out
cp inputs/wsprrypi-archive-keyring_1~test4_all.deb vm/input/repair.deb
(cd vm/input && sha256sum repair.deb >repair.sha256)
