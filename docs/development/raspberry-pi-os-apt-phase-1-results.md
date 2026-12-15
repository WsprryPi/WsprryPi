# Phase 1 — APT transaction order and station ownership

### 3b SD card moves and clones

✅ 2026-12-15. The local ARM64 candidate uses the board serial separately from the installation identity. On a changed board, Setup offers a protected confirmation with Transmit off and Enable on Boot set to Never. No transmission or RF test is authorized. The physical sequence uses one Trixie 64-bit card and the script installer with a local binary, independent of APT delivery.

| Step | Test | Result |
| --- | --- | --- |
| 1 | Install and configure on Pi 4 | ✅ Pi 4B Rev 1.1. The installed executable and web scripts matched the candidate. The recorded board matched the hardware serial. GPIO4, Transmit off, Enable on Boot Never. |
| 2 | Reboot Pi 4 | ✅ New boot ID, same board and settings, ready without a board warning, no scheduling or transmission. |
| 3 | Move to Pi 5 | ✅ Pi 5B Rev 1.1, same root filesystem, different board, Pi 4 marker retained. Setup proposed RP1 without rewriting GPIO4. Both an ordinary save and confirmation with the provider missing returned HTTP 400. |
| 4 | Confirm compatible Pi 5 output | ✅ Reinstalled the same candidate on the Pi 5 to provision RP1 2.0.1-1. The hold survived installation. Chrome’s Confirm board and save recorded the Pi 5, and Setup returned to ready with RP1 GPIO4 inhibited, Transmit off, and Enable on Boot Never. |
| 5 | Return to Pi 4 | ✅ Original Pi 4 serial and card, new boot, confirmed marker still Pi 5. The stored configuration and recovery draft matched the Pi 5 hash. Chrome showed the saved RP1 backend as unavailable and offered GPIO and Si5351. Left unconfirmed with transmission off. |

The return boot also exposed a failed ancillary unit. The installed Pi 5 reconciliation worker rejected the provider binding on the Pi 4. The local correction skips automatic route reconciliation on known pre-RP1 SoCs. All 69 runtime reconciliation tests passed. Running the corrected worker directly on the returned Pi 4 produced `not-applicable` with no configuration change. On 2026-12-15 the startup installer deployed the corrected worker (SHA-256 `cbd5a761c55706ba36f7b378d8834700fcad479e4f40cfa88cdb4aad52c53878`) and verified its ownership receipt. On wspr4 Pi 4 boot `cc6ae2b5-d7bb-4aea-954a-ac1db56aa43e`, `wsprrypi-rp1-reconcile.service` logged `not-applicable` and exited 0 with no failed units. No RP1 module or device node was present. The saved settings and recovery draft matched the Pi 5 configuration hash below. Setup remained editable in board-change recovery, with the Pi 5 marker preserved, Transmit off, and Enable on Boot Never. No RF or electrical behavior was tested.

Before Pi 5 confirmation, the only draft change was the proposed backend. After confirmation, the sorted stored configuration SHA-256 was `84213f1af34d9872c4035bd1d444b52e58217ca99d2b24c3e8aac11e881d9415`. Comparing both SQLite snapshots showed only the approved backend change and equivalent JSON numbers such as `0.0` serialized as `0`.

The Pi 4 candidate on top of `215abfcc` had executable SHA-256 `4b841da03eb6647a36dbbbbda41f9649fadc551bf5ff31f54fe56cd2dca0985f`. The sorted recovery draft SHA-256 was `2462d1ed7bf8867182a4926dc7be48b3235a68be583bc364288e88276afceb4f` both before and after reboot. ARM64 policy checks covered matching, different, unavailable, and malformed serials, missing hardware, and unsupported outputs. Managed host, runtime, simulated main, and Chromium Setup tests passed. Desktop and mobile board review renders were inspected.

## Phase 2A replacement station qualification

The published-release acceptance record at `/private/tmp/pi2a.kzabf3/verified1/acceptance.json` identifies WsprryPi `05c46b338f9266964fd31c94cf999176666cd57f` and RP1-GPCLK-DKMS `8a724016587a3ecccf038ee26067c01c15c8473f`. Publication verification passed. All seven asset hashes were checked again against the retained release. The separate [Phase 2A](raspberry-pi-os-apt-phase-2a-prompt.md) provider lifecycle evidence in `/private/tmp/rp1-step1.YQQRCY` covers 69 obligations in 25 scenarios and 16 platform runs. The results below apply to the same application revision with local fixture changes. Phase 3 remains held pending independence and retirement.

| Input | SHA-256 of the Debian archive | Use |
| --- | --- | --- |
| `2.0.0~0-1` | `83569b9c4ce605f61cf9a55028c727600456107d6489d2e8d6baad60ef3294c2` | Synthetic predecessor for the first managed handoff only |
| `2.0.0-1` | `348b9fbce0425630fcd17b104d3328577653fecb313e8de0314beb0000b541ad` | Published first successor, application-only retention, and stable installer migration baseline |
| `2.0.1-1` | `0ada001ab1de24a6147e816c0eda36d6fd7eeaccf1b118fb7745d4cdf9596496` | Step 1 test successor for completed-ticket rollover and migration. The disposable source object `17012b0f530ae19b316456257f9fa881c066bab5` changes only the version header. No release or production pin exists for this fixture. |

The guest discards the image's unowned 1.1.1-1 package before setup. No historical ownership transfer is implied. Stable receipt validation correctly rejected the synthetic prerelease as an installer migration baseline. The installed package tests use disposable signed APT sources, real dpkg, systemd, committed SQLite WAL, and DKMS builds for 6.18.50+rpt-rpi-2712 and v8. Board identity, device effects, module recovery, GitHub transport, and application scheduling hardware are modeled. The station packages are ordering fixtures. Actual published provider verification is independent of the modeled successor.

| Decision | Evidence in the isolated ARM64 runs |
| --- | --- |
| D01, D04, D06 | Direct APT and dpkg retries, unattended-upgrades, application-only retention, provider-only and joint updates, interrupted unpack and configuration, and completed-ticket rollover. The native enrollment runs separately exercise fresh, application-only, and combined ordering with an opted-out provider, modeled systemctl, native process identities, and a linked maintenance worker. |
| D02, D03 | Enabled and disabled scheduling, both boot policies, interrupted slots, subsequent simulated eligibility, repeated release interruptions, the release gap across reboot, acceptance, grant, readiness, and stale acknowledgement. |
| D05, D10 | Busy GPIO correction through reboot with the same pin, GPIO20, clear, or external output. Stop and edits during takeover and retry supersede the snapshot. |
| D07 | Fresh, GPIO4, GPIO20, cleared, disabled, and Si5351 states. Application-first, driver-first, and joint migration include scheduled and interrupted cases. |
| D08, D09 | Module-related reboot holds for both policies, repeated pending checks, post-boot reconciliation, and station-warning browser tests. |
| D11–D13 | Bounded retry and terminal outcomes, service policies, preservation of an unrelated failed unit, and distinct package and restoration failures. |

The additional installed-station browser run used two Chrome profiles with the local PHP interface and a proxy to the guest web service. At upgrade, recovery, and restoration, both profiles exposed all six Setup tabs. The desktop saved repeat intervals 2, 3, and 4. The disconnected mobile profile retained drafts 99, 98, and 97. Si5351 was observed during restoration before returning to GPIO4. Some route requests returned HTTP 409, and clear was unavailable while already neutral. The guest finished off with interval 4. This run began the browser interactions with transmission already suspended. Separate guest cases exercise Stop and accepted route corrections. Synthetic DOM edits did not reproduce trusted input, so the draft checks used Chrome input events. The browser driver resumed at the upgrade checkpoint after correcting a result-field lookup.

The first runs exposed stale receipt and version assumptions, incomplete mock release metadata, writable source caches across reboots, a deleted-inode check on identical reinstall, and an undefined variable after busy correction. The revised fixture checks PID, executable path, and bytes for an identical reinstall. Other replacements still require the installed inode. Enrollment now checks the actual lost-hold diagnostic and uses a native executable for the process check. Setup failures included missing board data, an opt-out applied after registration, and a worker linked against unavailable GPIO libraries. Final ordering tests model Pi 5, opt out before installation, and use the simulated-only worker. Guest warnings include missing optional depmod indexes, unsigned test modules, hostname resolution, and unsupported automounts. Injected failures are expected only within their recovery assertions.

### Step 2 reproduction and evidence

Local evidence is temporary. From the APT checkout, use the retained inputs below. The preparation command needs a new output path. It creates the synthetic Git object only in a disposable clone. For a new runner, mount the generated previous and successor directories at `/previous` and `/successor`, the original release checkout at `/release`, and the successor source at `/provider` for driver, migration, provider, and combined scenarios. Use the release checkout at `/provider` otherwise. Mount the release assets and predecessor at `/candidate` and `/baseline`. The runner also requires the original station, schedule, and unattended-upgrade inputs.

```sh
export T=/private/tmp/wspr-2a-step2.lmkm2w R=/private/tmp/rp1-step1.YQQRCY
export D=/private/tmp/pi2a.kzabf3 E=/Users/lbussy/Release-Evidence/RP1-GPCLK-DKMS/2.0.0-1/8a724016
export f=docs/development/apt-phase-1-fixture
python3 -B "$f/prepare_station_inputs.py" "$D/provider" "$E/assets" "$E/evidence/synthetic-predecessor" "$R/upgrade-b/candidate" "$T/rebuilt"
python3 -B "$f/completed_ticket_probe.py" "$D/provider/scripts"
bash "$T/compile"
bash "$T/recovery-compile"
bash "$T/enroll"
bash "$T/recheck" driver-apt
RP1_DKMS_SOURCE="$D/provider" bash "$T/tests"
bash "$T/offline"
python3 -B "$T/assess.py"
```

The 51 named scenarios in `$T/cases` passed, including 22 migrations. The `run` driver starts fresh guests. The `fast` driver replays isolated copies of the post-takeover disk from `snaprun provider` for provider and combined variants. The last entry per name in `results` followed by `final.results` identifies the reviewed run. Earlier failed attempts are excluded. The audit requires zero status, a scenario-specific terminal marker, power down, and no traceback, panic, or guest failure marker. The browser evidence is in `live/{upgrade,recovery,restore}.json`, `live/job.result`, `live/client.log`, and `live/log`. It used `bash "$T/browser" provider-on-Always-retry` with the separate model built by `live/compile`. The offline ARM64 suite reported 424 unittest cases including four skips. The seven local Python suites reported 160 cases including 14 platform skips. The UI unit suite, five browser suites, `node tests/setup_startup_browser_test.js --concurrent`, and `node tests/rp1_route_ui_test.js` passed. No production, hosted CI, physical Pi, live GPIO, or RF changes or qualification are implied.

The independent fresh `driver-apt` rerun with regenerated inputs passed through three guest reboots and powered down cleanly. The audit rejected altered packages, manifests, tag references, checksums, duplicate release assets, and an incorrect source revision. The local `assessment.json` evidence index has SHA-256 `c63c4fb0b5e7e0ad8868b09b52e4148afe6e2e461b657b6aa89784907718d8af`. The audit reuses recorded runs. The setup list render review covered light desktop at 1440 px and dark mobile at 390 px. Longer device names can be clipped in the narrow list. No UI source changed.

## Phase 2A Step 3 independence review

December 14, 2026. WsprryPi `devel` passed the clean-checkout independence checks with the replacement provider. A subsequent adversarial review identified local corrections to bootstrap and acceptance. The [retirement record](#2a53-retirement) documents the subsequent decision.

### Initial replacement inputs and checks

- Fresh HTTPS clones of WsprryPi `004ad323924818bc26d550c9ed73ded631158945`, RP1-GPCLK-DKMS `v2.0.0` at `8a724016587a3ecccf038ee26067c01c15c8473f`, and provider main `5b830fc5bf8e3ffa80342dabebab0ad3171fa6db` used an isolated Git configuration, no redirects, and no object alternates. A second run denied all three obsolete Git URL spellings. Each negative probe failed locally before network access. Production automatic bootstrap selected the pinned commit in both runs.
- All seven GitHub assets matched the retained release byte for byte. `scripts/maintainer/accept_rp1_release.py --release --verify-publication --release-tag v2.0.0` passed with the fresh release, provider, and consumer inputs. The [consumer workflow](https://github.com/WsprryPi/WsprryPi/actions/runs/49185663731) and [provider workflow](https://github.com/WsprryPi/RP1-GPCLK-DKMS/actions/runs/49280308352) recorded 29 and four successful jobs on the respective branch commits. These are existing hosted results. A second release-profile acceptance run passed offline using only the denied-run source trees, test tools, and downloaded assets. Hosted CI ran without the local network restrictions.
- With Docker networking disabled, `make -C src ci-installer-offline-test php2shell-test rp1-gpclk-dkms-installer-test rp1-release-acceptance-test rp1-gpclk-diagnostics-test rp1-gpclk-update-contract-test RP1_PROVIDER_SOURCE=/provider SUDO=` and the Python CI graph, installer bootstrap, APT retry, reboot, and runtime reconciliation suites reported 424 cases, including four skips.
- Two ARM64 guests ran with no virtual NIC and no Docker network. The simulator matched SHA-256 `e3310a92da92a8852acff113f208e257ed6158a57a7129ebef741d18b4fe4421`. All three package hashes matched the Step 2 table. The base image discards its unowned 1.1.1 package before the test. `run-populated.sh driver-apt` passed interrupted recovery across three reboots with idle handback and transmission disabled. `run-populated.sh combined-on-Always-retry` passed the deliberate split after provider unpack, retry, and restoration of the previously enabled simulated schedule. Both guests reached their expected terminal markers and powered down cleanly. Neither used real hardware.
- The initial locally edited qualification harness based on `72fd8c0a` passed 38 prepared-release tests and accepted both clean provider trees. Its canonical adapter built and validated an unpublished release-profile candidate from provider main with the existing version in a disposable directory. The first two attempts rejected a read-only consumer mount with different Git ownership. A byte-checked copy owned by the unprivileged builder (UID 65534), mounted read-only with networking disabled, passed. This exercises release preparation without advancing the tag or publishing a second package.
- Provider `make docs-check` and the locally edited operator documentation based on `1b7170d5` built successfully with strict Sphinx checks. All 66 rendered operator pages passed the local file-link and obsolete URL checks. Historical source links resolve against the imported commits. Historical release assets and workflow run numbers refer to retained records. No historical release is assumed to exist on the replacement repository.

### 2A.5.2 post-merge reassessment

- Fresh clones used [WsprryPi devel `3a6dbda6`](https://github.com/WsprryPi/WsprryPi/actions/runs/49286378209), [harness devel `d56cc05b`](https://github.com/WsprryPi/WsprryPi-Qualification-Harness/actions/runs/49286307313), [operator docs devel `4d6d36ca`](https://github.com/WsprryPi/WsprryPi-Docs/actions/runs/49286312061), and [provider main `5b830fc5`](https://github.com/WsprryPi/RP1-GPCLK-DKMS/actions/runs/49280308352). The recorded workflows passed 29, three, one, and four jobs respectively. These hosted runs cover the committed revisions. They ran outside the local denial environment.
- Fresh automatic bootstrap and published-release acceptance selected `v2.0.0` at `8a724016587a3ecccf038ee26067c01c15c8473f`. All seven assets matched retained hashes. A separate publication check restricted Python HTTP requests to the replacement API, release downloads, and GitHub asset hosts. A provider documentation build and all 66 rendered operator pages passed local link checks.
- The local corrections reject a stored foreign origin even if Git displays the replacement, reject a rewrite before clone even inside a repository with conflicting local settings, and stop Git HTTP and metadata API redirects. Loopback probes observed no request to the substitute destination. The installer and consumer acceptance suites passed 30 and 23 tests respectively. The offline suite above reported 429 cases including four macOS and Windows skips. The harness passed 39 prepared-release cases.
- The patched acceptance tool used the clean merged consumer as a separate input. The harness built an unpublished candidate from provider main and accepted it under UID 65534 with networking disabled and the original read-only consumer mount. Only the exact explicit Git trust entry for that mount passes through the consumer check. The test supplied the local tool separately until integration. It did not change the published release or tag.
- Two disconnected ARM64 guests repeated `driver-apt` and `combined-on-Always-retry` with the same verified package and simulator hashes. The direct case recovered across three reboots with transmission disabled. The combined case verified the split after unpack, retried, and restored the prior simulated schedule. Both powered down cleanly. These runs used staged inputs and the first patch revision. The final bootstrap and acceptance changes were exercised separately. No physical Pi, GPIO, or RF qualification occurred.
- Two final evidence reviews passed, including separate bootstrap, restricted publication, offline regression, and preparation runs against the final tools. Both reviews used the same completed guest pair. The temporary evidence index `/private/tmp/independence-review.fUSYXmuk/review.sha256` contains 48 entries and has SHA-256 `46fefadb605d7fb3f34fad8f7e662699a1e7bf5e05d4aba6baf9bddbe11e46ee`.
- This checkpoint covered local patches. The [post-deletion verification](#2a54-post-deletion-verification) covers the committed revisions from fresh clones.

### 2A.5.3 retirement

On 2026-12-14, the maintainer authorized deletion of `WsprryPi/RP1-GPIO-CLK-DKMS` (1447332749). Immediately before deletion, both public repository IDs and all advertised refs matched the verified recovery copies. GitHub confirmed deletion. The public [replacement](https://github.com/WsprryPi/RP1-GPCLK-DKMS) (1334244961) retains both histories. The eight imported tag targets are preserved, with `v1.0.0` and `v1.0.1` suffixed `-conflict` and `v1.1.0` through `v1.1.5` unchanged.

The maintainer recovery directory `~/Release-Evidence/RP1-GPCLK-DKMS/phase-2a-recovery-20261214` contains the two original bundles, a current replacement bundle, release files, and issue #1 closure evidence. All three restores passed strict Git integrity and ref comparison. Both manifests passed again before deletion (101 original and 15 supplemental entries). Historical GitHub URLs and hosted workflow history are unavailable. Keep these recovery inputs for earlier installations.

### 2A.5.4 post-deletion verification

On 2026-12-14, authenticated API requests by old name and ID and the old public page returned 404. Git reported the repository missing. All replacement refs matched the archive. Fresh HTTPS clones used isolated Git configuration, disabled redirects, and no object alternates.

- The installer’s production `auto` bootstrap and the workflow reference check independently selected the [published v2.0.0](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.0) commit in the [station qualification](#phase-2a-replacement-station-qualification). All seven fresh assets matched the archive byte for byte. Restricted `accept_rp1_release.py --release --verify-publication --release-tag v2.0.0` passed.
- WsprryPi `devel` at `bfb8d356` intentionally skipped CI. Its Git tree exactly matched [e66fafc7, 29 successful jobs](https://github.com/WsprryPi/WsprryPi/actions/runs/49356657801). The existing [provider run](https://github.com/WsprryPi/RP1-GPCLK-DKMS/actions/runs/49280308352) and [harness run](https://github.com/WsprryPi/WsprryPi-Qualification-Harness/actions/runs/49315073709) passed all four and three jobs respectively. These are checks of prior CI results.
- The offline installer, maintenance, provider, CI graph, bootstrap, APT retry, reboot, and reconciliation suites ran 429 cases with four platform skips. All 39 prepared-release tests passed on harness `53a5e1f9`. Its disconnected candidate build from provider main `5b830fc5` passed consumer validation without publication.
- Provider `make docs-check` passed after clearing a local `O` variable passed to Sphinx as a filename. WsprryPi-Docs `e898f581` built 66 HTML pages with no missing local links. The published provider crawl covered 45 pages across main, latest, and devel. Both published WsprryPi devel installation and RP1 pages linked to the replacement release.

Two disconnected ARM64 guests used the verified [station inputs](#phase-2a-replacement-station-qualification). The `driver-apt` case refused the unowned direct upgrade, recovered across three reboots with transmission disabled, and reported `DIRECT_DRIVER_VERIFIED`. The `combined-on-Always-retry` case verified custody after the deliberate split-dpkg exit 73, completed the retry, and resumed the simulated schedule. Both powered down cleanly. Guest hostname resolution warnings did not prevent recovery. These tests used real APT, dpkg, and DKMS with fixture applications and modeled hardware. Physical Pi, GPIO, and RF validation remain separate.

The downstream input is `rp1-gpclk-dkms_2.0.0-1_all.deb` from the pinned release. The installer rejects product majors below 2 and requires matching lifecycle, runtime, capability, and UAPI contracts. Automatic selection remains pinned to the exact commit. The station fixture uses an exact package dependency. Neither synthetic neighbor is a distribution candidate. The published compatibility manifest contains no qualified hardware entries. Real WsprryPi package and signed-feed qualification remain deferred.

Two evidence reviews passed, including guest completion markers and reboot counts. The final review repeated both identity checks and matched all seven GitHub asset digests. Local evidence is under `/private/tmp/2a-post.wdLHoWwc` with index `evidence.sha256` (SHA-256 `c6dea6fc01e18f23b28e4803ca72a0eba3c205e1d65e7d6fff02978cbd48a9c9`). Phase 2A is complete. Phase 3 remains on hold.

### Prerelease station transition

**Decision.** There is no supported in-place upgrade or temporary compatibility bridge from RP1 DKMS 1.x to 2.x. The [v2.0.0 release notes](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.0) contain the removal commands. The synthetic predecessor and successor exercise the 2.x lifecycle only. Eligible WsprryPi application migration remains supported.

1. Identify the application owner, provider receipt, active facade, package, and outstanding transactions. Back up settings, both SQLite stores, History, credentials, and unrelated station data consistently. Retain the matching owner tools and verified recovery archive outside the checkout.
2. Complete or recover pending work through its original owner. For a script-managed installation with the matching RC.2.2 helper, run `sudo python3 -I scripts/rp1_gpclk_dkms_install.py prepare-runtime-removal` from the WsprryPi checkout, then run `sudo python3 -I scripts/rp1_gpclk_dkms_install.py remove --remove true` only on success. These operations keep WsprryPi installed. The full `ACTION=uninstall` workflow also removes the application and its configuration. Require authenticated local provider tools and verified absence. Stop on mixed, unknown, modified, or incomplete ownership. Do not rewrite receipts, redirect the old repository, or force package removal.
3. For a standalone APT-installed 1.x package, retire any owned runtime deployment and verify module and endpoint absence, run the installed package removal preflight, then review the simulated APT removal before removing only `rp1-gpclk-dkms`. For an enrolled managed station, use the owning recovery and retirement workflow. A script-managed installation can also appear in APT.
4. Require the owner to prove provider absence and transmission disabled before clean installation with the replacement pin. Verify preserved data and keep transmission off. Eligible application-only takeovers retain their existing migration path.
4. The read-only wspr5 check found script-owned `1.1.2-1`, completed inhibited and neutral records, and no APT handoff. All eight retained files matched facade `40d541eb831b4d0d8fd308f43c7d4b3c9f8bb82a78fd6a63ae030dad13a8f701`. The installed client matched WsprryPi `d70bba95` and its provider entrypoint matched the imported v1.1.2 source. A dispatch test with mocked provider responses and blocked bootstrap selected local removal for the retained status contract and stopped when that field was absent. This is recovery evidence only. No station removal, installation, service change, GPIO, or RF test occurred.

### Provider-only removal qualification

On 2026-12-14, four offline ARM64 QEMU guests ran the [published removal procedures](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.0) against populated WsprryPi stations. Each guest verified provider absence, restarted WsprryPi without the provider, installed the published `2.0.0-1` package through the provider lifecycle API, and restarted WsprryPi again.

| Original owner | 1.1.2-1 | 1.1.5-1 |
| --- | --- | --- |
| WsprryPi script, matching RC.2.2 removal helper | PASS, 8 checkpoints | PASS, 8 checkpoints |
| Standalone APT, installed preflight and removal preview | PASS, 6 checkpoints | PASS, 7 checkpoints |

All 29 checkpoints matched each guest's baseline executable, service units, application records, migrated settings backup, device credentials, authority, and History records. SQLite integrity checks passed. GPIO4 remained selected and transmission stayed disabled. Only `rp1-gpclk-dkms` was removed. Direct removal preflight refused both managed installations. The standalone 1.1.5 preflight also refused a conflicting controller record and left it intact.

The guests ran real systemd, APT, dpkg, and DKMS with a simulated transmitter and neutral runtime. Provider verification selected the built `6.18.50+rpt-rpi-2712` kernel under the Debian guest kernel. DKMS reported the new provider installed for both 2712 and v8 targets. The 1.1.5 tests also checked both modules' versions with `modinfo` on both targets before removal and after installation. These tests exclude active-route teardown, loaded modules, physical hardware, and RF.

### Remaining retirement dependencies

- The prior inventory covered advertised branches, local worktrees, and selected Pico and Insights refs. The support-intake and Feld research branches retained historical references. Check the disposition of any still-used branches before retirement.
- WsprryPi, the harness, and operator docs now use the replacement on the tested `devel` revisions. Remaining references in the reviewed trees cover historical RC and fixture attribution, the retirement target, imported source provenance, and rejection tests. The previous branch inventory also identified `codex/rc.1-prep` references outside these revisions.
- The retained inventory matched the old remote refs. All 101 archive checks passed, a file-only bundle restore passed `git fsck --full` and reproduced all 19 branch, tag, and peeled entries, and all eight historical tags retained their target commits, including the two renamed conflict tags. The v1.1.2 archive independently matched its checksums. The reproduction command rejected a modified package even with a matching replacement checksum file. Keep the verified temporary recovery inputs available and reconcile the still-open source issue #1 on kernel recovery before any deletion decision.
- Local evidence is under `/private/tmp/phase2a-independent.S2FJop`. The evidence index `evidence.sha256` has SHA-256 `5608a6712c59ef3bad2fb4e67d0ea5ad7187bc43e0cce5e5d8d6ff960986eaef`. The separate historical recovery copy is under `/private/tmp/rp1-phase2a.OZZ1osvZ/recovery/RP1-GPIO-CLK-DKMS`. No deletion or post-deletion test was performed. Phase 3 remains on hold.

## Supplemental reconciliation gate

The original Phase 2 gate passed before the replacement-provider hold. D01–D13 passed the software requirements of the [Phase 2 managed upgrade supplement](raspberry-pi-os-apt-phase-2-managed-upgrades-prompt.md). The [original reconciliation prompt](raspberry-pi-os-apt-phase-1-2-reconciliation-prompt.md) remains unchanged for digest verification. Its merge and mandatory-selection instructions are historical. Earlier results below describe their original candidates. They remain valid within their stated scope. That result applies to the earlier provider and installer pin. No new physical wspr5, service deployment, or RF qualification was attempted.

See the [published 1.1.5 station results](#published-115-station-qualification) and the [D01, D11, and D12 follow-up](#d01-d11-and-d12-guest-results) for the current supplemental status.

### Candidate and environment

Local pending merge of WsprryPi `091f943f5cfd17b3cbca125a2f81aeedd108e492` and `45a24001c035d2d0d3f5e8cf41e5a1286d5bd271` produced tree `967a703ca86977d2fa8e08fa5398c8f2d482b17a` before the supplemental fixture and documentation changes. This tree supplies the application, installer, units, and enrollment code. The binary version suffix alone identifies only the first parent. The supplemental fixtures run from the worktree.

| Input | SHA-256 |
| --- | --- |
| RP1 1.1.2-1 from `cc53e2024ccf186ff158b296817f6dad7f30bf76` | `30fd5b49902bbf7aff522d21794776dfd7fa54f4fb2f6f94f3a80ccd766f1da6` |
| RP1 1.1.4-1 and matching pre-unpack tools from `c8deaf488c1d80c5de5dfc7faec093b9a014652e` | `a7bc8732c5b6ef4151759c3520062e9e28f41155e0747b9fb135fc0f44a5a12a` |
| RC migration executable | `599851291ef24fa94b30fe6484a69c7229a8259e3cd53118afcd0888b22535c2` |
| Full-profile stripped station | `8ca67e8b3b6edf0aa6cf98e20549dee577a1138bb92d845183004f9ae79cbd6d` |
| History fixture | `b6b5f17c1ef0f621cbbd6df51a6c60665c3f1bfb9083838f516662a3a111b852` |
| Recovery helper | `b7329f53b96d77163cdd3013618e7991eb198c57793efde536b47934fbb04d75` |

Offline Trixie arm64, QEMU 10.0.13 TCG, kernel 6.12.121+deb13-arm64, systemd 257.13-1~deb13u1, apt 3.0.4, dpkg 1.22.22, and DKMS 3.2.2-1~deb13u1. The two staged Pi ABIs are 6.18.50+rpt-rpi-2712 and 6.18.50+rpt-rpi-v8. No module is loaded. The simulated-only build with Pi 5 identification returned `configuration_recovery` for the migrated physical selection. The full Linux build reached `ready` with explicit `--backend simulated`. All supplemental daemon starts use simulation. The RC executable only migrates the INI.

### Reproduction

Use the populated image and inputs described below. For the station build run `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 make -C src -j10 SUDO= debug` in the arm64 build container, then `strip -o "$inputs/station" src/build/bin/wsprrypi_debug`. Supply clean release trees as `r112` and `r114`, the respective manifest directories as `v111` and `v112`, and saved release metadata (`published.json`, `refs.txt`, and verified assets in `downloaded/`) as `publication`. Each case gets a fresh filesystem and a disposable signing key. Keep the serial logs outside the checkout.

```bash
set -euo pipefail
for mode in driver-apt driver provider combined app; do
  case "$mode" in
    driver*) release=$r114; previous=$v112 ;;
    *) release=$r112; previous=$v111 ;;
  esac
  docker run --rm --network none -v "$PWD:/src:ro" -v "$r114:/provider:ro" \
    -v "$release:/release:ro" -v "$previous:/previous:ro" -v "$inputs:/input:ro" \
    -v "$publication:/publication:ro" -v "$publication/downloaded:/candidate:ro" \
    wspr-phase1-populated:local bash /src/docs/development/apt-phase-1-fixture/run-populated.sh "$mode" \
    2>&1 | tee "$logs/$mode.log"
done
```

The [guest trace](apt-phase-1-fixture/reconciliation_trace.py) checks the real post-start job, settings, service image, boot, restart count, journal interval, and unrelated failed unit. The [driver fixture](apt-phase-1-fixture/direct_driver.py) injects offline release transport and modeled hardware in guest copies only. RP1 binding, manager replies, route state, and acknowledgements are synthetic. The script control exercises selected installer functions and models provider teardown and activation. It cannot establish the real provider's restart ordering. The package-owned scenarios build on the historical populated migration, retain its startup adapter, and use ordering packages with the same application payload and a fixture-only minimum dependency. They cannot establish physical route behavior or automatic restoration by a packaged post-start job.

### Disposition

| Case | Observed result and limit |
| --- | --- |
| Script-managed control | Selected installer functions, neutral startup with `WSPRRYPI_UPGRADE_IDLE=1`, automatic post-start, install reconciliation, and already-ready restart passed in the model. Removing the binding outside maintenance with a complete checkpoint produced an observable failed job and inhibited startup. The checkpoint survived. Restoring the binding recovered the control. The provider and restoration acknowledgement are modeled. |
| First managed driver and interrupted release | The enrollment hook acquired custody before release. The fixture interrupted provider execution after binding removal with the predecessor receipt still present. The automatic worker reported `RP1 reconciliation already in progress` under the lock. An independent restart reported `RP1 takeover awaiting operator handback`. The package hold survived reboot. APT retry reached released custody before native unpack. Neither the lock nor the missing binding alone established readiness. |
| Recovery after unpack | The dpkg wrapper exited 73 after native unpack. Each fresh run booted with custody intact and refused configuration under the inactive policy. After restoring policy, one run retried APT directly and the other interrupted after acceptance, then repeated `dpkg --configure -a`. Both required a further boot in pending selection, ready settings, no automatic GPIO4 restoration, explicit modeled GPIO20 selection, and subsequent compatible maintenance with transmission off. |
| Application alone | The ordering package advanced from `4.0~phase1` to `4.0~phase2` with 1.1.2-1 retained. The binding, receipt, modeled route, and protected data survived. |
| Managed provider alone and combined | **Open.** APT selected 1.1.4-1 alone and with the application successor in separate runs. Both hit `managed RP1 provider must complete its owning release before unpack` in [enrollment](../../scripts/apt_enrollment.py). No unpack, daemon PID change, service job, receipt or binding change, pending transaction, or package version change occurred. Only refusal passed. Successful retirement, interruption, retry, and restoration on these two paths remain unproved. |

The package-owned controls explicitly install the modeled binding before taking their baseline. The simulated daemon retains the saved GPIO4 configuration while separate manager facts represent GPIO20 after simulated selection. This checks retention within each layer. End-to-end agreement on GPIO20, a real daemon acknowledgement of hardware restoration, physical output, and browser editing remain unqualified. Settings readiness is checked through the service. The unrelated failed unit is intentional. Its start timestamp and the failed set must survive each monitored interval. Offline guest hostname resolution warnings during installer calls did not prevent execution.

At this checkpoint, Phase 3 was on hold pending successful execution and interrupted recovery for both active managed transactions. The isolated first-driver mechanism cannot authorize the general hook. No receipt bypass, lock change, provider change, or pin change was made.

### Focused validation

The following commands passed in the isolated Linux arm64 source build from `src` with hardware access disabled. The native controller checks skipped platform-specific cases. The macOS runs of `python3 -B scripts/tests/controller_install_test.py` and `python3 -B scripts/tests/controller_native_bundle_test.py` passed their applicable cases. Windows native validation and remote CI remain outstanding.

```bash
export WSPRRYPI_DISABLE_HARDWARE_ACCESS=1
make -k -j8 SUDO= BACKENDS=simulated ANCILLARY_GPIO=0 pi-managed-main-test rp1-gpclk-route-service-test rp1-gpclk-route-runtime-wiring-test rp1-gpclk-dkms-installer-test
python3 -B ../scripts/tests/installer_bootstrap_test.py
make -j8 SUDO= BUILD_PROFILE=controller controller-transmitter-boundary-test
python3 -B ../scripts/tests/runtime_reconcile_test.py
make -j6 SUDO= controller-binary-test rp1-gpclk-route-service-test rp1-gpclk-route-runtime-wiring-test pi-managed-main-test
make -j6 SUDO= BACKENDS=simulated ANCILLARY_GPIO=0 build/bin/recovery_maintenance_fixture
```

The DKMS target included the installer shell tests. The reconciliation suite covered refusal, recovery, and policy controls. Separate negative probes rejected missing bindings and mismatched source, kernel, or digest without recreating the binding during observation. The disposable enrollment commands below passed for `fresh`, `app`, and `combined` with passive service doubles. Those results cannot close the active managed cases.

### Supplemental evidence

The two independent driver runs each recorded four distinct boots. In order, the journal checks covered 72 records in the script control, 24 then 48 cumulative records during protected release, 19 then 19 in the rebooted release and unpack interval, 43 in recovery, and 19 on the pending-selection boot. Each run observed exactly one deliberately refused reconciliation outside maintenance. The application-only interval recorded 24 records. Both refused transactions recorded zero service records with positive APT refusal evidence and unchanged protected state. The guest kernels reported no signing facility for the staged modules. No module loading was attempted.

The following hashes identify the additional inputs and transient serial captures. The tables here retain the results. Reproduction generates new guest IDs, signing material, and journal timestamps. The two driver logs correspond to `driver` and `driver-apt`, respectively.

| File | SHA-256 |
| --- | --- |
| `direct_driver.py` | `be4bc5c7bcec47f725508ecda035cebe0ecdf7b20a5a164a5194733e913b8897` |
| `populated.py` | `e9a1a8ac7e6c7dd51a3f24b001a51ee9805d1a72428cfc862d2b88341bb1de8a` |
| `provider_handoff.py` | `66458032aca0c71363100d8e6b08a67c83a455530eb18ee9ad6cb72b2281f5f4` |
| `reconciliation_trace.py` | `1886a2edd4da9e25b1d54758dfe0a8f36d4549e74bc6df9e7bf5fc476345bfe6` |
| `run-populated.sh` | `ed44122b55a89d1c8e0c8a7f2c41e3a13c7603e9e94acf05a8faa74eaebb6677` |
| `raspberry-pi-os-apt-phase-1-2-reconciliation-prompt.md` | `3065ed7fc400e3e76b69a6b99e2d954c6ae49abeaf280d4ecef9d768335b1f60` |
| `final-dpkg.log` | `6fe145854baca0839ec462f2e63fb67d16064bc87915ef081309a87ec625c83e` |
| `final-apt.log` | `2d62a2f62317478821ffa7821327b4520670bdf92079b8d11f13924b80250137` |
| `final-app.log` | `cdd80d530f9955cd29a0eb788168a92cab39b094ad2be4f684e122d697371114` |
| `final-combined.log` | `9db8bf1621ce774dd9e1d0d37c8e61909b3683660d78cee2e24e49ec997e6c1c` |
| `final-provider.log` | `cd0778d2cc82bb109a9a4c88be01e6b2979f02152a5b2394fc0a0228026df648` |

### Published 1.1.5 station qualification

The earlier 1.1.4 refusal and isolated comparison probe remain historical controls. The new run uses WsprryPi `091f943f5cfd17b3cbca125a2f81aeedd108e492` with pending merge `45a24001c035d2d0d3f5e8cf41e5a1286d5bd271`, index tree `967a703ca86977d2fa8e08fa5398c8f2d482b17a`, and local changes identified below. The default in `scripts/rp1_gpclk_dkms_install.py` remains `v1.1.2`. Only the authenticated APT candidate selects the later release. Phase 3 was still on hold at this checkpoint.

Evidence directory on the Mac was `/private/tmp/wspr-phase2-115-run`. Run the published checksum check in `1.1.5-1/748b4c82/publication/downloaded` with `shasum -a 256 -c SHA256SUMS`. All six entries matched. Repeating `bash native/downloaded.sh` from that release evidence root passed in isolation. The old owner refused the successor, and the incoming owner retired 1.1.4-1 and accepted 1.1.5-1 from a completed ticket without manual intervention (`succession.log`). The APT cache cleanup warning did not change installed version or receipt checks. This control models station hooks.

Use the populated guest recipe with the v1.1.5 checkout at `/provider`, downloaded assets at `/candidate`, and their publication directory at `/publication`. For the provider and combined scenarios use the v1.1.4 checkout at `/release`, the v1.1.4 downloads at `/baseline`, and the published v1.1.2 manifest at `/previous`. For `driver` and `driver-apt` use v1.1.5 at `/release` and the v1.1.2 manifest at `/previous`. For `app` retain v1.1.2 and the v1.1.1 predecessor. All runs used disposable arm64 Trixie guests with no network, simulated application output, local signed repository metadata, ordering packages, and real systemd, APT, dpkg, and DKMS. The guests modeled board identity, release fetch, hardware observations, and provider service effects. Only the dedicated socket and combined-ack cases observed an application-generated acknowledgement. No live Pi, production application package, CI, hardware, timing, or RF evidence.

The first run exposed a stale refusal assertion, the missing Pi platform model on initial installation, and a guest that assumed an acknowledgement file existed before the first managed restoration. The corrected model reports no application acknowledgement in that case. The production worker still requires fresh readiness to complete a restoration. One concurrent QEMU process was killed during reboot. The retry used separate copies of the same powered-down guest after the deliberate application configuration interruption. Only the scenario selector and fixture scripts changed in those copies. Enrollment, installed workers, and outstanding state were retained. The fixture scripts were read back before boot.

| Decisions | Scenario and observed evidence | Limits |
| --- | --- | --- |
| D01, D04, D12 | `p1.log` shows APT selecting only the published 1.1.5-1 archive after completed 1.1.4-1. The fixture observed neutral output and package custody before retirement with the old package installed, one retirement, the new receipt, GPIO4 restored idle, unchanged service PIDs, and zero service trace records. | The application was running with transmission suspended. Service effects of the physical provider remain modeled. |
| D03, D06 | `c1.log` and `s1.log` show both packages selected by `apt -y upgrade`, including the application ordering package 4.0~phase1 to 4.0~phase2. Injected exit 73 immediately after driver unpack left no binding, no active route, neither package acknowledged configured, and services stopped. Ordinary APT retry completed with one retirement. Both runs checked 29 journal records. | Other unpack orders, all interruption boundaries, and a true unattended-upgrades run remain open. |
| D05, D13 | `busy1.log` shows `apt-get -y install rp1-gpclk-dkms` with a modeled GPIO4 refusal. Packages configured, dpkg audit was empty, the terminal reported disabled output and Setup instructions, the route notice persisted, and an unrelated package installed during the selection hold. A modeled same-pin correction through the operator worker cleared the notice. A second maintenance update passed. | Separate browser submission, another GPIO, clearing, switching to Si5351, and reboot after correction remain open. |
| D07, D12 | `app-final.log` shows application-only replacement and unchanged 1.1.2-1 receipt, binding, station facts, and device state. The trace checked 24 records. | Combined first entry from a script installation, intentionally inactive backends, and stopped, masked, disabled-running, and identical reinstall cases remain open. |
| D02, D08–D11 | No automatic resumption or reboot declaration inferred from an idle snapshot. See the scheduling contract follow-up and remaining provider qualification below. | Durable cross-tab retry, simultaneous edits, and multi-channel reboot reporting still need implementation and acceptance evidence. |

The successful ordinary provider scenarios verified the selected package set, installed versions, clean dpkg audit, subsequent unrelated package configuration, retained station data, and the unrelated failed unit's identity. The service trace includes the explicit negative control outside maintenance only in the first-driver runs. The original ordering guests model the application acknowledgement. Their PID comparisons alone cannot prove application participation.

Local commands from the feature worktree, with `z=/private/tmp/wspr-phase2-115-run`. The wrappers and logs are temporary. Use the checked-in guest scenarios for fresh runs with the mounts above. The application ordering fixtures do not qualify shipping packages or the unattended-upgrades scheduler.

```bash
bash "$z/run" app
bash "$z/snap" provider
for mode in provider combined combined-retry provider-busy; do bash "$z/rerun" "$mode"; done
for mode in driver driver-apt; do bash "$z/finalrun" "$mode"; done
for mode in fresh app combined; do bash "$z/enroll" "$mode"; done
bash "$z/validate"
python3 -B scripts/tests/runtime_reconcile_test.py
bash "$z/ui"
bash "$z/ackcompile"
bash "$z/ackrecompile"
bash "$z/ackrun" ack
```

The release derivatives match the plan tracker. SHA-256 for the published 1.1.5-1 archive is `895e926bbc363b0371f8ba23faa936e0b17588f3b587beb646622e4ee05870dd`. The 1.1.4-1 predecessor is `a7bc8732c5b6ef4151759c3520062e9e28f41155e0747b9fb135fc0f44a5a12a`. The first-driver baseline is 1.1.2-1 `30fd5b49902bbf7aff522d21794776dfd7fa54f4fb2f6f94f3a80ccd766f1da6`. The updated worker verifies the prior completed transaction, persists the station hold before changing intent, and leaves the native ticket to its owner. The combined path fences services until both configurations are witnessed. It rechecks the authenticated attempt and package intent before restart. Lost custody and a stale partial retry fail the regression checks.

D03, D04, D07, D12, and D13 first-driver controls passed on 1.1.2-1 to 1.1.5-1 (`apt2.log` and `dpkg2.log`). Both traces show initial live startup, rejection of unprotected teardown, interrupted planning, refusal of a substituted archive and malformed review, interrupted protected retirement, inhibited startup in the binding gap, release before unpack, forced APT loss after unpack, boot recovery, idle GPIO4 handback, and a subsequent boot and maintenance update. One case retried through ordinary APT. The other also interrupted acceptance after native completion and retried with `dpkg --configure -a`. Both reached `DIRECT_DRIVER_VERIFIED`. The unrelated failed service was deliberately introduced and preserved within each measured boot. Guest kernel module signing was unavailable. QEMU also reported unsupported autofs and local hostname resolution warnings.

D03 and D12 independent startup probe. The original simulation failed to exercise the production RP1 path. Applying the test guard to the maintenance worker caused an early exit and checking Type=simple immediately raced exec. One earlier launcher was edited during execution and exited 127. Those probes were discarded. The dedicated Type=exec unit uses private devices. The initial socket-only success (`ack4.log`) was invalidated by `ack5.log`, which saw an application-ready message despite editing state `output_recovery`. The managed daemon now checks its local endpoint before acknowledgement. In `ack6.log` the injected refusal exited without an acknowledgement, then a new process sent query, idle, and application-ready with the exact token, route, PID, and disabled transmission. The guest checked SO_PEERCRED, executable identity, service PID, managed settings, and editing state ready. The fixture models the manager, physical quiescence, and output device. No application-ready message is generated by the manager.

To build the probe use a disposable copy of the merged source in the offline arm64 build container, hardware access disabled, with the same provider checkout and cached build dependencies as the focused suite. From that copy's `src` directory run the following. Mount the resulting stripped binary read-only at `/ack-station` for `ack` and `combined-ack`. The source substitutions are confined to the disposable build. The first-driver and original ordering runs used the earlier simulated executable. They do not exercise the final endpoint check.

```bash
cp ../docs/development/apt-phase-1-fixture/ack_main.cpp tests/pi_managed_main_fixture.cpp
sed -i '1i#define start_pi_output_runtime guest_start_pi_output_runtime' local_output/runtime.cpp
make -j5 SUDO= build/bin/pi_managed_main_fixture
strip -o /logs/ack-station build/bin/pi_managed_main_fixture
```

The focused Linux commands below ran with hardware disabled and a disposable machine ID, Git metadata, and the clean provider checkout available after correcting missing container inputs (`parent3.log` and `parent4.log`). All targets passed, with one of 17 and three of 11 controller cases skipped. The 51 reconciliation tests passed separately on macOS. The three disposable enrollment modes passed, including malformed receipt rejection. The PHP and five Node commands below passed using the existing UI dependencies via `NODE_PATH` (`ui2.log`). Chrome desktop and mobile captures showed the editable interrupted draft, startup warning, inline GPIO error, and elapsed reconnect timer. Initial unverified host discovery still lacks local tabs until a transmitter role is known.

**Adversarial review.** Admission checks caught a mismatched archive and rejected a first instrumented application package whose file checksums still described the preceding executable (`joint1.log`). Regenerating the package checksums after replacing the test executable fixed the fixture. No ownership check was relaxed. A terminal assertion incorrectly assumed a single named APT upgrade always prompts (`term1.log`). The new case tests both terminal file descriptors directly, omits `-y`, and checks the outcome message. The original provider retry reached the guest marker but its launcher changed during execution and exited 127 (`pr1.log`). Only the frozen rerun counts. The final focused Linux run (`parent4.log`) and macOS reconciliation rerun (`review-unit.log`) passed. Controller boundaries skipped one of 17 and three of 11 cases. The complete supplement still lacks two clean assessments.

D01, D03, and D12 provider retry (`bash "$z/final-retry" provider-retry`, `pr2.log`) passed. Exit 73 after driver unpack retained custody with no binding. An ordinary APT retry completed, verified one retirement, restored GPIO4 with transmission disabled, checked unchanged PIDs and zero journal records for affected units, and passed the unrelated package check.

D01, D06, and D12 instrumented combined upgrade (`bash "$z/jointrun" combined-ack`, `joint2.log`) passed. This replay also inserted and read back the test executable and socket probe before boot. The application ordering successor installed the distinct instrumented executable through dpkg. The modeled provider restarted the daemon and accepted only its observed socket request. PID 4354 matched the installed executable and the service before and after checking ready editing state. The native transaction reported route restored with transmission disabled. The audit checked 55 records, followed by the maintenance package, retained data, and final success marker. This proves the one application acknowledgement in the modeled combined case. The other ordering runs still use synthetic provider replies.

The combined trace shows a start of the new inhibited service after configuration and a second start by the modeled route manager for acknowledgement. This does not establish the D12 minimum-restart requirement. No service failure or unintended automatic restart was observed during that transaction. D01 interactive terminal (`bash "$z/final-retry" provider-terminal`, `term2.log`) passed with a pseudo-terminal, restored GPIO4, explicit disabled-output diagnostic, unchanged service PIDs, zero service events, and successful subsequent maintenance. Noninteractive APT with a signed local source was exercised separately. The unattended-upgrades scheduler was not exercised.

#### Scheduling intent contract

D02 and D10 follow-up on the uncommitted feature worktree at 091f943f with 45a24001 pending. The original upgrade case started from imported settings. Restarting an already enabled managed database exposed a separate startup path that skipped the maintenance idle policy. The managed-main regression now starts from interactive enable, restarts twice under inhibition, checks one owner-authored suppression and stable revisions, and refuses an invalid scheduling grant. Same-value Stop advances the generation. The existing observation for ordinary route management remains unchanged.

For a selected, running RP1 station with saved Transmit enabled, admission captures the effective scheduler decision and owner revisions before release. An enabled handback needs a matching suppression witness from the idle process, the next managed generation, unchanged settings, verified provider and service evidence, and fresh route completion. The coordinator persists one process-bound grant before sending the transaction digest over private local administration. The owner rechecks the grant under the settings and tone locks before and after candidate validation. The ordinary scheduler plans future work. No previous frame, start time, or boot preference is used as permission. A later Stop, changed revision, or lost proof prevents automatic restoration. A lost reply requires a status check and cannot submit the grant again. A crash after route completion without a fresh handback leaves scheduling unconfirmed.

Hardware-free validation used the arm64 Trixie build image with networking disabled, WSPRRYPI_DISABLE_HARDWARE_ACCESS=1, and explicit simulation. From src, run:

~~~sh
python3 -B ../scripts/tests/runtime_reconcile_test.py
python3 -B ../scripts/tests/installer_bootstrap_test.py
make -j4 SUDO= BACKENDS=simulated ANCILLARY_GPIO=0 pi-managed-main-test rp1-gpclk-route-service-test rp1-gpclk-route-runtime-wiring-test
make -j4 SUDO= BACKENDS=simulated ANCILLARY_GPIO=0 native-recurrence-test native-recurrence-main-test recurrence-progress-test database-managed-startup-test
make -j4 SUDO= BUILD_PROFILE=controller controller-transmitter-boundary-test
~~~

The coordinator suite passed 54 tests. The managed startup, route, controller boundary, and recurrence checks passed, including late refusal and interrupted reservation without replay. After a readiness probe received its own HTTP request and a later probe timed out, the fixture began checking both listener ports outside the usual Linux ephemeral port range. The existing readiness deadline remains unchanged. The forced rebuild also passed nine route-application tests and 28 installer bootstrap tests. The container lacks Raspberry Pi device-tree files.

A separate disposable instrumented build substituted explicit simulation for the RP1 backend predicate and supplied a modeled transaction. With Always and Never, enabled cases advanced generation 8 to 9 on suppression and 10 on resume. Bad digests and repeat requests were refused. Suspended cases stayed off through both starts. Production source retains the RP1 predicate. This test and the independent recurrence checks do not establish end-to-end first-slot execution during a published-package upgrade.

#### Published 1.1.5 managed schedule upgrade

The December 13 run used the pending merge above. Both published download sets passed `shasum -a 256 -c SHA256SUMS`. The [guest runner](apt-phase-1-fixture/run-populated.sh) checks the exact 1.1.4-1 and 1.1.5-1 Debian archive hashes. Fresh copies of a populated Trixie arm64 disk resumed from the interrupted application takeover with a completed 1.1.4-1 provider ticket. Each offline QEMU virt guest installed the test owner by signed reinstall and upgraded through APT with real dpkg, DKMS, systemd, and managed storage. The combined case also upgraded the fixture application package. The provider packages were unmodified. The application packages are test vehicles only.

Build the schedule owner in the disposable arm64 build image with a separate read-only /src and a working copy in /tmp/app. From /tmp/app/src run `python3 ../docs/development/apt-phase-1-fixture/schedule_model.py`, `make -j8 SUDO= build/bin/pi_managed_main_fixture`, and `strip -o /logs/station build/bin/pi_managed_main_fixture`. Mount that executable at /schedule-station in the populated runner. Use `bash /src/docs/development/apt-phase-1-fixture/run-populated.sh CASE` with the existing published-package mounts. The local runs used `bash "$d/v5/batch" GROUP CASE...` under /private/tmp/wspr-115-e2e-dec13 to replay the same first boot with byte-checked fixture overlays, 1152 MiB, three virtual CPUs, and no NIC.

The [model](apt-phase-1-fixture/schedule_model.py) substitutes the explicit simulator for RP1 identity and its hardware latch callback in the disposable copy. The [owner](apt-phase-1-fixture/schedule_main.cpp) requires the guest marker and disabled hardware access. The [guest](apt-phase-1-fixture/schedule_guest.py) drives managed edits and observes application acknowledgement, process identity, revisions, durable reservations, and execution traces. The launch latch supplies the exact reserved UTC sample, so this verifies occurrence selection and execution under controlled time. Physical route effects, wall-clock precision, actual RP1 execution authorization, and RF remain outside this evidence.

The startup worker now waits for managed initialization before reading the idle override. Acknowledging idle can leave physical output inhibited. The scheduling decision now applies the existing finite-request preparation rules while keeping the execution gate and durable package hold. On uninstrumented sources, `python3 -B scripts/tests/runtime_reconcile_test.py` passed 55 tests and `python3 -B scripts/tests/installer_bootstrap_test.py` passed 28. The following arm64 checks passed from src with hardware access disabled. Run the two hold probes in a disposable container with /var/lib/wsprrypi/rp1-apt-takeover.json absent and present respectively, then remove the test marker before the remaining checks.

~~~sh
make -j4 SUDO= build/bin/dial_frequency_semantics_test rp1-gpclk-route-service-test rp1-gpclk-route-runtime-wiring-test
build/bin/dial_frequency_semantics_test --apt-hold-absent
build/bin/dial_frequency_semantics_test --apt-hold-present
build/bin/dial_frequency_semantics_test
make -j3 SUDO= pi-managed-main-test native-recurrence-test native-recurrence-main-test
~~~

The first interrupted-slot run in group f cancelled its old slot and completed the next eligible slot, but journal audit exposed exit 1 on SIGTERM. The simulator had reported a requested stop as a backend error. External stop now returns a clean cancellation. Injected cancellation and failed cleanup still produce unsuccessful results. The corrected arm64 build passed the checks above with `-j2` and these additional checks from src. Cleanup faults printed by the negative cases were expected. The native recurrence suite exercised late refusal as well as deterministic admission.

~~~sh
make -C WSPR-Transmitter/src -j2 SUDO= simulated-backend-test simulated-backend-realtime-test transmission-controller-contract-test
make -j2 SUDO= history-observation-test build/bin/cleanup_lifecycle_test
build/bin/cleanup_lifecycle_test
~~~

The table lists the final 14 passing cases. The executable SHA-256 was `55096e93da82993340df19fcf05a5d64ffd5c3bd08c0ed2e6f5c82abc732a4e7` for groups d through j. Group k used `4a8896346861fdbb2fa1c64b4b5c5c6727e57f07e02a2ee3db35b230a7353457` after correcting simulator cancellation. One early concurrent guest was killed under memory pressure. The busy case was rerun and passed. Logs are local under `/private/tmp/wspr-115-e2e-dec13/v5/GROUP-CASE.log` and `v6/k-provider-on-Never-interrupt.log` for the corrected interruption.

| Group | CASE | Verified result |
| --- | --- | --- |
| d, e | provider-on-Never, combined-on-Always, provider-on-Always, combined-on-Never | Each skipped missed occurrences, rejected replay, and executed the first eligible simulated QRSS slot once. |
| h, i | provider-off-Always, combined-off-Never, provider-off-Never, combined-off-Always | Each stayed off with no grant, reservation, or configuration across more than one period. |
| f | provider-on-Always-busy | GPIO refusal left selection available and scheduling off. |
| g | provider-on-Always-retry, combined-on-Never-retry | Forced dpkg exit 73 after unpack. Both retained custody and resumed once on ordinary retry. |
| j | provider-on-Never-stop, combined-on-Never-edit | Accepted Stop and message edits survived recovery and prevented automatic resume. |
| k | provider-on-Never-interrupt | Started before SIGTERM, cancelled and cleaned up, then executed the first eligible new slot once. Journal audit passed 65 records. |

The independent log review required a unique completion marker, journal audit, clean shutdown, no fixture exception, and a single configure/start/complete/cleanup sequence for each resumed case. In all seven resumed cases the preceding slot was earlier than the lower grant timestamp and the selected slot was later than the upper timestamp. The fixture also checked boot identity, the unrelated failed service, owner identity, configuration and scheduling retention, dpkg audit, and subsequent unrelated maintenance.

#### Recovery and operator intent on 1.1.5

December 13, 2026. Same pending merge, published Debian archives, simulated scheduling owner, and isolated Trixie arm64 setup as above. These tests exercise an upgrade from a completed 1.1.4-1 ticket to 1.1.5-1. The WsprryPi installer still selects v1.1.2. No physical device, GPIO, RF, browser, or production repository was involved.

| Group | Cases | Observed result |
| --- | --- | --- |
| a | provider-on-Never-dpkg, provider-off-Always-dpkg | Interrupted after one real unpack. Direct dpkg configuration resumed the previously enabled schedule once. The suspended station stayed idle through a full minute despite Always. |
| a | provider-on-Always-retry-stop, provider-on-Never-retry-edit | Accepted Stop or a CW message change during the hold. An ordinary APT retry retained the change and issued no grant. |
| b | combined-on-Always-boot, provider-on-Never-boot-dpkg | Rebooted after the first unpack. Verified changed boot ID, unchanged custody digest, absent binding, neutral device, and joint service fence or idle application before ordinary APT or direct dpkg recovery. Each resumed once. |
| b | combined-on-Never-config-fail | Successor postinst exited 74. APT failed, dpkg reported half-configured, and the joint fence remained. Direct configuration succeeded and resumed once. |
| b | provider-on-Always-stale-ack | Replaced the modeled acknowledgment PID after route completion. The packages configured, the terminal reported unconfirmed scheduling, and no grant or execution followed. |
| c | provider-on-Always-busy-{same,replace,clear,external} | On a busy GPIO the package transaction completed, reported the route error, and withheld scheduling. The four separate corrections retained GPIO4, switched to GPIO20, left the provider neutral, or selected Si5351. Each stayed off across a new boot and a full minute. |
| d | provider-on-Always-boot-stop, provider-on-Never-boot-edit | After the interrupted unpack and a new boot, accepted Stop or a CW message change before ordinary APT recovery. Neither resumed. |
| d | provider-busy | The older provider fixture passed with modeled acknowledgment. The managed GPIO correction cases separately exercised socket acknowledgment. |
| e (v9) | provider-on-Always-busy-same, provider-on-Always-busy-replace | Repeated both GPIO selections after adding a final saved-configuration check. Both invocations exited successfully. |
| e (v10) | combined-on-Never-unpack-fail, combined-on-Never-config-fail, combined-on-Always-boot, provider-on-Never-dpkg | Fresh enrollment of the corrected hook. All four individual guest runners exited 0. Both genuine failures preserved custody and recovered, the combined reboot retained the hold, and the provider-only direct retry selected the first eligible slot. |

Group d exposed a false unpack witness. During the joint upgrade the new application preinst exited 75 and dpkg retained 4.0~phase1, but the status logger had recorded the application as unpacked. Rollback now invalidates that event. The completion hook cross-checks incomplete work against native version, architecture, and package state and verifies the installed application as well as the driver before releasing a joint hold. In v10 the failure propagated to APT, the original application remained installed, and the transaction no longer credited it with the new unpack. An ordinary APT retry completed the same transaction with one retirement and one simulated execution. The failed group d run is excluded from passing evidence.

Group a preceded the fresh acknowledgment check. Group b required the service PID, acknowledged route, and restored phase immediately before writing scheduling authority. Five negative cases failed before that check. Passive observation after a restart remains separate. The two-boot worker probe also reproduced a lost checkpoint after a successful operator assignment. Retry now inspects the matching idle route and current acknowledgment without a second provider mutation. The negative controls reject mismatched selection, binding, editing state, PID, or enabled output.

Group c exercised the operator worker directly with a modeled provider, real saved-state writes, and the simulated daemon. Clearing an already neutral selection removed its warning and retained the hold. The shell batch reported a nonzero result for groups b, c, and v10/e. Independent log checks found exactly one successful completion per case, no fixture exception or failure marker, successful journal audits, and clean guest shutdown. Only the deliberately failing unrelated unit had a failed job. Do not infer a successful wrapper exit from these logs. Later reruns recorded each exit separately.

The production checks rejected a late selection change during the last readiness read after a negative test first demonstrated a stale checkpoint. Local tests also injected a changed route, no route, or Si5351 while planning or acknowledging restoration and retried with the same and changed boot IDs. This is worker evidence only. It does not establish browser acceptance of simultaneous edits. The simulator substitutes the RP1 backend predicate for the scheduling view. The correction tests read the separate route observation to check the saved output choice.

The disposable runner directory was `/private/tmp/wspr-115-e2e-dec13`. Each batch used a fresh decompression of an isolated first-boot disk for each case. The replay scripts compared overlays against their source before boot, disabled networking and hardware access, and ran the populated guest with 1152 MiB and three emulated CPUs. The injected split wrapper returned 73 **after** dpkg unpacked the first archive. The boot cases executed the next systemd boot in the same guest without enrollment. The runner audited the journal, the unrelated failed unit, the service restart count, native package health, and a subsequent unrelated package transaction. Each enabled case rejected replay and observed one simulated slot. The grant intervals for the group a enabled direct retry and the v10/e unpack retry straddled a scheduled boundary. Those intervals alone cannot distinguish the two adjacent opportunities. The v10/e direct retry resolved the first ambiguity. The isolated v10/f unpack retry exited 0 and resolved the second. The grant interval was 1797176589577574269–1797176591442107145 ns UTC. The observed slot was 1797176635000000000 ns UTC and its predecessor was earlier than the lower bound.

~~~sh
d=/private/tmp/wspr-115-e2e-dec13
bash "$d/v7/batch" a provider-on-Never-dpkg provider-on-Always-retry-stop provider-on-Never-retry-edit provider-off-Always-dpkg
bash "$d/v8/batch" b provider-on-Never-boot-dpkg combined-on-Always-boot combined-on-Never-config-fail provider-on-Always-stale-ack
bash "$d/v9/batch" c provider-on-Always-busy-{same,replace,external,clear}
bash "$d/v9/batch" d provider-on-Never-boot-edit provider-on-Always-boot-stop combined-on-Never-unpack-fail provider-busy
for choice in same replace; do bash "$d/v9/checked" "provider-on-Always-busy-$choice"; done
bash "$d/v10/run" provider
for name in combined-on-Never-unpack-fail combined-on-Never-config-fail combined-on-Always-boot provider-on-Never-dpkg; do bash "$d/v10/checked" "$name"; done
bash "$d/v10/case" combined-on-Never-unpack-fail
python3 -B "$d/check.py" v7/a v8/b v9/c v9/d v9/e v10/e v10/f
python3 -B scripts/tests/runtime_reconcile_test.py
bash "$d/v8/probe"
for mode in fresh app combined; do bash /private/tmp/wspr-phase2-115-run/enroll "$mode"; done
~~~

All 61 reconciliation tests, the two-boot probe, three enrollment suites, shell syntax, fixture Python compilation, and staged and unstaged whitespace checks passed. The original merge index was unchanged. The synthetic kernel omitted module signing and some module indexes. The disposable systemd guest also reported unsupported autofs and deliberately retained the unrelated failed service.

Groups a and b used executable SHA-256 `4a8896346861fdbb2fa1c64b4b5c5c6727e57f07e02a2ee3db35b230a7353457`. The later runs used `c798088b90918b0c7c29a7b4bb52e62d07c0268c217c91888146dadec41fbda4`, rebuilt with the guest-only route maintenance entry point using the preceding recipe with `make -j1`. Final working-tree SHA-256 values follow. Earlier diagnostic runs preceded the corrections above.

~~~text
09ac6dc9ba451bbcfebf8202daddb87e42168540b390de02249daf4cbec8dc7a  scripts/apt_enrollment.py
36a7ebf0b5be9c08dde9605ed75a0637fa9b61d4de3df5edcda56951c9b80eb5  scripts/runtime_reconcile.py
8e6e7d1db00c1ae587fab167154d0687a170468a3a6edf5b535524fdd587a2a4  scripts/tests/runtime_reconcile_test.py
da656985e3782e837cd27755fc80bb3cd742089ff8aefeb4b9467e1aa2a75ab8  docs/development/apt-phase-1-fixture/populated.py
b86a91db5350194aa8d8f8f82fbd300e3bbba62542d82bd05e624fef0e976460  docs/development/apt-phase-1-fixture/run-populated.sh
38c2389530d558a51c70183541ead611e596ed83e1fd2eb7f69afb05af05c94c  docs/development/apt-phase-1-fixture/schedule_guest.py
96a7a2d36d3b6360ed301e733f614522896f25f558d3489aa37d9bf34ebd6244  docs/development/apt-phase-1-fixture/direct_driver.py
98572791fa6e0bc425354759fb5d2548641564ccff914304b6d514b4bd4d2f97  docs/development/apt-phase-1-fixture/reconciliation_trace.py
190c82fc1a59769c2506b294fc31170d422404fe89a572e27ff91b177b7faa81  docs/development/apt-phase-1-fixture/schedule_main.cpp
50ea82faf9b16253f3ae590c0349da43f5f5f644049a2265b35ecb827407c95a  docs/development/apt-phase-1-fixture/application_ack.py
2658b0f06464bd4cbeeb5cee22c67b359db24c7f26243a9d26a8f41e859b0f18  docs/development/apt-phase-1-fixture/reboot_probe.py
374dc090d13446d6bd6caa9da832590f64fa445b3b78eee0340337f1031934e6  docs/development/apt-phase-1-fixture/schedule_model.py
~~~

### Interruption and concurrent Setup edits

December 13, 2026. The independent D10 browser and D03 package exercises use different test boundaries. The browser used production Setup scripts and templates with two Chrome profiles against one revisioned loopback HTTP and WebSocket fixture. The guest tests use the preceding offline Trixie arm64 snapshot, signed local APT repository, released provider packages, systemd, dpkg, the installed enrollment hooks, modeled provider operations, and the explicit simulator. At that milestone the installer remained pinned to `v1.1.2`.

**Concurrent edits.** With a draft on a disconnected tab, the other operator selected Si5351 and saved with transmission off. Saving the retained GPIO draft used its original revision. The fixture held the HTTP 412 response while the operator typed a newer call sign. The proxy refusal previously triggered a direct-port retry and a misleading network error. Setup now preserves the newer draft, explains how to copy and reapply edits, and suppresses further autosaves against that stale revision. A second disconnect and edit retained the draft without offering an unusable resume action. The other profile saved again with its own updated revision. The fixture observed only three PATCH requests, with revisions 1, 1, and 2. Chrome desktop and mobile review at 1440 × 1000 and 390 × 844 checked the conflict status, instructions, and tab layout.

**Worker checks.** All 63 tests passed. The split status test discards processing context between logger invocations, challenges orphan status lines, and repeats whole events across both unpack and configure orders. It verifies that incomplete evidence cannot reach restoration. The scheduling test interrupts the grant write before and after publication and reloads the durable transaction through the completion path. Neither retry submits a grant. These are deterministic worker tests with simulated system calls.

**Scheduling draft.** In the local Scheduling editor a concurrent owner changed the saved locator to `FN42AB` at a new revision. Reading it surfaced the conflict, retained the unsaved `EM18JJ`, and left the saved policy intact without an automatic write.

**Guest evidence.** The disposable runs started from the completed 1.1.4-1 provider ticket with the same simulated station executable and enrollment and reconciliation sources as group f. Provider-only runs used `apt install rp1-gpclk-dkms`. Combined runs used `apt upgrade` with the application ordering fixture. A deliberate hook exit or provider refusal must fail that invocation. Successful retries must remove the pending transaction, pass the native package audit, preserve saved state and service ownership, and allow an unrelated package operation. The journal checks compare the unrelated failure identity and daemon restart count to each boot’s baseline.

| Case | Observed result |
| --- | --- |
| D03 provider-on-Never-release-cuts | Repeated APT against the same predecessor. Interrupted planner and review, maintenance hold, idle persistence, release entry, update plan, binding removal, and verified release. The hold suppressed effective operation while the saved transmit preference was still true. The idle override then advanced the generation once. The missing-binding retry retained predecessor ownership, retired once, and resumed at the first eligible slot. |
| D03 provider-on-Never-gap-reboot | Interrupted after binding removal with the 1.1.4 receipt present. Independent restart and startup on the next boot each completed an automatic reconciliation job under package custody with no binding. The plan digest and predecessor receipt survived. APT recovered without reenrollment and the first eligible slot ran once. |
| D03 provider-on-Always-grant-cut | Interrupted after the daemon committed the scheduling grant. Direct `dpkg --configure -a` reported the previous attempt, issued no second grant, and a replay attempt failed. One first eligible slot ran. |
| D03 provider-on-Never-accept-cut and combined-on-Never-accept-cut | Forced a failed response after provider acceptance. Both configured targets in the combined case and the provider in the standalone case had native completion evidence. The ticket was complete and the successor receipt identified 1.1.5-1. The station remained neutral under the package hold until direct dpkg recovery. Each resumed at the first eligible slot exactly once. |
| D03 combined-on-Always-ready-cut and combined-off-Always-ready-cut | Interrupted after application readiness and modeled route publication, before durable restoration confirmation. Direct dpkg recovery left scheduling off, retained the route review notice, and permitted unrelated package work. |

The first readiness test stopped before persisting the simulated provider state. The corrected fault follows both the socket acknowledgement and modeled route observation. An initial hold assertion conflated saved and effective transmission. The corrected assertion checks both separately. An early reboot trace showed a queued reconciliation without a terminal result. The repeated gap test now waits for each automatic job to finish before proceeding. Earlier failed or incomplete runs are excluded. The disposable repositories emit missing override warnings and APT warns about its scripting interface. The minimal guest kernel lacks autofs4 and binfmt_misc support. The deliberately failed unrelated unit is the only expected systemd service failure.

~~~bash
# Local orchestration for the isolated v10 snapshot. Logs use the group letter and scenario.
d=/private/tmp/wspr-115-e2e-dec13
bash "$d/v10/batch" g provider-on-Never-release-cuts provider-on-Never-accept-cut combined-on-Always-ready-cut provider-on-Always-grant-cut
bash "$d/v10/batch" h combined-on-Always-ready-cut provider-on-Never-gap-reboot combined-on-Never-accept-cut
bash "$d/v10/batch" i provider-on-Never-release-cuts
bash "$d/v10/batch" j provider-on-Never-release-cuts
bash "$d/v10/batch" k provider-on-Never-gap-reboot
bash "$d/v10/batch" l provider-on-Never-release-cuts combined-off-Always-ready-cut
bash "$d/v10/batch" m provider-on-Never-accept-cut
bash "$d/v10/batch" n combined-on-Never-accept-cut
python3 -B "$d/v11/review.py" "$d/v10/g-provider-on-Always-grant-cut.log" "$d/v10/h-combined-on-Always-ready-cut.log" "$d/v10/"{k,l,m,n}-*.log
bash "$d/v8/probe"
python3 -B scripts/tests/runtime_reconcile_test.py
bash -n docs/development/apt-phase-1-fixture/run-populated.sh
for mode in fresh app combined; do bash /private/tmp/wspr-phase2-115-run/enroll "$mode"; done
(cd src && make BACKENDS=simulated ANCILLARY_GPIO=0 SUDO= host-configuration-http-test)
cd WsprryPi-UI
node --test tests/browser_harness_test.js
for t in setup_device_list_browser_test scheduling_client_test rp1_route_ui_test configuration_recovery_client_test scheduling_editor_browser_test setup_startup_browser_test network_safety_ui_test cw_duration_latch_integration_test conditional_transmit_gpio_integration_test; do node "tests/$t.js"; done
node tests/setup_startup_browser_test.js --concurrent
~~~

The first batch had one failed readiness fixture. The first provider grant case from that batch passed individual serial review. Group h repeated readiness successfully. Group i stopped on the initial hold assertion, and group j passed after correction. Group k supersedes the initial reboot evidence. Group l repeated the release cuts with the automatic job check and added the suspended readiness case. Groups m and n repeated provider acceptance with explicit completed-ticket and ownership checks. Two reviews of the seven selected serial logs found one completion marker per case, clean poweroff, preserved unrelated failures, five single first-eligible executions, and two idle outcomes. The separate two-boot probe passed. Local wrappers and snapshots are temporary. The corresponding scenario arguments are implemented by the [populated runner](apt-phase-1-fixture/run-populated.sh). The three isolated enrollment modes, host configuration HTTP test, 20 browser harness checks, focused UI commands, Python fixture compilation, shell syntax, 13 scenario selector checks, and staged and unstaged whitespace checks passed. No Pi or RF testing was performed.

### Installed-station browser follow-up, December 13, 2026

Two Chrome 158 profiles (1440 × 1000 and 390 × 844) used feature-worktree PHP and JavaScript over a loopback relay to the installed ARM64 guest web service and daemon. The isolated Trixie guest used the released RP1 1.1.4-1 and 1.1.5-1 packages, a signed test feed, real APT and dpkg, and a deliberate exit 73 after unpack. The installed application stayed in place. The simulator build SHA-256 was `387fbe600d8d4e6031812d5650aa243ef88ff5cf5cda6d9d9cc0ef7bd86b52b0`. The hardware-free overlay supplies board identity, I²C inventory, RP1 queries, planning, and mutations. It checks the package hold and sends application readiness through the Unix socket. The scheduling probe projects RP1 identity, so backend verification uses persisted settings and the independent configuration reader.

The browser now retains local edits and their revision across failed reads, limits retries on management contention, and pauses autosave on a stale revision. Route previews and a pending Si5351 handoff cannot silently enter an unrelated save. A failed connection no longer replaces Setup with offline defaults. Two profiles tested a QRSS repeat interval and invalid start second. The separate Scheduling editor has browser regression coverage only.

| APT checkpoint | Off and scheduling | Other profile | Clear, GPIO20, and Si5351 |
| --- | --- | --- | --- |
| Before unpack | Same-value Off via Setup handler and two minutes accepted | 99 retained locally | Already neutral, clear unavailable. GPIO20 and Si5351 refused with HTTP 409. |
| Interrupted after unpack | Off and three minutes accepted | 98 retained locally | Same neutral state and two refusals. |
| After route ensure, before final handback | Off and four minutes accepted | 97 retained locally | GPIO4 active. Clear and GPIO20 refused with HTTP 409. Si5351 saved by conditional PATCH. |

The Si5351 scenario retained the accepted backend with transmission off. GPIO4 had already been restored before this edit. The independent reader reported Si5351 and the provider retained idle GPIO4 with takeover in `selection`. A change during handback invalidates the earlier RP1 settings check. This is not an accepted route removal. The test verified an unchanged persisted start second, no scheduling grant, no simulator execution or RF-on trace, active daemon and web service, successor receipt, and clean dpkg audit.

The final repeat included the failed-read fix and a newer accepted switch back to GPIO4 before handback. The guest reported complete route handback, warned that scheduling could not be confirmed, and stayed off. After APT, the browser selected GPIO20, cleared the route, saved six minutes and then four minutes, and explicitly selected GPIO4. The simulated device remained neutral across both saves even though the preferred pin remained 20. No unsolicited settings writes followed route changes. Correcting the other browser’s draft to 31 produced one HTTP 412 against its original revision. Refreshing settings retained 31 locally with autosave paused. The database stayed identical to the last accepted GPIO4 snapshot, including the original start second of 8. Both runs passed the guest assertions and powered down. Local evidence bundle `apt-browser-1213` includes Retest.md, the guest overlay, and check.py.

**Remaining qualification.** Busy refusals are not accepted edits or queued requests. The test does not demonstrate acceptance of a switch during a package hold. The reboot tests cover operator-initiated restarts during recovery, not a provider-declared reboot requirement. Migration variants, reboot reporting, interactive and unattended retry policy, service policy, and hardware qualification remain separate. Keep Phase 2 open.

SHA-256 for the pre-scheduling-contract worker, tests, guest sources, and executable inputs. The ordinary runs in `p1.log`, `c1.log`, and `s1.log` preceded the busy-pin, terminal, and socket extensions. Their direct_driver.py, populated.py, and reconciliation_trace.py digests were `7c1be09d68d200904ab15d406e86515fb8b83636aa9c77238d1477b07930b33b`, `953a125e706a5f548ca6a62669feaae062964adfa8f8865fa74554327bc11440`, and `7fe75fef4ec7e49f5c9f743e037a6cc8042273b6ff21621ecb8a6a1c6fcac0f8`. The enrollment and reconciliation worker digests remained unchanged across these guest runs.

```text
8147ae3d59decb09135ff8e85d8bcd328d50c504af91ca5ac73b74cc9ba413ca  scripts/apt_enrollment.py
37edd6abf572f7d5d91421fb13d224074c9d7f72a907216314693a4d27815019  scripts/runtime_reconcile.py
1cc78abe021d2dc17456f0cfa922e32649524ac331a214aabdbc22ba1e3311d6  scripts/tests/runtime_reconcile_test.py
741bc76ae7b46d2e6343c0f3634459c74015211351d119367a2ba13b762ba62e  src/scheduling_runtime.cpp
3e59ffb5858818c6470a5b9902d7304499eab9c6ae3cac73245c7e32b9697191  src/tests/rp1_gpclk_route_runtime_wiring_test.cpp
5a4417969b2049c2654bbf7b2385068bba3cc28232de7c65b42b9af896eff4ed  docs/development/apt-phase-1-fixture/ack_main.cpp
d20c4aea31fc4b7a74b608a3710fec6097fb2b53041dd5b742312838f801cf84  docs/development/apt-phase-1-fixture/application_ack.py
13fd6fce8c95043d6a98b9c64291a9be32fe6036c3dc45916c416bf835d43690  docs/development/apt-phase-1-fixture/direct_driver.py
fd1c0e135032787bb0cabc0cb5928bd1edb83288d3bbee3f3e3628011264b9b8  docs/development/apt-phase-1-fixture/enrollment_test.py
d31d415c601ea3d4cc3accf73d8b651db2cd914232ec3d7403d10fa40c853203  docs/development/apt-phase-1-fixture/populated.py
875e57a496e0f3a41b4f4515d8ad1ee269bec776c60d9df9b78021634da874c0  docs/development/apt-phase-1-fixture/provider_handoff.py
7ddf480170b72751fca8b6e7c57d302a66ccb96df200bae0c2cdba893dfd2645  docs/development/apt-phase-1-fixture/reconciliation_trace.py
6cb61495099023e3fa4f00b47dd35cdf2b6d7dc92ac717f22098e8022f840222  docs/development/apt-phase-1-fixture/run-populated.sh
78f7a685059ea91b95099c17ab5b3df8169fde81f325ef3766beac365397e99b  /private/tmp/wspr-phase2-115-run/ack-station
8ca67e8b3b6edf0aa6cf98e20549dee577a1138bb92d845183004f9ae79cbd6d  /private/tmp/wspr-supp-1797115770800/input/station
```

### D07 first migration in ARM64 guests

December 13, 2026. The tests used a disposable Debian Trixie arm64 guest per row, QEMU TCG with no network or attached station hardware, real systemd, APT, dpkg, DKMS, and a signed local repository. The base image contained the published RP1 1.1.2-1 package. Each clone started before station population, enrollment, or any provider release. The fixture used the RC executable for initial state conversion, then installed the reviewed hold-capable application in the script layout. Both application packages used that same application image with distinct ordering versions. The provider device, binding, release transport, and route acknowledgements were simulated.

| Starting station | First transaction and next action | Expected result after retry, follow-up upgrade, and new boot | Log |
| --- | --- | --- | --- |
| Selected GPIO4 | Driver first, then application | Keep the installer application through the driver upgrade. Restore GPIO4 automatically. | `ggpio4.log` |
| Selected GPIO20 | Driver first, then application | Restore GPIO20 without falling back to GPIO4. | `ggpio20.log` |
| Explicitly cleared GPIO4 | Driver first, then application | Keep the saved pin and leave the device neutral. | `gclear.log` |
| Selected GPIO4 | Application first, then driver | Preserve the selected device through application takeover, then restore GPIO4 after driver replacement. | `gapp.log` |
| Selected GPIO4 | Both signed archives in one invocation | Transfer service ownership and restore GPIO4 once. | `gjoint.log` |
| Never-selected provider | Application only | Keep 1.1.2-1 neutral with no route. | `gfresh.log` |
| Si5351 | Application only | Keep the alternate backend and 1.1.2-1 with no active GPIO route. | `gsi5351.log` |
| RP1 opted out | Application only | Preserve disabled enrollment with no provider ownership, binding, or modeled device. | `gdisabled.log` |

The application post-install script deliberately exited 73 once in each guest. The fixture checked that the hold survived, retried the installation using APT, upgraded the application from `4.0~phase1` to `4.0~phase2`, installed an unrelated maintenance package, and rebooted the guest. On the new boot the isolated target explicitly started the two previously running services and waited for automatic reconciliation. The application and maintenance processes used package-owned binaries and unit fragments. The web service remained inactive. Checks covered saved backend, pin, disabled transmission, managed settings and schedule record hashes, SQLite integrity, history content and inode, authority, migrated INI, credential sentinel and custom web file, completed migration receipt, empty dpkg audit, and preservation of a deliberately failed unrelated unit for the original boot. The driver cases required a single retirement of 1.1.2-1 and installed 1.1.5-1. The application-only controls never retired a provider.

**Corrections and negative evidence.** Application-first entry had required a completed driver ticket even when the driver had never changed (`aapp.log`). It now checks the idle installer state and binding again under the route lock, with separate evidence for explicit opt-out. Joint entry authenticates both archives, records prior service ownership, and journals retirement before moving the installer files. Recovery rechecks the native archive witness, provider intent, hold, and stopped services. The guest initially tried to open the retired executable during the unpack gap (`cjoint.log`). The corrected simulation exposed a startup race in the hook (`djoint.log`). The hook now waits for the running application to answer outside the reconciliation lock before consulting route state. Negative tests cover foreign and stale evidence, busy output, mismatched routes, lost custody, changed files, and interruption after each prefix of installer file moves.

**Limits.** These rows exercise idle migration. They do not establish live scheduled migration, actual radio behavior, production package compatibility with arbitrary Beta/RC installations, pairing interoperability, a running web server, or real device reactivation. The new boot checks persistence with a modeled provider and differs from a provider-declared reboot requirement. The independent scheduling and browser evidence above retains its original scope. Module signing was unavailable in the test kernels. QEMU logged unsupported autofs, offline hostname resolution, and synthetic kernel tree depmod warnings. The installer default remains `v1.1.2`. Phase 2 remains open.

**Reproduction.** The local evidence directory is `/private/tmp/wspr-115-e2e-dec13/d07`. The arm64 runner image was `wspr-phase1-populated:local` with ID `972c1af6d7a95487f2195db8fe3995a4c04e3f760485eecf652697c2dfe3f8b1`. The wrapper used `bash "$z/create" driver` to prepare a powered-off pre-enrollment disk (`pre.gz`, SHA-256 `9fb79dc95aa3f8729869811bea59dff6506c85739aaf0055904cf639d0fb6d7a`). For each case it restored a private copy, overlaid the reviewed hook and fixture sources with byte comparisons, and ran the migration entry point from `run-populated.sh` with 1152 MiB and three virtual CPUs. The corresponding full runner argument is `migration-<case>`. The released package digests are `30fd5b49902bbf7aff522d21794776dfd7fa54f4fb2f6f94f3a80ccd766f1da6` for 1.1.2-1 and `895e926bbc363b0371f8ba23faa936e0b17588f3b587beb646622e4ee05870dd` for 1.1.5-1. The local wrapper and logs are temporary evidence. The repository fixture contains the case definitions.

~~~bash
z=/private/tmp/wspr-115-e2e-dec13/d07
for case_name in fresh disabled si5351 clear gpio4 gpio20 app joint; do
    bash "$z/start" "$case_name" >"$z/g$case_name.log" 2>&1 || exit 1
done
python3 "$z/audit.py" gfresh gdisabled gsi5351 gclear ggpio4 ggpio20 gapp gjoint
python3 -B scripts/tests/runtime_reconcile_test.py
python3 -B scripts/tests/rp1_gpclk_dkms_install_test.py
python3 -B scripts/tests/installer_bootstrap_test.py
bash -n docs/development/apt-phase-1-fixture/run-populated.sh
git diff --check
git diff --cached --check
~~~

**Outcome.** All eight rows passed in the final repeat. Each serial log was checked for ordered evidence of the intentional failure, retry, service and route retention, subsequent upgrade, a single reboot, successful automatic reconciliation, and poweroff. Earlier partial runs, including a temporary launcher error, interrupted runner processes, and a missing fixture import, were excluded. Two review passes covered source identity, whitespace, syntax, 66 reconciliation tests, 20 provider installer tests, and 28 bootstrap tests per pass. The initial negative recovery test was corrected to supply a Trixie guest identity on macOS. No production installer selector changed.

SHA-256 of candidate sources, executable inputs, and final serial logs

~~~text
b94d01a59e5f908e3063946df80e633e90ffe727bab5713d576d01ca4a898590  scripts/apt_enrollment.py
36a7ebf0b5be9c08dde9605ed75a0637fa9b61d4de3df5edcda56951c9b80eb5  scripts/runtime_reconcile.py
6f6efbb2d1f2f5ce94d012058099d7cdffc227fed3b4622c8d9a364fa42fedcd  scripts/route_application.py
bec8748599662c91c7b7655c2c9daf8f9a6341bf851eaa7aedebf32a68a0fb2e  scripts/rp1_gpclk_dkms_install.py
5f18a192b0e768606d4d5d3b422f677843c49a3dd0e48c69c850e009b2eb6bda  scripts/tests/runtime_reconcile_test.py
a5178c28521635fe0d21b5d064e93bdec94e10b2d1b14bf75445e5280c187a2c  docs/development/apt-phase-1-fixture/migration.py
da9cf2b8c907ae0baee4bb8ff1d630a52b121f7ba59481a912b82a3252b93385  docs/development/apt-phase-1-fixture/direct_driver.py
1dec08a6b0f2faee552ccb4fd87cf10c8c2e3f21c00e717c52553d2bee2570ba  docs/development/apt-phase-1-fixture/populated.py
885a493608db2af75364aa74e04dddc8f0e6a9097fa2e60d1e13fd5f998e163e  docs/development/apt-phase-1-fixture/reconciliation_trace.py
e429c6ac38c9a6aee1368b483100eada81bfb041738a74c15f56446bcfbc80b5  docs/development/apt-phase-1-fixture/provider_handoff.py
34241686ef552725427f642ec83dbfd864a45fd03440db5bb27dfa47c89d2952  docs/development/apt-phase-1-fixture/run-populated.sh
599851291ef24fa94b30fe6484a69c7229a8259e3cd53118afcd0888b22535c2  /private/tmp/wspr-supp-1797115770800/input/rc
8ca67e8b3b6edf0aa6cf98e20549dee577a1138bb92d845183004f9ae79cbd6d  /private/tmp/wspr-supp-1797115770800/input/station
7b38dc1481c522c36ca1e642013e6533c056cf45912c640c51441594896a606d gfresh.log
8fe01a0861728393f8339f09771d35ac60dc573ceeecc8488f2636bb5e5e4b3e gdisabled.log
fd5eb215d187a7c7784430b3935913df8abd0f393a07f022b6b9f19df501ee86 gsi5351.log
411323f15525adf55cc424be53202439269788ac8e5473555d9f7f8a559a9cdb gclear.log
6f2e05893c1992718f1ae6fff21d0c1600dfa500efae10fe0508d940cd7abbf4 ggpio4.log
6437dd1661f873dad53d8be5dcb7179de4df083750b799a54646f87e50aabc7a ggpio20.log
ed5254fdaea4c7e13fd14cfd882acaf4f0e55774a6ce5b3090f7b9ac24750f0b gapp.log
6e178ae87e672b09737d0a7df47e63ac67329af3b3df8ec6e46554f1020fcb59 gjoint.log
~~~

### D07 enabled scheduling during first migration

December 13, 2026. Six isolated ARM64 guests passed the first transaction on a running, attributed installer station with GPIO4 selected and scheduling enabled. Each row ran twice. With Enable on Boot set to Always, the transaction started between slots. With Never, it interrupted an in-flight simulated slot. The two preferences were preserved independently of the running schedule. Each guest began without a provider handoff or hold.

| First APT transaction | Result in both guests |
| --- | --- |
| Driver only | Published RP1 1.1.2-1 retired once and 1.1.5-1 installed. The application and service units stayed installer-owned. |
| Application only | RP1 1.1.2-1 stayed installed without retirement or a driver ticket. APT recovered from the injected post-install exit 73 and transferred the application and units to package ownership. |
| Joint | The same application failure and retry completed both packages. RP1 1.1.2-1 retired once and 1.1.5-1 installed. |

The managed owner reported effective scheduling before migration. The idle override and single handback advanced the generation twice. Each interrupted occurrence recorded one cancellation and cleanup. After a missed recurrence, the first eligible simulated slot ran exactly once and completed. The guest compared station identity, settings, boot preference, History data and inode, retained files, and the web customization. It checked grant replay refusal, daemon identity, independent socket acknowledgment for provider replacements, preservation of the unrelated failed unit, an unrelated package installation, and an empty dpkg audit.

The application-only pilot refused the enabled schedule before unpack. The worker now records the effective scheduler and selected installer route under the existing lock. It requires the same boot, service policy, installer receipt, binding, and quiescent route plus an attributable idle transition and current process before it issues a private application grant. A negative test caught a process change between reads. Both application guests challenged the installed validator with six correctly digested invalid records before the valid submission. Missing authority, mixed ownership, invalid predecessor, substituted target, changed route, and stale settings all left the owner unchanged. The driver path still requires its own completed handback.

**Reproduction and limits.** Use the preceding D07 base, signed feed, and released package hashes. The local evidence directory is `/private/tmp/wspr-115-e2e-dec13/enabled`. The offline ARM64 build used `bash "$m/compile"` and the disposable simulator substitutions in `schedule_model.py`. The release migration utility populated state. The script and ordering package used the same instrumented executable. The local command `bash "$m/start" <case>` restored a separate base image, byte-checked the overlays, and booted QEMU TCG without networking or attached hardware. The corresponding runner argument is `migration-<case>` with the instrumented binary mounted at `/schedule-station`. Remove the single run prefix and .log from each filename below to obtain the case. Two initial runs lost their containers to memory pressure and were discarded. The evidence covers the first transaction with simulated execution and modeled device state. Later upgrades and reboot in the preceding idle matrix remain separate. Real provider electrical state, arbitrary predecessor binaries, production application packages, Pi hardware, and RF remain unqualified. The installer stays pinned to `v1.1.2`.

**Checks.** `python3 -B scripts/tests/runtime_reconcile_test.py` passed 67 tests, `python3 -B scripts/tests/rp1_gpclk_dkms_install_test.py` passed 20, and `python3 -B scripts/tests/installer_bootstrap_test.py` passed 28. The fixture syntax checks, serial audits, source hashes, index comparison, and whitespace checks passed.

SHA-256 of the serial logs, reviewed sources, and simulated executable

~~~text
ac83cf18b5a3447987a65dc31bb6dea17e4f39c9de28b0d602a9bfc9a142c629  edriver-on-Always.log
944853025e9fd7d6ab1c90b0d3b62b46582479f96fa319980155593b5a6ea1d6  cdriver-on-Never-interrupt.log
5c650e67b9117e91e39781b6bbd5c3b096ca404ebf111559dc34cec694580418  dapp-on-Always.log
69a32fab675346f76a1362c875c079296fbec9c605188b4db956977d2cfbc770  dapp-on-Never-interrupt.log
1e68826b249f812069f03eaafb8d111258e396fc3fba875cc2820f6328306ab7  ejoint-on-Always.log
136eb17aefda0a232852c864fc9e75d71cc25a791a365e702349cae15ba682b5  cjoint-on-Never-interrupt.log
13293ec9cd48444d20084b13c9570a758dfb980006a0f26f6ace4ee4ca824e4c  scripts/apt_enrollment.py
36a7ebf0b5be9c08dde9605ed75a0637fa9b61d4de3df5edcda56951c9b80eb5  scripts/runtime_reconcile.py
6f6efbb2d1f2f5ce94d012058099d7cdffc227fed3b4622c8d9a364fa42fedcd  scripts/route_application.py
bec8748599662c91c7b7655c2c9daf8f9a6341bf851eaa7aedebf32a68a0fb2e  scripts/rp1_gpclk_dkms_install.py
b1976d21f668483a5d15382fff172257d28847ad2a016d6cde867b018b686755  scripts/tests/runtime_reconcile_test.py
be056a71426571cc9c0ca4fbb149b0f1067c5fa722aa1abe18f0f78ffd71d7bc  docs/development/apt-phase-1-fixture/migration.py
4d22265c93ad7626737c75b4b42daf261e16b3eba014a6d82a5c10e8f689b3d5  docs/development/apt-phase-1-fixture/application_ack.py
f76b71fe23dd46fd8e16fc34d7b690caf411d41af2459ecedccfcdb6725dca5c  docs/development/apt-phase-1-fixture/schedule_guest.py
374dc090d13446d6bd6caa9da832590f64fa445b3b78eee0340337f1031934e6  docs/development/apt-phase-1-fixture/schedule_model.py
190c82fc1a59769c2506b294fc31170d422404fe89a572e27ff91b177b7faa81  docs/development/apt-phase-1-fixture/schedule_main.cpp
da9cf2b8c907ae0baee4bb8ff1d630a52b121f7ba59481a912b82a3252b93385  docs/development/apt-phase-1-fixture/direct_driver.py
1dec08a6b0f2faee552ccb4fd87cf10c8c2e3f21c00e717c52553d2bee2570ba  docs/development/apt-phase-1-fixture/populated.py
885a493608db2af75364aa74e04dddc8f0e6a9097fa2e60d1e13fd5f998e163e  docs/development/apt-phase-1-fixture/reconciliation_trace.py
e429c6ac38c9a6aee1368b483100eada81bfb041738a74c15f56446bcfbc80b5  docs/development/apt-phase-1-fixture/provider_handoff.py
b2ba2682dc7728df000d187220252ecb0c1b6ef710c80b58bc0161b86deee291  docs/development/apt-phase-1-fixture/run-populated.sh
a16471619fc3b08754c5461bdac2d7c63b9f2622eeaedd61d823b8fa97749036  src/application_control/advanced_runtime.cpp
24fda07fa89dcf929d58c073bd5bec423007e31a620bdd029055d712dd40c293  /private/tmp/wspr-115-e2e-dec13/enabled/station
~~~

### D08 and D09 reboot recovery and reporting

On 2026-12-13, two isolated Debian 13 ARM64 QEMU guests exercised a kernel restriction during the published RP1 1.1.2-1 to 1.1.5-1 APT upgrade. RP1 v1.1.5 reports `reboot.required=false`. This test does not establish that an ordinary upgrade or GPIO route change requires reboot. The fixture deliberately set `kernel.modules_disabled=1` with a required RP1 module absent. Linux cannot load that module during the current boot. A missing route, a generic provider error, and a different package’s reboot marker carry no such authority.

| Guest case | Evidence |
| --- | --- |
| `migration-driver-on-Never-module` | Interactive APT in a pseudo-terminal. The operator saw the reboot reason and the transmission hold. |
| `migration-joint-on-Always-module` | Noninteractive APT with the WsprryPi 4.0~phase1 fixture package. An injected configuration failure preceded the successful retry. The same reboot instructions appeared in captured output. |

Each guest completed package configuration and installed an unrelated package while scheduling stayed suspended. The existing reboot message and foreign package entry survived. Repeated checks added the driver once to the package list. The private transaction retained the boot identity. Same-boot retries granted no scheduling authority. A second boot retained the public warning before daemon startup and recreated the volatile markers when module loading remained blocked. On a third boot with module loading available, the worker verified the simulated provider, cleared the station warning, and resumed scheduling once at the next eligible slot. A further invocation skipped the completed transaction. The harness directed both restarts. The worker never requested a reboot.

The first assessment exposed an unrelated package blocked during configuration. The correction permits ordinary package work after the protected archives finish configuration while retaining the driver hold. A second assessment found duplicate journal entries from stderr and syslog. The final assertions require one journal message per recovery invocation. Both scenarios used independent copies of the populated disk with the current worker and fixture sources checked byte for byte. The isolated boot target checked the installed multi-user target dependency and explicitly started the recovery service under controlled boot conditions. Normal Raspberry Pi startup, physical module activation, and RF remain unqualified.

Chrome tested the shared warning and Maintenance link on Operation, Logs, Spots, Setup, and Maintenance without a running daemon at 1440 and 390 pixels. The PHP fixture used a temporary public status directory. Warning changes retained focus and text in a draft probe. The browser test covers presentation separately from guest recovery. The worker, reboot, installer, and bootstrap suites passed 119 tests in total. UI unit, Setup startup, concurrent browser, and station warning checks passed.

D08 and D09 are covered for this kernel condition and both APT front ends. The [D01 follow-up](#d01-d11-and-d12-guest-results) covers the actual unattended upgrader. There is no claim of a positive reboot request from the published provider. At that milestone the installer remained pinned to `v1.1.2`.

Final guest serial logs and selected source SHA-256 values

```text
cc4e8ecb5efeebc30c5fead83b92dbc002759cac76ec59bff2866984cd29a67c  cdriver-on-Never-module.log
dc1deddd0cc399ceb77a5b713c160a9edf1f7c16162052da719bee7751200c34  cjoint-on-Always-module.log
436de4fecc5908279319951e962d8d88285020033ebfd453b4ac1f9279bef966  scripts/apt_enrollment.py
b1f0185cc0358c6c09ec8950f00a9fb62d50ee2408a357aaeb8968424273d656  scripts/tests/apt_reboot_test.py
185ab8d26606204a2620737e49dbdecf61941aabb7d8133b88fa5032872014ce  docs/development/apt-phase-1-fixture/migration.py
7db2a4efb5249c5b4cd0345f600f286c164d80f4c960225967b95d365229d6f3  docs/development/apt-phase-1-fixture/run-populated.sh
c4119c1385493501c1652368dd4d7fff339734967c044b4db7623b599dd3f38f  WsprryPi-UI/tests/station_warning_browser_test.js
```

### D01 D11 and D12 guest results

The 2026-12-13 follow-up used the same uncommitted feature checkout and pending merge described above. Three independent Debian 13 ARM64 QEMU disks used real systemd, APT, dpkg, a signed local repository, the published RP1 packages, and the simulated station and provider fixture. Guests had no network or physical devices. A fourth guest repeated the controlled-clock cases. The WsprryPi installer still selects RP1 `v1.1.2`.

| Decision | Test and result |
| --- | --- |
| D01 | Passed. Debian `unattended-upgrades` 2.12 ran `unattended-upgrade --debug` with minimal steps and automatic reboot disabled. It selected only RP1 1.1.5-1, retired 1.1.2-1 once, and completed without a preparatory stop or operator action. The installed station retained GPIO4 with transmission off. Invocation IDs, PIDs, restart counters, and service policy matched the initial snapshot. The recovery journal had zero new service jobs. The earlier interactive tests remain applicable. The fixture invoked the actual upgrader directly without waiting for a calendar timer. |
| D11 | Passed. The startup worker retries exit 3, a starting state, or a read timeout within ten seconds, with a maximum five-second settings read and a 250 ms delay between probes. Other failed settings commands return immediately. The maintenance idle check respects the remaining ten-second budget. The browser retries transport failures and HTTP 408, 429, 500, 502, 503, and 504 every five seconds within a 45-second window. It immediately reports authorization or malformed host responses. Tabs sharing local storage retain the same deadline across reloads. With storage unavailable only the page deadline is available. A successful check resets the window. Retry makes a single read after timeout, coalesces repeated clicks, and cannot replay a package transaction or authorize transmission. The tests covered elapsed time, failure, successful recovery, expired checks, and stale responses after navigation. |
| D12 | Passed. Application-only and combined migrations used a running, disabled daemon. Maintenance was enabled but stopped in the first guest and running in the second. Web was disabled and inactive, then masked before reinstall. Each affected running service restarted once for migration and once for a changed executable. No service restarted on byte-identical application reinstall. No intermediate start appeared during combined replacement. Stopped services, masks, enablement, and an unrelated failed unit survived. The application-only journal checks examined 23, 0, and 19 records. The combined checks examined 27, 0, and 23. The changed executable was an altered fixture ELF with a distinct digest. |

The initial unattended test incorrectly required a service journal event. The corrected check compares live identities and rejects start, stop, or restart jobs. The initial application hook stopped services on identical reinstalls. The worker now retains a protected configured archive receipt, compares the authenticated archive and running images, and rechecks continuity during dpkg configuration. The first rerun exposed dpkg's intermediate unpacked state. Only the held transaction accepts the matching intermediate version and architecture. A mismatched or disappeared running image cannot use the optimization. A keyboard test that depended on background polling now sends an actual Enter keystroke and requires the immediate invalid-response message.

#### Reproduction and evidence

Use the populated runner described above with the D07 simulated station at `/schedule-station`. For `migration-unattended`, mount the Debian 13 arm64 unattended-upgrades package and dependencies at `/unattended` read-only. The guest enables only the fixture’s trixie origin. The local replay used the D07 pre-transaction disk and verified the replacement fixture and worker bytes before boot. The log directory on the Mac is `/private/tmp/wspr-115-e2e-dec13/close`.

```sh
x=/private/tmp/wspr-115-e2e-dec13/close
bash "$x/start" unattended
bash "$x/start" policy-joint
bash "$x/run-retry" policy-app
bash "$x/run-clock" clock
python3 "$x/audit"
```

The two final assessments verified the source hashes and serial traces, checked both Git diffs and the preexisting index, and ran the focused Python and UI suites. An earlier sandboxed UI run could not bind the loopback port. The permitted local reruns passed. Isolated guests logged hostname resolution and unsupported autofs warnings. The fixture intentionally failed its unrelated sentinel service and checked that its failure identity survived.

```sh
export x
bash "$x/check" audit1
bash "$x/check" audit2
make -C src -j4 build/bin/profiles/controller/controller_only_production_fixture BUILD_PROFILE=controller SUDO=
cd WsprryPi-UI
npm run test:unit
WSPRRYPI_CONTROLLER_FIXTURE="$PWD/../src/build/bin/profiles/controller/controller_only_production_fixture" node tests/controller_mode_browser_test.js
WSPRRYPI_SETUP_SCREENSHOTS="$x/finalshots" node tests/setup_startup_browser_test.js
node tests/setup_startup_browser_test.js --concurrent
node tests/station_warning_browser_test.js
```

The final clock run executed the Node.js 22.24.0 browser state machine and five Python worker checks on ARM64. The focused local Python suite passed 124 tests across apt_retry, apt_reboot, runtime_reconcile, rp1_gpclk_dkms_install, and installer_bootstrap. The UI unit suite, production controller browser fixture, Setup startup, concurrent edits, and station warnings passed. Chrome checked 1440 px and 390 px layouts, keyboard Retry, elapsed and expired status, reconnect, untouched reload, and retained drafts with local test peers. Browser renders were separate from guest systemd checks. No calendar scheduling, physical Pi startup, RF, or production WsprryPi release package is qualified here. The existing later-phase package checks still apply.

Selected input and serial log SHA-256 values

```text
c0366294e8921e9789b3ceb00cbabc328ca6683f0c1b2f92378a1c31f2c228a1  scripts/apt_enrollment.py
7365f38c7ce8be7e8d605b80d6ee73018ca3574b94066db2bccdc5dcf9b534ca  scripts/runtime_reconcile.py
bec8748599662c91c7b7655c2c9daf8f9a6341bf851eaa7aedebf32a68a0fb2e  scripts/rp1_gpclk_dkms_install.py
7a44a0bf92e9d36551d353140280a20f8ba6513b0369c51c658b7148752f8b2b  scripts/tests/apt_retry_test.py
e9ae28cdec8096d1e117803ea1d03737d982171be5ec785fcbbe5fbc1429b319  src/Makefile
7b0ba91c39700ada5cd4649da15ac270ae748dfee2e7507bd1601b9f6d81eb35  WsprryPi-UI/data/controller-mode.js
675790ae7b4019597237b109c49c1277a61c7f17b753e8e39dab1a5fc4969c84  WsprryPi-UI/data/page_shell_start.php
17a8fcdfd958cb5f2d4d4a0aaad2bfc71e2b84c85ab7301051459bd8829a34a8  WsprryPi-UI/tests/controller_mode_browser_test.js
8724251e6420b66863bbc13cb6f1596661eb414b1e6f85f6e8521201848b8411  WsprryPi-UI/tests/host_retry_test.js
8f370e112c3a0d5007ce80d36e66417204c66a0bc28418451f1fcf095d506a56  WsprryPi-UI/tests/setup_startup_browser_test.js
601d1d9442edc27f6dd44d5aa97fd2ae747cdf4ccd91414f7df8eb5622c8f8d3  WsprryPi-UI/package.json
b09feb5585fa85308a03a4532c664a85babc5914e3b4cfde9c349f0d9a737656  docs/development/apt-phase-1-fixture/migration.py
287a51282f1032026efbf45080dec4f3020f0f75c62d330deca0c85d8181712a  docs/development/apt-phase-1-fixture/run-populated.sh
24fda07fa89dcf929d58c073bd5bec423007e31a620bdd029055d712dd40c293  /private/tmp/wspr-115-e2e-dec13/close/station
1355c5080b3e532bb064681cc0f1e561c75f9deefe7863c4d82880f509855fe3  final-u.log
9573231576bb7c5a52c8bf7f8ab11a135b4df613df120c9150b47e554515b790  final-j.log
5191a8d8a0ace7ce7f27afeb627eaa4dfc4face3ecb648c1f2f924ce08521e06  final-a.log
8d74198fe5d0b8d3b144eedf1243ab3ef48de2cbe67eaec00650a41400b6a966  clock.log
```

### Managed upgrade implementation

**Historical pre-1.1.5 station evidence, Phase 3 held.** The preceding disposition and hashes describe the earlier run. The [supplement](raspberry-pi-os-apt-phase-2-managed-upgrades-prompt.md) governs this run. The same pending merge, arm64 environment, release assets, and ordering packages were used with local changes. WsprryPi remains pinned to v1.1.2. No provider, lock protocol, shared control schema, or host installation changed.

| Decision | Observed result and remaining acceptance work |
| --- | --- |
| D01 | Baseline provider and combined controls reproduced the pre-unpack refusal with 1.1.4-1 selected. Interactive and unattended success remain blocked. |
| D02 | Idle return only. Upgrade startup persists Transmit off. The predecessor route observation cannot distinguish maintenance suppression from a later accepted disable. Require authoritative intent and conditional restoration before testing all four intent and boot combinations, missed slots, and exactly-once next-slot resumption. |
| D03 | First-driver runs interrupted release after binding removal, checked restart under custody, rebooted, interrupted unpack, and retried separately via APT and direct dpkg including interrupted acceptance on the latter. Both reached automatic modeled GPIO4 handback and a subsequent boot. Repeat all crash boundaries with general admission and independent acknowledgement. |
| D04 | Preserved native receipt refusal and the existing lock. A separate owner probe rejects reuse of a completed ticket for a different plan. Archive stream, unrelated update, and custody tests for general admission remain open. |
| D05 | Route failure keeps the selection hold and publishes a fixed advisory code. Tests reject stale identity and prevent duplicate restoration. Busy-pin correction, clear, alternate route, Si5351, and subsequent boot still need end-to-end evidence. |
| D06 | Both successors selected in the negative control. No successful combined replacement, split ordering, or interrupted joint recovery. |
| D07 | First-driver recovery now checks saved GPIO4, application observation, and modeled selection together. The application-only ordering upgrade passed separately with 1.1.2-1 retained. Legacy neutral entry does not qualify automatic migration or subsequent completed-route admission. Test cleared, opted-out, and alternate stations independently. |
| D08 | Reboot under custody exercised. No authoritative reboot-required disposition in the tested provider handoff. Missing binding alone cannot authorize a reboot request or completion. Pending, same-boot rejection, and repeated unusable boots remain open. |
| D09 | The common page shell can render a persistent route failure without the daemon. The multi-channel reboot warning and shared marker preservation remain unimplemented. |
| D10 | Previously verified local Setup retains edited drafts during connection loss. Save requires restored authority. See the installed-station follow-up for concurrent edits during interrupted APT. The installed guest rejected a stale save after handback and retained the local draft. Concurrent edits across a guest reboot remain open. |
| D11 | Existing reconnect progress inspected. No durable cross-tab retry budget or definitive-versus-transient provider classification proved. |
| D12 | First-driver checks include startup jobs and an unrelated failed unit. Application-only retention does not prove minimal restart counts. Exercise stopped, masked, disabled-running, web-disabled, identical reinstall, and joint restart policy. |
| D13 | Only after native completion can route recovery report separate operational failure. A failed advisory write emits a diagnostic. Real package health, unrelated follow-on work, and genuine configuration failures alongside route faults remain to be verified. |

#### Reproduction and review

Use the reproduction loop above with the named modes. Local evidence directory is `/private/tmp/wspr-supp-1797115770800`. Baseline `provider` and `combined` produced `base2-provider.log` and `base2-combined.log`. The baseline driver run reproduced the teardown gap but exited 137 before completion. Subsequent `driver`, `driver-apt`, and `app` runs produced `m1-dpkg.log`, `m2-apt.log`, and `m1-app.log`. The two driver traces show `AUTOMATIC_IDLE_HANDBACK` with transmit false followed by `DIRECT_DRIVER_VERIFIED`. These runs used modeled manager replies and acknowledgement. Guest results precede final advisory handling and migration hardening. Repeat with the final candidate before qualification.

Run `python3 -B docs/development/apt-phase-1-fixture/completed_ticket_probe.py "$r114/scripts"` against c8deaf48. With validation and storage isolated, the released apt-check accepts the identical plan and state. Changing either independently yields `another native plan is pending` even at phase complete. The provider owner must support authenticated transition to a successor while preserving same-plan retries. Never remove or replace its ticket from WsprryPi.

Run the guest separately with mode `ack` using the application inputs. The [socket probe](apt-phase-1-fixture/application_ack.py) requires a fresh service peer, PID, token, route, and disabled output. It failed by timeout in `ack1.log`. The daemon reported that it could not acknowledge idle application readiness. The production gate in [scheduling runtime](../../src/scheduling_runtime.cpp) requires RP1 while explicit simulation selects the simulated backend. A hardware-free model below this gate is needed. Copying a PID into a fixture reply provides no positive evidence.

Linux arm64, offline with cached dependencies, hardware access disabled, from `src` in a disposable copy. The focused run passed (`m-last`, controller checks skipped 1 of 17 and 3 of 11). The final standalone reconciliation rerun passed 48 tests (`r-unit2`).

```bash
export WSPRRYPI_DISABLE_HARDWARE_ACCESS=1
python3 -B ../scripts/tests/runtime_reconcile_test.py
make -k -j3 SUDO= BACKENDS=simulated ANCILLARY_GPIO=0 pi-managed-main-test rp1-gpclk-route-service-test rp1-gpclk-route-runtime-wiring-test rp1-gpclk-dkms-installer-test
python3 -B ../scripts/tests/installer_bootstrap_test.py
make -j3 SUDO= BUILD_PROFILE=controller controller-transmitter-boundary-test
make -j3 SUDO= controller-binary-test rp1-gpclk-route-service-test rp1-gpclk-route-runtime-wiring-test pi-managed-main-test
```

Disposable enrollment runs of `WSPRRYPI_DISPOSABLE_APT_FIXTURE=1 python3 -B /src/docs/development/apt-phase-1-fixture/enrollment_test.py "$mode"` under the pi5 board fixture passed for fresh, app, and combined (`r-*.log`). These ordering fixtures do not prove active managed admission. The two macOS controller commands above skipped 13 of 17 and 1 of 11 respectively.

From `WsprryPi-UI`, the following checks passed. Chrome 158 desktop (1440 × 1000) and mobile (390 × 844) review covered interrupted Setup, route progress, and the notice with an isolated status source. Review found a blur event could mark an untouched draft dirty. Retesting after limiting draft detection to actual input passed. The warning links and wrapping were inspected. No live station, RF, Windows, CI, or signed production package qualification was performed.

```bash
php -l data/page_shell_start.php
php -l data/page_warning.php
for test in scheduling_client_test scheduling_editor_browser_test rp1_route_ui_test configuration_recovery_client_test setup_startup_browser_test; do
    node "tests/$test.js"
done
```

Review also found that an installed predecessor need not expose a new verification command. The enrolled coordinator now verifies the completed handback under the existing lock. An advisory publication or cleanup error cannot reverse native completion. The open owner, scheduling, and acknowledgement findings prevent two clean assessments.

#### Local source and evidence fingerprints

The following hashes identify the reviewed worktree overlay and individual logs. Earlier runs are bounded by the differences above.

| File | SHA-256 |
| --- | --- |
| `scripts/apt_enrollment.py` | `7cb246c2db1775e083a31884a6eb49efdc821693ee84dbf3b903d517c237a243` |
| `scripts/runtime_reconcile.py` | `898bb623d881cad32aa5abeff0fde34a993546c9ce3aca0b8429f84e71b2fd69` |
| `scripts/tests/runtime_reconcile_test.py` | `0e3d423bd5f27e4abec2d940c4f73df2b8e6e72018780e9ae18b2939b900ce33` |
| `WsprryPi-UI/data/page_shell_start.php` | `372dfc714df7849f5582141e11908937df56853d9c9ce5e3c7ba73e87e8a4dbe` |
| `WsprryPi-UI/data/page_warning.php` | `570798f2ca8facb46e3dff853ce6eb7454bd3ff0c66d992caa5a767a75645f81` |
| `WsprryPi-UI/data/setup-targets.js` | `58ab7ed2defecdba01c0c276927898baf6b0f03f1b9cb4f825c9cfaeed11e16f` |
| `WsprryPi-UI/data/scheduling-editor.js` | `3e16daa7723a08ab09ebb508933c6e7e31c305c66e2dd86d3bffd9b3e97a14b5` |
| `WsprryPi-UI/tests/setup_startup_browser_test.js` | `9e8eef9ba62313b2c388f36e681e1f8c878177f6aa8febfa51714483a31d37ba` |
| `docs/development/apt-phase-1-fixture/application_ack.py` | `215aea6b84c2e8d51b0ddd7d6cdd7e933a1d10339687fbea25e466788846bdcd` |
| `docs/development/apt-phase-1-fixture/completed_ticket_probe.py` | `798f309e48b5ef7e0f5b797f195f8cc3f0ead361dec262bdd21b8ba7647c71b0` |
| `docs/development/apt-phase-1-fixture/direct_driver.py` | `db774e50cc260abf9d2ee23a9721cfe912725c66f093690b41d4d6063800b499` |
| `docs/development/apt-phase-1-fixture/populated.py` | `f1a6ec5297c1572bc666bbefc282f22664bc02c77e935b491f2d50b48eac4010` |
| `docs/development/apt-phase-1-fixture/provider_handoff.py` | `66458032aca0c71363100d8e6b08a67c83a455530eb18ee9ad6cb72b2281f5f4` |
| `docs/development/apt-phase-1-fixture/reconciliation_trace.py` | `1886a2edd4da9e25b1d54758dfe0a8f36d4549e74bc6df9e7bf5fc476345bfe6` |
| `docs/development/apt-phase-1-fixture/run-populated.sh` | `571f577f5b47fba796aca0405b745c6d72c8f97aae7f39c55a2102563c7dfe66` |
| `base2-provider.log` | `bbc5177317fbe3b5b3d7397e7fc47c77cb0a5c999a72236538536e6100c3e56c` |
| `base2-combined.log` | `1097672c07690339f004e7771ebe22e45369be39e9174c20fa50a461d2f76eea` |
| `m1-dpkg.log` | `bb93dd9563fea06bd0cfe1434d81369946a7cba787b62547a819cae25a131fcd` |
| `m2-apt.log` | `3e06da6019016d4b155e2bc075e0a644a93e0a3bf31133fa6b9e04a427875b74` |
| `m1-app.log` | `158da326561507c12859233c3bbc7fded595ec830ef069ca492795d3b166e3cb` |
| `ack1.log` | `8480ae4bd957737fc65138e6ab99320524aba2ac6e3aa332d99916d45a336a48` |
| `m-last` | `0c9cb84b5476b1aaf01041b52e33d9a9e03c0b75f0ac98d4fb105e31d4ce1893` |
| `r-unit2` | `c653ad26f90477f625f844b4cdc0542da56c929425e34147d165acb0fd8aee8f` |

## Original qualification

**Original Phase 1 hardware-free transaction gate passed.** The populated station completed the provider release, application package takeover, interrupted configuration, reboot, direct dpkg retry, explicit route selection, and subsequent reinstall. The standalone provider and general enrollment cases also passed. Phase 2 owns provider release qualification across the supported targets.

## Adversarial reassessment

The reassessment passed on the uncommitted WsprryPi and provider feature checkouts at `217ab932` and `9b2f92b4`. The final populated test package had SHA-256 `cd8b33f530780da0e926d17b6635d45d719a1910d805bb329d0190a68693e4ee`. After correcting the challenged inputs, the same transaction completed direct dpkg retry, preserved the station data, restarted the packaged services idle, accepted explicit GPIO20 selection, and preserved that selection through reinstall. The final guest emitted `POPULATED_TAKEOVER_VERIFIED`. The per-kernel conflicting metadata check was additionally exercised in the paired upgrade and reinstall containers.

| Boundary challenged | Acceptance criterion |
| --- | --- |
| An installer replaces the running executable with an identical copy | Before taking ownership, compare each active service's main process image to the reviewed executable inode. Recheck the packaged process after starting it. A matching hash at the pathname alone cannot identify the process. |
| A packaged service file changes during interrupted configuration | Compare the vendor unit bytes to dpkg's installed checksums before changing enablement or starting services. An added `ExecStartPre` with the original `ExecStart` must keep the station held. |
| The old route reappears while the receipt still says neutral | Check live, bound RP1 readback under the selection lock both before retirement and before package handback. The offline device fixture shares its route state across processes and reboot. Corrected readback permits ordinary retry. |
| The installed predecessor changes after its receipt was removed | Retry revalidates the predecessor before granting permission for native replacement. The provider keeps the retiring journal and dpkg has not unpacked the successor. |
| An installed module targets a different kernel | Check the version and vermagic of each successor module and the presence of each predecessor kernel's pair. Changed artifact bytes and conflicting per-kernel readback both block successor acceptance. |

The provider checks used `python3 -B tests/check_provider_lifecycle.py` (152 cases), `python3 -B tests/check_provider_update_integration.py` (5 cases), and the paired `provider_handoff.py` fixture for the released upgrade and identical-version reinstall. WsprryPi checks used `python3 -B scripts/tests/route_application_test.py` (9 cases), `python3 -B scripts/tests/runtime_reconcile_test.py` (40 cases), the native `enrollment_test.py` fresh, app, and combined cases, and the separate `run-reboot-probe.sh` guest. The full populated-station command and its data assertions are recorded below.

## General enrollment and independent maintenance

The [enrollment helper](../../scripts/apt_enrollment.py) installs a scoped keyring, transaction helper, APT hooks, dpkg hooks, and startup conditions before exposing the signed source. Its enrollment record binds the machine, suite, architecture, primary key fingerprint, guard file hashes, and web and RP1 choices. An interrupted enrollment can repeat the same inputs. The candidate entry point is `python3 scripts/apt_enrollment.py enroll --repo URL --key PUBLIC_KEY_FILE --fingerprint PRIMARY_FINGERPRINT`. Fresh defaults are web enabled and automatic provider eligibility. An existing package installation defaults to preserving both choices. Explicit `--web disabled` and `--rp1 disabled` survive a repeated enrollment. Applying those preferences during provisioning belongs to the application package.

APT checks the actual candidate archives against the enrolled trusted package index. A durable hold closes the Pi recovery worker's job admission under its existing command lock. The package helper asks the running maintenance owner to confirm idle through the root CLI, or checks the locked registry when the unit is inactive. It stops active station services only after admission. A retry must match the recorded archives. Handback requires unpack and configuration observations for every protected package and matching installed versions and architectures. The helper supplies the existing upgrade-idle startup flag when restoring a previously active backend. The one-time RP1 release and route-selection authority remain with the separate provider handoff.

| Trixie arm64 test | Observed result |
| --- | --- |
| Fresh enrollment and installation | Wrong fingerprint, changed guard configuration, and an archive outside the signed index were refused. Interruption before source publication left the hooks in place. Retry and repeated enrollment succeeded. APT installed the application ordering package. Controller and non-Pi identities were refused. |
| Package-owned application upgrade | An independent, in-progress restore upload prevented `apt-get upgrade` before unpack. After cancellation, backup and restore requests received busy responses from the linked maintenance service before and after native unpack, during application configuration, and while half-configured. Direct `dpkg --configure -a` recovered. A new upload succeeded after handback. Identical-version reinstall also passed. |
| Combined upgrade | APT upgraded the application ordering package from 1 to 2 and the passive released provider from 1.1.1-1 to 1.1.2-1. Configuring the provider alone kept the hold. A deliberately failed application postinst also kept it. APT retry completed both packages and reopened maintenance. The combined reinstall passed. A managed provider receipt and an unrecognized service command each prevented admission. |
| Kernel reboot during interrupted configuration | A separate ARM64 QEMU guest retained the general transaction on ext4 across two boot IDs. The production recovery worker refused startup before reboot, after reboot, and inside direct dpkg retry. After successful configuration the worker opened its registry. The same guest repeated the RP1 route-selection checks. |

The [native enrollment fixture](apt-phase-1-fixture/enrollment_test.py) uses a throwaway signed repository and real APT, dpkg, DKMS, linked WsprryPi local control, and Python maintenance worker. Its service adapter deliberately leaves the broker running when it models a stop, so a busy refusal proves the admission rule independently of socket availability. The application archive is an ordering fixture. Pi model data and systemd are fixture bindings. The reboot test supplies previously admitted archive and service facts. Neither test operates transmitter hardware.

The adversarial baseline admitted a restore upload when the backend failed to restart after successful dpkg configuration. The corrected protocol keeps independent jobs blocked during service restoration. Each native dpkg invocation under the transaction checks the enrolled identity, guard files, and inactive service state again. On handback, the helper verifies configured packages, the installed executable, the effective service commands, active state after start, and the maintenance worker's idle acknowledgement. It preserves a previously inactive maintenance unit when the backend pulls its systemd dependency. An atomic directory rename releases the job gate and temporary startup policies together.

Both upgrade cases passed with an interrupted backend restart, a successful service start command that left the service inactive, and a changed command, machine identity, or missing executable on retry. Restarting the actual maintenance broker while handback was pending still allowed status reads and refused uploads. An interruption immediately after the final rename left cleanup retryable. The application-only case also interrupted a same-version reinstall before unpack. Missing native completion evidence kept the station held, and reinstalling the exact version completed the transaction. For a failed service handback, correct the reported condition and run `sudo /usr/bin/python3 -EsB /usr/local/lib/wsprrypi-apt/enrollment.py finish`. This rechecks ownership and service state before releasing the hold.

The final review runs used application fixture SHA-256 `a4eb14aee931693ab39fbccf47364fbbc74813dae5ea83be82afa37cbb69583a` for fresh install, `5e418a144d58f9e4342ab170cfee8c1792e1deb09adf5f2f4e3d2f5f4f866364` for application-only upgrade, and `f91287e6b53fb5e88eab3fbe13cb8836223c355eb359db0bd7a864c4d6c3a9dc` for combined upgrade. The released provider archive SHA-256 was `30fd5b49902bbf7aff522d21794776dfd7fa54f4fb2f6f94f3a80ccd766f1da6`.

Reproduce in three **separate disposable containers** based on the previous Trixie provider fixture image with `gnupg`, `apt-utils`, and the linked executable's runtime libraries. Build `make -C src BACKENDS=simulated ANCILLARY_GPIO=0 SUDO= build/bin/recovery_maintenance_fixture` on compatible arm64 Linux. Mount that binary read-only at `/input/maintenance-fixture` and the candidate checkout read-only at `/src`. Disable networking and set `WSPRRYPI_DISPOSABLE_APT_FIXTURE=1`. Run `python3 -B /src/docs/development/apt-phase-1-fixture/enrollment_test.py CASE` once each for `fresh`, `app`, and `combined`. Each run prints the tested archive hashes and its PASS line. The reboot recipe below additionally requires `MAINTENANCE_RETRY_VERIFIED`. The recovery jobs suite passed 24 tests and the linked three-process backend, web, and maintenance regression passed.

### Standalone provider installation

In a separate offline Trixie arm64 container, neither `rp1-gpclk-dkms` nor `wsprrypi` was initially installed. Running `apt-get -y install /fixture/released.deb` installed the released `rp1-gpclk-dkms` 1.1.2-1 package. `dkms status` reported installed modules for `6.18.50+rpt-rpi-2712` and `6.18.50+rpt-rpi-v8`. WsprryPi remained absent, no managed provider receipt was created, and the module was unloaded. Runtime activation and route selection require separate action. The disposable guest used the pinned archive directly and matching kernel headers.

## Populated station takeover

The [populated station fixture](apt-phase-1-fixture/populated.py) boots systemd as PID 1 in an offline Trixie arm64 QEMU guest. The released RC executable migrates a customized INI into SQLite. The reviewed, hold-capable station binary starts in the script layout before takeover. The backend and maintenance services run, the web service is disabled, and the History owner writes authenticated publications including a committed WAL record. The provider upgrade uses the released 1.1.1-1 and 1.1.2-1 archives, native dpkg and DKMS, and synthetic RP1 readback. Kernel modules are built for the two staged Pi ABIs. No RP1 hardware is attached.

The candidate enrollment accepts the four reviewed predecessor files (the executable and three local unit fragments) only after a completed provider release and a pending explicit selection. The fixture challenges that attribution by modifying one unit. It compares package ownership, effective systemd commands, enablement links, and running executable identities. The retention comparison includes station settings, identity, credential fixture, History rows, and both stores' integrity. Initial schedule adoption belongs to station setup and precedes the retention baseline.

Reproduce using the [populated guest image](apt-phase-1-fixture/populated.Dockerfile) and [VM runner](apt-phase-1-fixture/run-populated.sh). The runner needs the enrollment guest with both target kernel headers and the old provider installed, the QEMU reboot image, and read-only mounts for the application checkout at `/src`, candidate provider checkout at `/provider`, clean v1.1.2 checkout at `/release`, and v1.1.1 manifest directory at `/previous`. Mount the v1.1.2 manifest, released aarch64 Trixie RC executable (`rc`), stripped candidate (`station`), matching recovery helper (`age`), and `build/bin/history_retention_migration` (`history-owner`) at `/input`. Build the candidate with `make -C src BACKENDS=simulated ANCILLARY_GPIO=0 SUDO= build/bin/wsprrypi_debug build/bin/history_retention_migration` in the native ARM64 build environment. Invoke `bash /src/docs/development/apt-phase-1-fixture/run-populated.sh` in the disposable runner with networking disabled. The guest creates and signs its own application package. Script and package installations use candidate executable SHA-256 `88c8fb88dc6128f36cc378835fc805bf2621e2357a659001dfb005925ae4d748`.

The passing application archive was `wsprrypi 4.0~phase1 arm64`, SHA-256 `cb9980a9a6898a3fec79bd579fbe995f17f431efa70a9ec01a5611bd592f9dc8`. The modified web unit was refused before unpack. After its original bytes were restored, the test interrupted application configuration and rebooted the same disk. Independent service starts were blocked on both boots. Direct `dpkg --configure -a` restored the active backend and maintenance worker from `/usr/bin/wsprrypi`, with all three unit fragments owned by the package under `/usr/lib/systemd/system`. Web stayed disabled. The retained records matched the pre-takeover baseline through a backend restart, explicit GPIO20 selection in the device fixture, and identical-version APT reinstall. The old GPIO4 route stayed inactive and Transmit stayed off. The History comparison covered three authority rows, five publications, one native record, and the timeline. The run emitted `POPULATED_TAKEOVER_VERIFIED`.

The initial packaged-worker test failed closed with the obsolete script executable path. The verified binary resolves its own packaged path. The reboot regression also verifies that the operator switch remains unavailable inside the configure script and becomes available after handback. The fixture uses a synthetic Pi board identity and RP1 hardware adapter. Real systemd, native package hooks, app processes, and database owners run inside the guest. This gate covers the candidate software contract on Trixie arm64. Full Raspberry Pi OS and hardware qualification remain in their assigned phases.

With the fixture inputs described above, run from the WsprryPi checkout:

```sh
fixture=docs/development/apt-phase-1-fixture
docker build --platform linux/arm64 -t wspr-phase1-populated:local - < "$fixture/populated.Dockerfile"
docker run --rm --network none --entrypoint /bin/bash \
  -v "$PWD:/src:ro" -v "$provider_checkout:/provider:ro" -v "$release_checkout:/release:ro" \
  -v "$previous_manifest_dir:/previous:ro" -v "$station_inputs:/input:ro" \
  wspr-phase1-populated:local "/src/$fixture/run-populated.sh"
```

## Native provider package handoff

The station coordinator runs `runtime_reconcile.py takeover-package PRIVATE_PLAN_DIRECTORY` outside APT. The directory is the existing root-private prepared provider plan with its pinned facade, release archive, source checkout, and acknowledged plan digest. The selected facade must implement `apt-check`, `apt-release`, and `apt-accept`. An unmodified v1.1.2 facade lacks those verbs. Both candidate checkouts are required.

WsprryPi checks the candidate before quiescence, holds the station through native package work, and verifies the archive stream APT actually passes to dpkg. The provider journals its predecessor before retiring its runtime and receipt. APT runs the released package scripts and DKMS. Successor acceptance requires the native success witness, the configured version, installed files, module inventory, and neutral runtime readback. Only then can WsprryPi hand control back for explicit route selection. The privileged coordinator can resume after interruption by repeating the same command with the original plan. Raw dpkg configuration alone does not open route selection.

The application candidate used uncommitted changes over `217ab9322ffa9c0dee00eeba9eae284296ca02fe`; the provider candidate used uncommitted changes over `9b2f92b4ed7b67829d7db7bdee9e05ee2fd04bcd`. The verified provider archive SHA-256 values were `a4596aa61e5901289f8d02ff2f9207a6a396b7ab369dab43b669b6a8f6a42a94` for 1.1.1-1 and `30fd5b49902bbf7aff522d21794776dfd7fa54f4fb2f6f94f3a80ccd766f1da6` for 1.1.2-1. The fixture seeded a populated managed predecessor receipt and a prepared plan using the published manifests and installed module hashes.

The offline ARM64 fixture exercised the published 1.1.1-1 → 1.1.2-1 upgrade and 1.1.2-1 reinstall. It interrupted receipt retirement, changed the retained archive on retry, interrupted immediately after real dpkg unpack, ran direct dpkg configuration, retried APT, and interrupted successor activation before final acknowledgement. The package witness checked startup and automatic restoration before each observed dpkg unpack/configure. A changed archive, early acceptance, and early operator handback were refused. Retrying after successful native configuration and provider acceptance converged without repeating the completed handoff. A separate QEMU guest persisted the package hold through a kernel reboot and direct configuration retry.

Additional interruption and refusal tests covered a conflicting retirement, an unowned station, interruption during quiescence, and interruption after APT succeeded but before provider acceptance. Conflicting or unowned input left the transmitting fixture and both takeover records untouched. Once quiescence began, an ordinary ready request could not open handback. A retry used the successful archive witness without another unpack. Changes to an installed package file or the completed runtime receipt blocked handback until the verified state was restored.

A control run showed that APT configured a separately unpacked package during a provider-only reinstall. The coordinator now checks dpkg for unrelated pending work before quiescence and again in the APT archive hook. Both refusals passed with a real unpacked fixture package. The linked scheduling test exercised a positive transmission request against both values of the temporary RP1 route gate. With the persistent takeover record present, both preparation and transmit admission were inhibited. Removing the record restored ordinary preparation behavior.

Reproduction uses the [native fixture](apt-phase-1-fixture/provider_handoff.py) with the paired WsprryPi and RP1-GPIO-CLK-DKMS feature trees mounted read-only as `/src` and `/provider`. Start from the earlier Trixie provider lifecycle fixture image, with the chosen predecessor installed by dpkg and the verified 1.1.2 archive at `/fixture/released.deb`. Mount the released candidate and predecessor installation-manifest directories as `/input` and `/previous`, and a clean authoritative Git checkout at tag v1.1.2 as `/release`. With networking disabled, run `git config --global --add safe.directory /release` then `python3 -B /src/docs/development/apt-phase-1-fixture/provider_handoff.py`. The expected final line begins with `VERIFIED`. The fixture uses the actual APT, dpkg, package preflights, DKMS, application coordinator, and provider lifecycle logic. Station process and service observations, the target kernel identity, runtime bundle, and device-facing runtime responses are test bindings. The QEMU package is synthetic. No Pi service, GPIO, or RF operation was exercised.

## Interrupted takeover and reboot

Before the fix, the feature base and released RC both issued an automatic `route-ensure` on reboot with completed old-route history and on dpkg retry from neutral with saved settings. The test covered GPIO4 and GPIO20. Both paths had transmission disabled even as the old route became active.

The revised worker exposes two root-only entry points for the future package coordinator. Call `runtime_reconcile.py takeover-begin` before provider replacement. It verifies the installed executable and startup helper support the hold, durably records maintenance, requests an idle restart if transmitting, removes the active route through the provider and verifies neutrality. A refusal or interruption retains the hold. Call `takeover-ready` only after package and provider maintenance succeeds. It verifies neutral readback before opening operator selection. Both calls share the reconciliation lock with the confirmed route-switch worker. A completed receipt makes subsequent takeover calls idempotent. The startup and installation paths cannot infer a selection from saved settings or old checkpoints during the hold.

| Test boundary | Result in Trixie arm64 QEMU |
| --- | --- |
| Interruption after provider release, before the begin call returns | Retried begin with the on-disk hold. Both old routes stayed inactive. |
| Kernel reboot during maintenance (GPIO4) and while awaiting selection (GPIO20) | The guest boot ID changed. Startup requested idle. The maintenance case issued no provider call. The selection case brought the provider back to neutral without selecting the old route. |
| Real dpkg half-configured state followed by `dpkg --configure -a` | Both saved routes stayed inactive through install restoration and repeated ready calls. The synthetic package reached installed state. |
| Stale binding and refused operator request | Handback stayed pending. Neither request activated a route. |
| Explicit selection of the same route and of a different route | The switch worker verified the selected route and idle readback. Interruption before committing the handback retained the hold. Explicit retry completed it. A later begin left the chosen route in place without requesting another selection. |

The guest exercised the edited application worker, durable files, two kernel boots, and real dpkg. Provider, application-state observation, startup-unit verification, and service control were test bindings. The switch entered through the worker invoked by a confirmed operator action. The companion C++ route service and runtime wiring passed focused tests, and the production route-service and scheduling objects compiled. Live systemd restarts, physical RP1 release and readback, and predecessor-to-candidate station enrollment remain unqualified. The separate native fixture exercised external APT with released provider packages. The coordinator must put the takeover-aware executable and worker in control before allowing provider package effects. A released RC alone cannot enforce the hold. Station data stays in place.

To reproduce from the feature checkout on an ARM64 Docker engine:

```sh
fixture=docs/development/apt-phase-1-fixture
docker build --platform linux/arm64 -t wspr-phase1-reboot:local - < "$fixture/reboot.Dockerfile"
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges -v "$PWD:/src:ro" wspr-phase1-reboot:local bash "/src/$fixture/run-reboot-probe.sh"
```

The final assertion requires `TAKEOVER_VERIFIED` and two boot records. The unmodified RC supplies the historical failure baseline.

## Inputs and evidence limits

- WsprryPi feature source `217ab9322ffa9c0dee00eeba9eae284296ca02fe`; release v4.0.0-rc.2.1 at `c3c574639e5e419c0fbbe82074eeac2e113cba0a`. The fixture placed the verified public `wsprrypi-aarch64-trixie` executable, SHA-256 `599851291ef24fa94b30fe6484a69c7229a8259e3cd53118afcd0888b22535c2`, at the legacy path. Its bytes and file metadata were observed. No Pi application or systemd service was started. The application packages, grant, recovery input, and observed station state were synthetic.
- Released provider v1.1.2 at `cc53e2024ccf186ff158b296817f6dad7f30bf76`. Actual `rp1-gpclk-dkms_1.1.2-1_all.deb` SHA-256 `30fd5b49902bbf7aff522d21794776dfd7fa54f4fb2f6f94f3a80ccd766f1da6` matched the published SHA256SUMS. The fixture installed that package unchanged, including its generated maintainer scripts. Its test successor 1.1.3-1 contains marker scripts, not successor driver code. The local provider checkout was inspected read-only at `9b2f92b4`; the cited guard and lifecycle implementation were checked against the [preserved source](https://github.com/WsprryPi/RP1-GPCLK-DKMS/tree/cc53e2024ccf186ff158b296817f6dad7f30bf76).
- Debian 13 arm64, APT 3.0.3, dpkg 1.22.22, DKMS 3.2.2-1~deb13u1, sudo 1.9.16p2-3+deb13u5. Stock Trixie satisfies the unchanged predecessor bounds. Its real postinst built and installed both modules in the disposable filesystem for 6.18.50+rpt-rpi-2712 and 6.18.50+rpt-rpi-v8. No module loading, device access, live kernel change, or RF occurred. Bookworm provider qualification belongs to Phase 2.

## Transaction findings

The proposed enrollment installs a root-owned guard and its APT configuration before making the repository selectable. Unrelated archives pass without station authorization. The fixture uses APT's Pre-Install-Pkgs archive stream to inspect package identity and SHA-256, re-read installed versions, and compare observations against a simulated grant. Enabling the feed last makes enrollment recoverable before the source exists. An installed hook with its helper missing failed closed. Replacing or deleting the APT configuration as administrator is outside this ordinary-APT proof. The general enrollment section records the subsequent implementation and retry evidence.

| Isolated case | Real client and observed ordered effects after permission |
| --- | --- |
| First migration, installed provider satisfies dependency | `sudo apt install wsprrypi` → guard → first application preinst, unpack, configure. Final application 2, provider 1.1.2-1. |
| First migration, both packages selected | Same command with higher fixture dependency floor → guard → released provider prerm, including passive preflight and native DKMS removal → provider successor preinst and unpack → first application preinst and unpack → both configured. |
| Application only | `sudo apt upgrade` → guard → application 1 outgoing prerm → application 2 preinst, unpack, configure. Provider remained 1.1.2-1. |
| Provider only, script-managed application | `sudo apt upgrade` → guard → released provider prerm → successor preinst, unpack, configure. dpkg still had no application package; legacy executable retained. |
| Combined package upgrade | `sudo apt upgrade` → guard → released provider prerm → provider preinst → outgoing application prerm → application preinst → both configured. Final versions 1.1.3-1 and 2. |
| Lost inhibition after authorization | A second test hook changed the observed inhibition from held to lost after the first hook returned success, before dpkg. Application 2 still installed. This is a controlled scheduling counterexample to one-time validation; no physical inhibitor was exercised. |

Each of the six runs included an unrelated package operation without a grant and eleven failed transactions: missing helper, busy and unavailable maintenance, changed identity, ambiguous ownership, changed receipt, lost inhibition, incorrect archive digest, missing grant, interruption after permission but before dpkg, and stale authorization on retry. All 66 failures returned APT status 100 with matching before/after snapshots of fixture recovery input, legacy and packaged application paths, provider dpkg metadata, installed modules, and package versions. Checks included file type/mode, UID, GID, and hash. A renewed fixture grant allowed the expected transition. The trace uses dpkg debug level 2 to observe actual outgoing script invocation without modifying the release. Successful final versions rule out a resolver no-op. Uncompressed local Packages indexes produced warnings for absent compressed variants, and header-only guests produced depmod warnings for absent modules.order and builtin lists. Neither warning prevented the measured transactions.

**Released predecessor limitation.** The released guard explicitly returned `status=refused` for native remove with the provider-owned receipt pathname present; the probe used an artificial sentinel and preserved it. The released provider's `prepare-runtime-update` validates an opaque plan and prepares runtime state, but retains predecessor ownership. Its `apply` owns native removal/install and can itself invoke APT. Calling it inside an outer APT transaction is not a handoff. The released preflight also refuses loaded modules, endpoints, runtime state, and inhibitor files. The Pi installer checks the active maintenance worker with `--maintenance jobs` and stops affected services; the installer lock alone cannot exclude changes throughout multiple external dpkg invocations. [Released facade](https://github.com/WsprryPi/RP1-GPCLK-DKMS/blob/cc53e2024ccf186ff158b296817f6dad7f30bf76/scripts/provider_lifecycle.py) · [Released guard](https://github.com/WsprryPi/RP1-GPCLK-DKMS/blob/cc53e2024ccf186ff158b296817f6dad7f30bf76/scripts/package_preflight.py) · [Pi installer](../../scripts/install.sh)


## Ownership and lifecycle dispositions

These are proposed packaging dispositions for the Phase 1 inventory. Migration and repeated attempts require the same identity and ownership evidence. Where evidence is insufficient, preserve the object and report the conflict. Remove retires attributable package payload. Purge additionally retires explicitly approved, attributable configuration. Operator data deletion remains a maintainer decision; preserve it pending that decision.

| Paths and owning evidence | Migration and retry | Remove and purge |
| --- | --- | --- |
| /usr/local/bin/wsprrypi or wsprrypi_debug, companion code under /usr/local/lib/wsprrypi, and /var/lib/wsprrypi/application-files.json. The receipt covers its listed members only. [File inventory](../../scripts/install_ownership.py) · [Binary installer](../../scripts/copy_exe.py) | Verify attributable legacy release, owner, regular file, digest, effective command, and destination package manifest. Package under /usr/bin and a package-private library directory. Retain compatible previous executable until recovery finishes. | Retire exact owned payload; retain modified, foreign, or unproven files and outstanding recovery backup. |
| /etc/systemd/system/wsprrypi*.service, drop-ins and masks, target enablement links, and /usr/local/etc/wsprrypi-listeners.json. [Units](../../systemd) · [Installer](../../scripts/install.sh) | Put vendor units in /usr/lib/systemd/system. Compare effective FragmentPath, DropInPaths, ExecStart, enablement, mask and active state. Preserve admin overrides; regenerate only attributable listener/runtime controls. | Retire owned units/drop-ins only. Preserve administrator masks, overrides and unrelated links across remove/purge. |
| /var/lib/wsprrypi/application-state, authority.json, admitted generation's state.sqlite3, WAL/SHM, identity, pairings, credentials, /usr/local/etc/wsprrypi.ini and its .sqlite-migrated backup. [State helper](../../scripts/application_state_install.py) · [Storage contract](sqlite-storage-contract.md) | Preserve root, modes, identity and admission journal; use coherent native capture for committed WAL and companions. One-time INI import resumes from the admitted generation. No default reset or older writer after admission. | Preserve on removal. Hold destructive purge and credential disposal for explicit disposition. |
| /var/lib/wsprrypi-history including incarnation and history-receipts.sqlite3 with sidecars, /etc/wsprry-history, /opt/wsprry-history, and 60-history-observation.conf. [History owner](../../src/history_udp/server.cpp) · [Station provisioning](../../scripts/history_install.py) | Preserve history rows, incarnation, queues, existing forwarding policy, and separately installed station ownership. Use the admitted store owner and installer receipts. | Retain populated data and separately owned station. Retire only attributable app integration. |
| /var/lib/wsprrypi-maintenance, recovery jobs and archives, /run/wsprrypi*, maintenance helper/modules under /usr/local/lib/wsprrypi, web worker state. [Recovery installation](../../scripts/recovery_runtime_install.py) · [Recovery contracts](../../src/application_recovery/README.md) | Keep private permissions and independent maintenance availability including no-web. Verify idle when applicable and preserve unfinished jobs. Ship immutable helpers privately. | Remove packaged helpers. Retain archives and private state; unresolved jobs block teardown. |
| Provider dpkg files, /usr/src/rp1-gpclk-dkms-*, /var/lib/dkms, eligible kernel modules, /var/lib/rp1-gpclk-dkms/provider-installation.json, retained facade, plans, journals, overlays and shared group. Pi startup receipt /var/lib/wsprrypi/rp1-startup-files.json. [Provider lifecycle](../rp1-gpclk-dkms-installation.md) · [Startup owner](../../scripts/install_runtime_reconcile.py) | Provider validates source and native artifacts, actual identity, and opaque digests. Pi owns only its startup inventory. Preserve saved route and opt-out, use owner APIs on retry. | App removal grants no authority to remove independently owned driver or shared group. Provider owns terminal retirement and cleanup. |
| Web assets, /etc/apache2/sites-available and sites-enabled, managed proxy blocks, custom webroots, www-data and systemd-journal membership. [Installer](../../scripts/install.sh) · [Web unit](../../systemd/browser.service) | Ship static assets under package-owned share paths. Preserve existing site and unrelated contents. Correlate active configuration and original managed block/backup before editing. | Retire only attributable integration/assets. Preserve custom sites, memberships, shared packages, and modified copies. |
| /usr/local/lib/picotool, USB helper tree, /etc/udev/rules.d/70-wsprrypico-usb.rules, /usr/lib/tmpfiles.d/wsprrypico-usb.conf, private USB cache/state, dialout membership. [USB deployment](../../scripts/pico_usb_deploy.py) · [Shared tool validation](../../scripts/picotool_install.py) | Validate capability and payload records; reuse shared picotool and preserve private state. Exact package rules may move to vendor-owned locations after conflict checks. | Remove only attributable integration; preserve shared tool, user/group memberships, and foreign rules. |
| /var/lib/wsprrypi/support-bundles, installer log under invoking user's home or custom path, journal, /var/lib/wsprrypi-logging/policy.json and wsprrypi-log executable/service. [Collector](../../scripts/collect-support-bundle.sh) · [Logging owner](../../scripts/udp_log_control.py) | Preserve bundles, logs, queue and policy; install helpers privately. No credential or archive content in diagnostics. | Remove helper payload. Retain operator output, custom logs, and shared system journal. |
| /boot/firmware/config.txt or selected boot config, /etc/modprobe.d/alsa-blacklist.conf, I²C and sound settings; provider route configuration is separate. [Installer](../../scripts/install.sh) | Preserve unrelated directives; attribute managed lines and retain existing reboot notice. No inferred permission to reboot or activate a route. | Shared boot/host configuration survives. Remove only proven owned changes if the disposition expressly allows it. |

**Executable path contract.** Provider v1.1.2 calls the trusted application companion at /usr/local/lib/wsprrypi/route_application.py. The Pi-owned companion verifies the trusted executable, effective systemd path and argv, state root, and idle/maintenance capabilities. Its current checks name /usr/local/bin/wsprrypi literally. History integration and recovery also contain absolute executable checks. For the proposed packaged layout, bind each allowed absolute path and companion to its actual owner and verified release, keep strict argv checks, and compare shell resolution and effective unit command. If both paths exist, retire only an attributable predecessor after the guard has custody. A shadowing or modified binary, foreign unit or ambiguous service command requires preservation and refusal. The provider and application owners must agree the companion path or transition contract before changing it. [Provider caller](https://github.com/WsprryPi/RP1-GPCLK-DKMS/blob/cc53e2024ccf186ff158b296817f6dad7f30bf76/scripts/runtime_application.py) · [Pi companion](../../scripts/route_application.py) · [Recovery executable selection](../../src/application_recovery/paths.cpp)

**Maintenance and non-Pi boundary.** The inspected Maintenance UI action opens the release URL; it does not transact with dpkg. The installed recovery worker owns maintenance jobs. The separate checkout helper scripts/update_local.sh runs make install and copies UI assets, so that path and script install/uninstall must recognize package ownership before Phase 4 migration. Historical copies need independent treatment. The controller-only installer dispatch and /var/lib/wsprrypi-controller-install check precede Pi provisioning. Keep all non-Pi setup, update, and recovery scripts. [UI action](../../WsprryPi-UI/data/site.js) · [Checkout updater](../../scripts/update_local.sh) · [Installer](../../scripts/install.sh)

## Unattended station choices

The enrollment helper records the web and provider choices in root-owned persistent configuration before exposing the feed. The following table describes provisioning obligations for the eventual package. Subsequent operations reread that configuration with confinement and integrity checks; package reinstalls do not overwrite it. Preserve existing effective choices unless explicitly changed. Missing evidence on an established station requires a specific resolution. Phase 1 has not introduced a live configuration key or changed a default.

| Starting state | Decision and evidence |
| --- | --- |
| Fresh supported Pi | Web enabled by current default. Provider auto selection requires the actual device-tree Pi 5/CM5 compatible identity and bcm2712; older recognized Pi installs the dependency passively. Accept explicit no-web or provider opt-out before first package action. |
| Existing web-disabled or customized | Read effective service argv, --no-web, enablement, masks, and Apache configuration. Retain disabled web, independent maintenance service, and custom sites. A mask or absent Apache alone does not establish original no-web intent. |
| Existing RP1 or older Pi | Preserve saved backend/route and independently verify managed provider receipt, plans, and board. Existing INSTALL_RP1_GPCLK_DKMS=false skips planning; absence of a receipt cannot reconstruct historical opt-out. Ask for an explicit persisted choice if history is ambiguous. Never use rpi-v8 or userspace architecture as board identity. |
| Offline, unknown, controller | Defer board effects for an identified offline image and revalidate on target. Refuse conflicting live evidence. A controller role or controller installation marker preserves the controller path. Active, disabled, enabled, and masked service policies each remain distinct. |

## APT dependencies when executables are packaged

Use the final package payload and its consumers to derive dependencies. Copying the installer's RUNTIME_APT_PACKAGES and build lists into Depends would overinstall and still miss suite-specific library requirements. [Current dependency selection](../../scripts/install.sh) · [Precompiled behavior](../precompiled-installation.md)

| Consumer | Phase 1 disposition for native packaging |
| --- | --- |
| Application compilation | Keep build-essential, libgpiod-dev, libsystemd-dev, libssl-dev, libsqlite3-dev, and libavahi-client-dev in the build environment. Station installation of a prebuilt executable creates no application compiler, header, or swap requirement. |
| Source checkout and binary inspection | Git used to fetch installer/support files and binutils used for readelf are candidates to omit from application runtime dependencies. Preserve optional diagnostics when present. Audit any independently retained provider or updater use. |
| Shipped ELF executables and helpers | Derive per-suite dependencies from each artifact with Debian shlibs/symbols tooling and verify in a clean image. Actual released arm64 Trixie main ELF directly needs SQLite, libgpiodcxx, OpenSSL/libcrypto, Avahi common/client, systemd, libstdc++, libgcc, libc/libm and the loader. libatomic and libusb require checking other architectures and helpers; absence from this single executable is insufficient to remove them. |
| Provisioning and features | Python 3 has actual installed helper consumers. Apache/PHP belong to web operation. Audit chrony against the station time-service policy and age/age-keygen against diagnostic bundle encryption; the embedded recovery age helper has its own purpose. Preserve supported capabilities and avoid installing development Go or an application toolchain. |
| Independent provider | Released hard dependency closure includes DKMS, Python, adduser, device-tree-compiler, OpenSSL and zstd. Matching kernel headers, kmod and a compiler serve eligible driver builds. The application's prebuilt executable cannot eliminate provider requirements. Resolve and test provider minima in Phase 2 and application minima on minimal four-cell images in Phase 3, including recommendations disabled. |

## Reproduce the hardware-free transactions

Use an ARM64 Docker engine. The existing provider lifecycle base image ID was `sha256:533758c21afa2bb719702416d6d7ad601cde3a2a17e7e460dcdf482b87598ab3`; its recipe is tools/package-lifecycle.Containerfile in the provider checkout at 9b2f92b4. Verify architecture, DKMS, and both header flavors when rebuilding it. The fixture Dockerfile adds sudo and copies the verified predecessor. Only image preparation uses network. The flat trusted local source inside each network-disabled throwaway guest tests transaction ordering only. Never use its keys, settings, or packages for station enrollment.

From the feature checkout, with that base tagged rp1-package-lifecycle:current:

```sh
inputs=$(mktemp -d)
cp docs/development/apt-phase-1-fixture/{Dockerfile,phase1.py,guard.py} "$inputs/"
# Set RP1_ARCHIVE to the checksummed recovery copy of the historical provider.
archive="${RP1_ARCHIVE:?Specify the historical provider archive}/assets/v1.1.2"
(cd "$archive" && shasum -a 256 -c SHA256SUMS) || exit 1
cp "$archive"/{rp1-gpclk-dkms_1.1.2-1_all.deb,SHA256SUMS} "$inputs/" || exit 1
(cd "$inputs" && echo '30fd5b49902bbf7aff522d21794776dfd7fa54f4fb2f6f94f3a80ccd766f1da6  rp1-gpclk-dkms_1.1.2-1_all.deb' | shasum -a 256 -c -) || exit 1
gh release download v4.0.0-rc.2.1 -R WsprryPi/WsprryPi -p wsprrypi-aarch64-trixie -D "$inputs"
docker build -t wspr-apt-phase1:0cysno "$inputs"
for scenario in first first-keep application provider combined race; do
    docker run --rm --network none --cap-drop ALL --cap-add CHOWN --cap-add FOWNER --cap-add SETUID --cap-add SETGID --cap-add DAC_OVERRIDE --security-opt no-new-privileges -v "$inputs:/input:ro" wspr-apt-phase1:0cysno python3 /input/phase1.py "$scenario" > "$inputs/$scenario.log" 2>&1 || exit 1
done
```

Each scenario emits the hook decision and actual archive hashes, dpkg script trace, refusal count, and final installed versions. The race case must also emit COUNTEREXAMPLE. Transient archive hashes vary with synthetic package build times. Tested full logs were retained outside Git in /private/tmp/wspr-phase1.0CysNo. The first harness attempt without guest DAC_OVERRIDE could not rename APT's _apt-owned list files. An initial first-install test selected only the application because the installed provider satisfied its floor; the final first-keep and first cases exercise both solver outcomes independently. The guest capability permits ordinary package filesystem access and grants no module loading.
