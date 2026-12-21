# Phase 1 — APT transaction order and station ownership

## Packaging acceptance tracker

The [14 approved decisions](raspberry-pi-os-apt-plan.md#approved-packaging-decisions) settle policy. Each row tracks outstanding evidence. Phase 3 is complete. [Phase 4](#phase-4-local-lifecycle-qualification) is complete. [Phase 5](#phase-5-isolated-signed-repository) is in progress. See [local qualification](#phase-3-local-package-qualification). The [phase status](raspberry-pi-os-apt-plan.md#phase-status) tracks execution separately. Append results here with exact inputs, commands, outcomes, limitations, and evidence links. Preserve earlier results for their original inputs.

| Decision | First qualification | Required follow-through |
| --- | --- | --- |
| ⏳ 1 C | 3 · Fresh full and core-only installs passed in four cells | 4 · Fixture takeover and web removal passed in all four cells. The public installer passed on Trixie arm64 for both profiles. 5–6 · Verify signed and public selections. |
| ✅ 2 A | 3 · Core-only maintenance, recovery preview, and diagnostics passed | 4 · Web removal and interruption recovery passed. |
| ⏳ 3 A | 3 · Fresh installs passed with recommendations disabled, including shared tools | 5 · Verify closure against served bytes. |
| ✅ 4 D | 3 · Live configuration and deferred boot with retry passed in four guests | 4 · Interruption recovery and activation guards passed. |
| ✅ 5 D | 3 · Private state, stale preferences, and conflict refusals passed in four guests | 4 · Newer intent and purge boundaries passed. |
| ⏳ 6 D | 3 · Unprivileged clean and edited release and debug builds passed in four cells | 6 · Verify compatible installer dispatch. |
| ⏳ 7 D | 3 · Local ordering, concurrent allocation, and selective holds passed in four cells | 4 · Local return and refusal checks passed. 5–6 · Verify official channel transitions. |
| ⏳ 8 D | 4 · Legacy install, uninstall, and checkout update refused on all four package platforms | 5 · Test enrollment alone. 6 · Verify thin installer and script-independent maintenance. |
| ✅ 9 D | 3 · Masks, startup policy, and disabled-but-running upgrade passed in four guests | 4 · Service policy, foreign overrides, and unrelated failure checks passed. |
| ⏳ 10 D amended | 4 · Four-platform removal, purge, reinstall, and separate reset passed with bundle exceptions | 5 · Repeat lifecycle on signed source. 6 · Verify published instructions. |
| ⏳ 11 D | 5 · Verify channel isolation, version order, and exact installs | 6 · Repeat against public repository. |
| ⏳ 12A D | 5 · Test [GitHub path mappings](raspberry-pi-os-apt-plan.md#hosting-and-support-boundaries), HTTPS redirects, integrity failures, cache consistency, and snapshot recovery on isolated APT clients. | 6 · Verify live mappings, quotas, $0 incremental cost, and prior and current downloads on every supported suite, architecture, and channel before public enrollment. |
| ⏳ 12B C + D | 5 · Rehearse signing, custody, and emergency procedure with test material | 6 · Verify authorized production custody and signing evidence. |
| ⏳ 12C D | 5 · Bootstrap, rotate, revoke, and repair isolated clients | 6 · Verify independent trust sources, public keyring, and expiry monitoring. |

Cross-cutting gates include the existing Insights coexistence matrix in Phases 3–4, supported Phase 2 recovery cases in Phases 4–5, and non-Pi script continuity through Phase 6. A test fixture cannot qualify production custody, a public feed, or physical hardware.

## Phase 5 isolated signed repository

⏳ 2026-12-21 · In progress on `codex/apt-packaging` at `a024fcddde3d198df331a6304ffc075982fae213` plus the working-tree enrollment and [qualification harness](../../scripts/apt/README.md). The maintainer deferred physical checks. No promotion, production keys, DNS changes, live Pi operations, issue update, or Phase 6 work.

### Input and evidence boundary

- The private test pool used retained Phase 4 artifacts based on `cf098802d4c8a6e01ae0e32515d451bbb0d782ac` plus the documented edits and clean CI artifacts from `6973f92dc1fef9c838cc29218e97488a7312aaba` (run 50113714341). Manifest and file digests were compared before signing. The three station packages use `4.0.0~rc.2.2-1+{bookworm,trixie}.local` with lower revision `1797519900000000001` and successor `1797528390145687994`. These are private rehearsal bytes only. No relabeling, rebuilding of the application, or public distribution. Obtain approved release inputs and repeat affected qualification before handoff.
- RP1 used published `2.0.2-1` → `2.0.3-1` with unchanged project picotool `2.3.1-1+wsprrypi12u1` or `2.3.1-1+wsprrypi13u1`. The synthetic Pi 4 opted out of RP1. Inert station and Insights fixtures exercise version selection without shipping Insights. Stable excluded the RC. Both signed suites used real APT through guest-only HTTPS `candidate.invalid` → `objects.invalid` redirects. No public CDN or storage behavior was qualified.
- Evidence root `E=~/Release-Evidence/WsprryPi/phase5`. See `prepare.py`, `final/reviewed.sha256`, `vm/input/{old,provider,new,emergency,overlap,switch,retired,rescue}`, and `vm/input/feed/snapshots/<id>/inventory.json` for stage IDs, SHA-256 of signed metadata, plain and compressed indexes, package identities, and pool hashes. Guest snapshot `a570acdf7dbe6f836700bbb5768d981872d8288f9b5f25ae42226b2ed26b0374`, inventory SHA-256 `17c4261d77fb146ba748b1d2bc05f8684f9395c8e1e5d4cf660c78724b7103bf`. Bookworm InRelease SHA-256 `1a197c45b105aa2de8c732e6a2b654d55390afb24c0bea8bf565f3ee3506bf9e`, Trixie `2334bac7e9d47f307eb9cf983c74b5afe5173fc1062a3db4e1adf68dcc94b06c`.
- Disposable primary `0D8A6199FAE6AA00EE856F41BDFC40AA4D885FF5`, routine `4AEFC0DB6B637E706207615A041C88682213F190`, emergency `8181327A9ACE67F331F4771883BEFE62BA4587FF`, successor `BBE7865B7FD205A7FAC3050A759E311D5EEA408F`. A separate clean, network-disabled rebuild with fresh test keys exercised the generation procedure in `check.log`. Offline custody, loss, compromise, and passage of time were simulated. No private keys are required for the guest runs.

### Isolated observations

Each case boots a separate disposable systemd filesystem. Logs are under `vm/`. The [procedure](../../scripts/apt/README.md) and guest scripts give the exact commands. ARM64 uses HVF and armhf uses an emulated Cortex-A72 with the `6.12.122+deb13-arm64` guest kernel. Unrelated emulated zram failures and Apache hostname warnings do not provide board or kernel qualification.

| Case | Evidence and outcome |
| --- | --- |
| Signed enrollment, channels, separate upgrades | ✅ Bookworm and Trixie × arm64 and armhf, full and headless (`d-*-full`, `f-*-core`). Controller refusal, fingerprint and bootstrap digest rejection, stable default, independent channel choices, repeated enrollment, stale client download, `sudo apt install -y wsprrypi` or `wsprrypi-core`, exact predecessor reinstall, provider-only upgrade with fixed application digest, application upgrade, service and package audit, and rollback without forced downgrade. Headless installs explicitly selected disabled web policy after a conflicting fixture was refused. |
| Current snapshot fresh installation | ✅ All four cells, both profiles (`t-*`). `sudo apt install -y wsprrypi` or `sudo apt install -y wsprrypi-core` selected the intended station, provider, and picotool. `bash "$E/audit" arm64 armhf` ran `audit_guest.py` against the pinned inventory and all eight serial logs. `audit.log` confirms both metadata and package hops, object-host by-hash index requests, and actual downloaded digests. |
| Joint ordinary upgrade | ✅ All four cells, both profiles. Project-only `apt-get upgrade` after stock dependency resolution. Compared actual pre-install archive SHA-256 values with the final inventory (`n-*`). |
| Trust | ✅ All four cells. Clean list directories and actual APT clients (`q-*`). Unscoped key, expired and unsigned Release, missing successor, HTTP downgrade, changed index and payload, and retired signer refused. A pre-revocation signature was still accepted by one client with revocation alone. Removing the revoked subkey from distributed trust corrected this. Overlap, successor, emergency signer, retained hold, removal of one fixture consumer, and rotated reenrollment exercised. |
| Independent repair | ✅ Both ARM64 core guests (`r-*-lite64-core`) rejected a missed successor, installed independently pinned test4 via read-only media, refreshed with successor and emergency, and compared station records, binary, source, and enrollment. |
| Policy and service state | ✅ Both ARM64 suites and both profiles (`s-*`). Interrupted source replacement recovered, channel narrowing retained installed versions, held core blocked the proposed upgrade, missing matching web version stopped the full solver, and stopped daemon, running maintenance, and masked web policy were retained. |
| Migration | ✅ Trixie ARM64 full and headless (`m-*`). Direct RC.2.2 refused before enrollment. Public pinned RC.2.3 installer and signed takeover preserved records. A missing preinstalled provider worker originally prevented inactive takeover. Only the authenticated incoming helper may attest inactivity for the first joint pre-RP1 opt-out transaction. Stage dkms and picotool separately before protected unpack. |
| Interrupted upgrade | ✅ All four cells and both profiles (`l-*-lite64-*`, `r-*-lite-*`). Real unpack interruption left daemon inactive with pending state. `dpkg --configure -a` restored service and records. Removal, purge, and reinstall retained station data. |
| Inactive kernel hooks | ✅ Both ARM64 core guests (`u-*`, `v-*-core`). Replayed `/etc/kernel/postinst.d/dkms` and `/etc/kernel/header_postinst.d/dkms` with the guest ABI. No RP1 registration, installed GPCLK module, or loaded RP1 module observed. This replay does not exercise a real kernel upgrade. The final guarded full service-policy reruns also passed (`v-*-full`). |
| Local regression | ✅ `bash scripts/apt/disposable.sh` in a clean isolated container, nine checks including withheld approval, substituted bytes, partial set, immutable pool, interrupted publication and rollback, version ordering, and 180-day alert and expiry. `regress-final.log` records 10 package, 31 station lifecycle, 6 developer, and 183 adjacent Python checks plus the C++ migration validator. |

### Signed migration and recovery follow-up

Local evidence under `~/Release-Evidence/WsprryPi/phase5/` uses disposable ARM64 systemd guests, private test signatures, and local package versions. The `vm/` runs exercise the installed packages. The separate `recovery/` runs use real APT, dpkg, services, and station packages with a test hook that models active provider planning, tickets, acknowledgments, and route operations. These runs exercise coordination logic only at that boundary. The test hook is outside the distribution. The QEMU images also report unrelated loop-device setup failures at boot.

| Decisions | Result and evidence |
| --- | --- |
| D01, D04, D06 | Ordinary provider upgrade (`recovery/c-trixie`), actual unattended provider-only upgrade with application unchanged (`f-trixie` core), and joint upgrade (`g-trixie` full) passed with modeled retirement and restoration. Unattended testing restricted origin and package and disabled reboot. |
| D02, D12 | `vm/sc3-*` passed on Bookworm and Trixie, full and core. Simulated enabled and suspended schedules survived identical reinstall and joint upgrade with inactive RP1 2.0.2 → 2.0.3. Both boot preferences were covered across the four runs. Reinstall retained the running disabled daemon PID. Compared saved record contents excluding generated revision and configuration generation counters. |
| D03, D10 | `recovery/c-bookworm` rejected a substituted witness before unpack. Both `f-bookworm` runs refused route changes while held. Unadmitted clear and Si5351 states failed closed in both `e-*-full` runs. Recovery after neutral verification repeated the check and withheld stale GPIO4 restoration on changed GPIO20 intent (`f-trixie` full). |
| D03, D05, D13 | All four `recovery/i-*` guests passed. After interruption inside the modeled write, recovery honored the recorded attempt, withheld replay, required route review, and allowed another signed install. After interruption following selection completion, recovery verified the result without a second restoration. Each interruption ran once per distribution, alternating core and full. |
| D05, D13 | `recovery/e-bookworm` core injected a definitive restoration failure. RP1 remained configured, the station reported route review, and a separate signed install succeeded. Both `vm/fault2-*` guests propagated real unpack and configure errors and recovered after removing the injected filesystem conflicts. |
| D07 | Both Trixie profiles in `vm/mig1-*` refused direct RC.2.2 takeover, used the published RC.2.3 bridge, rejected a modified executable, and retained custody and populated state after interruption following admission. Retry completed the signed joint migration with the provider opted out. |
| D08, D09 | `recovery/d-{1,2,3}-*` used one persistent disk and three boots. A simulated reboot requirement persisted across same-boot retry and another blocked boot, preserved an unrelated marker, then completed once after modeled readiness. Separate browser regressions exercised warning and reconnect behavior. |
| D09, D11, D12 | Both `vm/work2-*` runs passed 22 retry and reboot tests each against the installed reconciliation worker and byte-matched enrollment source. Injected transient, timeout, and immediate failures exercised policy. The reinstall test now explicitly selects both inactive-provider answers instead of consulting the guest through a dpkg-only stub. These are controlled worker tests. |
| D10, D12 | `recovery/g-trixie` full and `g2.browser` exercised two Chrome sessions during signed joint upgrade and recovery. A disconnected draft survived. Accepted grid changes EM18II and then EM18IJ persisted in order through final readback. A refused write is not evidence of an accepted edit. |

### RC.2.7 private guest qualification · 2026-12-21

Evidence under `~/Release-Evidence/WsprryPi/phase5/` preserves the original `rc27-a024fcdd` freeze separately from `item2/frozen`, `item2/logs`, and the working-tree enrollment and guest scripts. The original snapshot `d344b31428933e2dcdc02d4452b438b687fdcfb5e7b05baf0e919f74769b1a7e` had a valid signature but only one signing subkey. Enrollment refused it. Candidate assembly now checks the packaged keyring itself. The original failed that check and the new disposable keyring `1~test28` passed. Do not promote the original bootstrap.

The replacement test authority `64E3D0647785FB1C37CBEA57FA566854DC16FF3F` signed through its routine subkey with a separate reserve. Snapshot `3054d6f4dc339153fae00481dd09e40bce6d1c79d825bd26c059de0d412bf15c` passed independent signature, index, by-hash, compressed index, and pool verification. All 13 application, provider, and picotool package digests match the original approval. Only the bootstrap and repository metadata changed. The target is `4.0.0~rc.2.7-1+<suite>.1` in testing with RP1 `2.0.3-1` and project picotool 2.3.1. Lower local fixture `4.0.0~rc.2.4-1+<suite>.local1797808032588566840` starts with RP1 `2.0.2-1` in `4493fa43f99ad913c7e214ec25548a19eddcd00ff21cf192bf7b5e39c7d9085a`. Snapshot `de6d2f399161adf591f2dd3f4c29ad8bcce8c3f0bc4efc5c5f83fc2e44a2e4cc` changes only the provider.

The systemd guests use Raspberry Pi OS Bookworm and Trixie with arm64 and armhf userspace, a virtual ARM64 kernel, a synthetic Pi 4 identity, and disabled RP1. Developer return now accepts a positive suite revision while retaining downgrade, suite, and hold checks. Bookworm migration accepts the merged-/usr logging fragment only when it resolves to the verified vendor unit. An interrupted full unpack can leave the metapackage current with broken dependencies. The recovery fixture repairs that state using `apt-get --fix-broken --no-remove install` without reselecting the metapackage.

**Item 2 · 40/40 isolated systemd cases passed.** Each row below passed on all four platforms. The final log manifest `item2/cases.sha256` verified 40 distinct logs with case-specific markers and guest completion. Earlier failed probes remain separate. The offline signing rehearsal passed nine tests and the local regression driver passed groups of 10, 32, 6, and 183 tests.

| Cases per platform | Result and evidence |
| --- | --- |
| 2 fresh | `clean` and `cleanfull` rejected unrelated trust, unsigned metadata, corrupt indexes, a foreign signer, and corrupt payloads. Stable excluded the RC. Unversioned testing installs, identical reinstall with unchanged daemon PID, captured package hashes, and hook replay passed. |
| 2 developer | `dev2` core and `devfull` full returned from held local builds to the exact RC with holds released and station records preserved. Separate changed-dpkg-state attempts refused automatic unhold. |
| 2 populated | `populate` armhf and Bookworm arm64 full, `fix2` Bookworm arm64 core, and `seed2` Trixie arm64 passed direct RC.2.2 refusal, published RC.2.3 bridge, changed-binary rejection, interrupted custody, retry, and retained records. Armhf required staging gcc-aarch64-linux-gnu before the protected transaction. |
| 1 ordinary | `ordinary` core passed exact lower installation, separate provider upgrade with unchanged executable, project-source APT upgrade, and reinstall. |
| 1 recovery | `fix2` full passed the separate provider upgrade, unpack and configure failures, interruption after unpack, recovery, removal and return, purge and return, and reinstall. The earlier `joint` runs failed before the dependency repair correction. |
| 1 scheduling | `check3` arm64 and `sched` armhf core preserved enabled scheduling with boot policy Never through identical reinstall and simultaneous provider and application upgrade on the simulated backend. |
| 1 kernel | `kern1` arm64 and `check3` Trixie armhf used v8 packages. `native4` Bookworm armhf used v7l because v8 headers require unavailable gcc-12:arm64. Distribution image and header transactions and both DKMS hooks passed with no RP1 registration, module, or activation. No guest booted the installed Pi kernel. |

### RP1 v2.0.4 release pin

- ✅ **Working-tree pin and published assets, 2026-12-21.** The installer and CI on `codex/apt-packaging` based on `6bcc53fa` select [v2.0.4](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.4) at `9a7b24f6ca141ac64235aec26c406480995558d6`. All eight downloads matched the retained candidate. Independent release reconstruction and the provider publication audit with WsprryPi requirements passed. Package `rp1-gpclk-dkms_2.0.4-1_all.deb` SHA-256 is `624d06f2b293741f4cb1f280fafeb689d16d7348ef2fc9e1520c49e6d0981d59`. The published first-install command matches the pinned Git source and enrollment digest `86e90246c113de244e932e7d494fe3fa320f4ae4ade0ef1af5fc0807c1f19786`.
- ✅ **Local preflight.** GPIO4 and GPIO20 match the UI and CLI drive sets of 2, 4, 8, and 12 mA. Six Python suites passed 172 tests, including rejection of the prior release commit and a substituted fixture under the new tag. The five affected guest and feed scripts passed shell syntax checks. The next guest fixture pair is 2.0.3-1 → 2.0.4-1. Earlier RC.2.7 results remain specific to their original inputs.
- **Provider hardware evidence.** The identical candidate passed first provider installation and active upgrades from 2.0.0 through 2.0.3 on disconnected wspr5 with transmission disabled. These used local release preparation before publication. The 2.0.0 run used script layout. Retain the separate WsprryPi follow-up for completed station handoff records surviving provider removal. The trials archived verified completed records between runs.
- ⏳ **Formal published consumer acceptance pending.** The maintained tool refused the uncommitted consumer checkout with `WsprryPi consumer source is dirty`. Run `scripts/maintainer/accept_rp1_release.py --verify-publication --release-tag v2.0.4` with the clean committed consumer, matching provider source, downloaded assets, and a new evidence directory before claiming acceptance. No new guest or hardware run is claimed here.

### Open acceptance

Keep Phase 5 open. Preserve the replacement test bootstrap boundary and verify the public bootstrap separately. Bookworm armhf v8 header installation remains unqualified. The modeled runs do not establish real active-driver handback, interrupted slot timing, every concurrent operator action, or all correction and reboot combinations on final packages. Earlier Phase 2 and Phase 4 results remain scoped to their original artifacts. Complete eligible module checks and deferred ARMv6, older-board, and Pi 5/CM5 physical coverage, including mixed architectures. Public mappings, actual operator keys, public delivery, and operator cutover remain outside this isolated run.

## Phase 4 local lifecycle qualification

✅ Closed 2026-12-17. The local candidate matrix used `cf098802d4c8a6e01ae0e32515d451bbb0d782ac` plus the Phase 4 edits. The earlier matrix started at `b01ea66a25bb64905e8d532241fb5c0dd3dc853c`. Phase 5 was on hold at Phase 4 closure. Except for public downloads in the final installer check, private disposable QEMU systemd guests use a synthetic Pi 4 identity, no network adapter, an ephemeral signed file repository, and explicit simulation. Guest results cover software behavior only. The separate wspr5a runs below cover the stated physical station cases with transmission disabled.

**Inputs and boundaries.** The lower application is the Phase 3 CI candidate below. The local package versions use `4.0.0~rc.2.2-1+<suite>.local` followed by the suffix in the table. The preliminary 1797420551000000000 builds are superseded. ARM64 used unprivileged Debian builds and armhf reused same-source build objects with refreshed version metadata and the changed runtime object rebuilt. Enrollment, legacy guards, and standalone reset are separate inputs. Record every input with the [guest procedure](station-package-build.md) on repeat runs. The table gives SHA-256 digests of the local archives in core, web, metapackage order.

| Suite | Userspace | Suffix | Core | Web | Metapackage |
| --- | --- | --- | --- | --- | --- |
| bookworm | arm64 | 1797420552000000000 | `24bf242ae4da116437a39eec27f91f6f6b8c2778f0724dd0d82310a171a0eb91` | `ea548c36a457bf1dbbdabecaa5e9f9f11c38f98082cb30af226e9caead2f0b22` | `9ede9491b00cf8b70e7f375678bd2e2afd4991eb109db1c908772704ebe83aae` |
| bookworm | armhf | 1797420553000000000 | `6d36c2c2bbea9f99166e27c62badb405c6b055ae0c48bce04f482d130cbcb932` | `164bdf4d3fa9c4889689da6b1dd803767cc8bb329ad9ce1a142061775c03ef06` | `8c684a6cf2ee07444d4e193d0e3c4d0d28ba8d1c18d2d3c6599fbaf8e68bfd42` |
| trixie | arm64 | 1797420552000000000 | `fba4dfdace15b8d5360ff5c8d079054c3e789bc25cf2efc00040936d0f6c0ef7` | `8c01fe9f0bddf6756d48f3d51bf7c697639b7a6a225d090f3a7c0431e0eb2f57` | `bd783f1d7d1a3e362683b07631e4473aea014aade79ee8ca2b614d2387ad8acf` |
| trixie | armhf | 1797420553000000000 | `b506a2d229cea15ecb28d197be825052a46646b486dffbd9e853fc6ecf3b3a21` | `c6d8d8e7798b26e7de65a6647fea0490d43f75ae3e5264356c9eb610d74dc69e` | `fb21cec839e5f657175b3511c965cc24e6e3aba38018b9701c91a808a35a5595` |

**Local evidence, December 16, 2026.** Both ARM64 suites passed the following full and headless cases unless otherwise specified. Each case uses the indicated input snapshot. Rerun affected cases on final enrollment bytes before closure.

- `two2` used the checksum-verified v4.0.0-rc.2.2 executable (tag commit `8b353dcfbac26c35373f0dee435606fbc52d2b07`) to create populated SQLite state. Direct enrollment refused the missing persistent inhibit without replacing the executable. Updating the script executable and companions first allowed takeover. Stale coordinator and changed file refusals passed. The unit fragments are constructed, stopped, and enabled. No active provider or public installer was exercised.
- `final2`, `sched1`, and `restart1` exercised APT upgrade with interruption before unpack, between core and web where present, after unpack, and on configure failure, direct dpkg repair, and identical reinstall without a PID change. Separate trials covered enabled simulated scheduling, disabled but running service policy, and reboot after unpack with startup blocked until configuration. The reboot trial used disabled scheduling.
- `return5` and `unheld2` passed held return and automatic supersession by a private higher resolver fixture. Downgrade, unavailable version, administrator hold, and incompatible application database refused. The database case compared dpkg status, hold record, and database hashes. Same-second stale APT caches required uncached selection checks. No production channel was used.
- `final2` also verified protected settings, legacy entry refusals, pending recovery and edited proxy refusals, metapackage and web removal, manual core retention and autoremove simulation, removal and purge with reinstall, then independent reset after removal or purge. Verified preview, cancellation, backup, symlink refusal, managed bundle deletion, unrelated files, exports, retained backups, enrollment, repeat reset, and fresh install with transmission off.
- `passive1` exercised unchanged dpkg status on attempted 1.1.5-1 replacement and inactive 2.0.0-1 to 2.0.1-1. `joint4` upgraded application and inactive provider together, then reinstalled provider alone and both together. The starting application fixture uses a distinct ~fixture1 version and lowered provider minimum because the real CI application already requires 2.0.1-1. Both provider packages and the destination application are unchanged.
- ARM64 mask, denied startup, retry, live, and offline provisioning cases passed. Installed Insights forwarding enabled and disabled fixtures retained their independent service choices across station removal and return. Forwarding resumed in the enabled case.
- The headless and full lifecycle cases also passed on Trixie armhf (real1) and Bookworm armhf (real2). Scheduled combined upgrades and identical provider and joint reinstalls passed on all four platforms (joint6, ARM64 repeat joint7). ARM64 provider-only upgrades (driveronly1) retained the PID and effective simulated schedule. The provider was inactive throughout. The coordinator now distinguishes inactive provider transactions from managed RP1 handback.
- Both ARM64 profiles on both suites passed interrupted startup after database admission with dpkg repair (admit1 and admit2), reboot from unpacked state (restart2), committed WAL checks on both stores (wal5 and wal6), protected backup and reset, and the migration and held return repeats (two3, return6). The WAL probe verified committed rows absent from the main files alone and compared logical snapshots before restart. Pre-hardware external coordinator SHA-256 is 3c9027cedd9e62b560fd3ec0279e5d08b7f4ddd6282c0f05e6bdb66cb63a3f08 and reset tool SHA-256 is 57c3311219b62b73a5d02d96cee41cfbc8e4f2ce36c4fecab36e1487104f2486.
- Insights owner3 passed both forwarding states on each ARM64 suite with station archive 67b96dd30350a6e4a2a6aef7faebcb7da30021919c34b94f0962cb97d7ab5428 and the separate Insights removal tool 420589c1bbb5c47a51a1da10697b5d27a6a51a6f37e9a5aab7e1877141f53494. Enabled forwarding refused removal. Disabled forwarding rejected an edited unit, then allowed preview, removal, repeat removal, and reinstall without losing credentials or queue or restarting WsprryPi. The local TLS sink confirmed forwarding after station return.
- Diagnostics passed both profiles on both ARM64 suites (diagnostics2). The first Bookworm core backup reported capture_busy. The guest retries only that explicit failed capture up to five attempts. Verified encrypted backup, download, upload, recovery preview and cancellation, and a checksum-verified support archive without configurations. No restore was applied. Trixie guest loop swap failures and Apache ServerName warnings were unrelated to the station checks.
- Local regression run local11 passed 195 Python tests and the C++ migration validator. The new joint transaction regression rejects passive handling when an installation receipt exists or policy reports an active provider. The dpkg status interruption test now covers headless and full package sets with driver first and last at unpack and configure, including lost and duplicate status events. Fault coverage includes interrupted grant delivery, changed authority, newer Stop, changed output on retry, and reboot markers. Keep these faults simulated. The older patched scheduler fixture cannot establish active driver behavior in the release binaries.
- Both armhf suites completed real3 for both profiles on the pre-hardware coordinator. The actual script installer leaves a disabled browser unit on headless stations. The revised coordinator (3872a48a2c5f93af051b8e971dcd218a39e9d6e7ee36f0b4994c3543a65a0436) recognizes --no-web, keeps that unit under manifest review, rejects conflicting enablement and overrides, and retires it without installing web. The two8 repeat passed the direct refusal and two-step migration on both ARM64 suites and profiles with the dormant unit present for headless. Another 81 provider installer and release tests passed. Both provider tag exports passed consumer identity and UAPI checks.
- **Original joint 2.0.1 check blocked before unpack.** The original wspr5 runs RP1 1.1.2-1 and was inspected only. Disposable wspr5a was a Pi 5 Rev 1.1 on Trixie arm64 kernel 6.18.65+rpt-rpi-2712 with no transmitter attached. The checkout installer with --no-web, the local release binary c227db05734ab13a878ca3e830ec9292f127d1e4a0b0d1be20d15158da975dc7, and release:v2.0.0 succeeded. Initial Setup used an isolated loopback network with Transmit false and Enable on Boot Never. Restored headless mode before APT. Confirmed exact_ready GPIO4, quiescent clock, GPIO, and DMA, and outputEnabled false. Both published deb hashes matched the recorded releases. Offline APT trusted both private signed suite indexes.
- First managed takeover requires a separate dependency transaction. APT refused the extra picotool archive before release. Installed picotool 2.3.1-1+wsprrypi13u1 separately. The retried joint core and 2.0.1-1 upgrade released the route to neutral, then the incoming provider refused update-plan. The installed 2.0.0 validator accepted the live binding. The incoming 2.0.1 validator rejected those same bytes as an unsupported predecessor runtime identity. At refusal the hold and recovery records were intact, dpkg audit was empty, 2.0.0-1 was still installed, and saved GPIO4 and Transmit false were retained. The separate provider-only qualification subsequently retired that unstarted trial and its test enrollment. No handback, positive scheduling, or RF claim. Keep this evidence separate from inactive-provider guest passes.
- **Native provider replacement on wspr5a, 2026-12-16.** The script-managed headless daemon and startup worker from the local WsprryPi Phase 4 tree at `fc350dc9` with uncommitted changes used an offline reviewed plan and real APT/dpkg against RP1 `45c1bba8d545a9596d5b72a75178cc8580b14908`. The unpublished `2.0.2-1` archive SHA-256 was `82bda74e44c332131981c3340c1113fc0bcb9eda87be6256a1859d886a7ab1b4`. The existing installer upgrade flag alone failed to distinguish an outgoing removal journal and an absent manager from an unverified route. The dedicated package startup marker keeps the intermediate daemon inhibited while the coordinator verifies neutral state. A current-boot restoration request still requires full verification.
- **Published 2.0.0-1 and 2.0.1-1 → candidate 2.0.2-1 passed independently.** GPIO4 was exact and quiescent before and after, Transmit stayed false, and all seven station records matched. Each run logged three inhibited intermediate starts and one successful final GPIO4 verification. Both DKMS kernel installations, package verification, and dpkg audit passed. All 11 pre-existing failed units were unchanged across both final upgrade windows. Nine predated this task and two arose during separate neutral predecessor setup with the previous binary. None were cleared. A temporary installer idle override for standalone 2.0.1 setup was removed before qualification. The station binary SHA-256 was `0a7dd8056e160efa153cd65db272a0c1a9d9c29f64d2ea5b73ed9be84922684a`. The ARM64 route wiring and service targets passed, including 70 worker tests, 9 provider helper tests, 4 reboot tests, and 18 retry tests. This exercise excludes signed source enrollment, joint application migration, enabled scheduling, and RF.
- **Adversarial retest, 2026-12-16.** Malformed journal values now retain idle diagnostics. A same-boot start record alone cannot clear the native package hold. The helper requires the selection phase and a matching switch request and systemd token. A stale token cannot override the intermediate startup flags. Both physical upgrades passed again with daemon SHA-256 `95fb1e00fa63ca95e4d671833b6309a295c009c8710c33073f26dcfa9ac0f5e3` and startup worker SHA-256 `155ab37da7163f7cbdac489f7c06f5373851bd6d024bc779528f19f27b005116`. Each run recorded three deferrals, one final GPIO4 verification, all seven records unchanged, transmission off, and the same 11 failed units throughout the before/after comparisons. Temporary bootstrap overrides were removed before each upgrade. The ARM64 build, route wiring, service, process, and ownership checks, 156 Python tests, and 288 offline variations derived from four station snapshots passed. The later joint migration is recorded separately below.
- ✅ **Published provider preflight, 2026-12-16.** The working tree based on `fc350dc9` selects [RP1 v2.0.2](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.2) at `45c1bba8d545a9596d5b72a75178cc8580b14908`. Production `auto` resolution and the local CI tag and ancestry checks passed. All seven downloads matched the retained wspr5a candidate. The SHA-256 of `rp1-gpclk-dkms_2.0.2-1_all.deb` was `82bda74e44c332131981c3340c1113fc0bcb9eda87be6256a1859d886a7ab1b4`. The independent release rebuild and provider publication audit with WsprryPi requirements passed. UI and CLI selections matched both GPIO routes at 2, 4, 8, and 12 mA. All 81 installer, shell, and acceptance tests passed. No installation or joint migration was performed during these checks.
- ✅ **Formal published-release consumer acceptance passed, 2026-12-16.** Clean WsprryPi commit `e2140152cdf5d0e49ecadc072d35c4106b4f64a2`, tree `768ae84d4a39ed1cb989ff7903210671caa77abe`, accepted the published RP1 v2.0.2 provider above. The Debian run of `python3 -B scripts/maintainer/accept_rp1_release.py --provider-source /provider --candidate /downloads --compare-retained /retained --verify-publication --release-tag v2.0.2 --output /checks/formal` verified the independent rebuild, all seven retained and downloaded assets, and both routes. The receipt reports `publicationVerified=true`, `productionSelectable=true`, and `installationPerformed=false`. Receipt SHA-256 `a7a76360ce78605d927ba6433bf2d36605091ac03a9bd298d9f635a13f883356`. All 81 regressions passed again from the clean clone. The later joint migration is recorded separately below.
- ✅ **Joint headless takeover on wspr5a, 2026-12-16.** On the same Trixie ARM64 Pi 5 with no transmitter attached, the corrected script installation (daemon `95fb1e00…` and worker `155ab37d…` above) and published RP1 2.0.0-1 migrated together to `wsprrypi-core 4.0.0~rc.2.2-1+trixie.local1797436629487731889` and published RP1 2.0.2-1. APT verified an isolated signed file feed with only these two archives. Core SHA-256 `7e48067fc217b71926bda8ac9db840461d4a2bd18e6e91b4a64fcabacbb60654`. Final external enrollment script SHA-256 `55989a5c735f7d098a5ddc53908c6d2407546beb2ab055ac7be5f21ae10e9898`. The core package was unchanged between attempts. The test used `apt-get -y --no-remove --no-install-recommends install wsprrypi-core=4.0.0~rc.2.2-1+trixie.local1797436629487731889 rp1-gpclk-dkms=2.0.2-1`.
- **Interrupted run and correction.** The initial pre-unpack hook tried to load the retired script worker. Services stayed stopped with RP1 neutral. The test operator replaced the external hook and updated its enrolled hash under lock, preserving the transaction and archive witnesses. Retrying the same APT command completed the handback. The corrected hook uses the enrolled coordinator and hash-checked predecessor companion for the lock and witnesses during the gap. Installed runtime checks still govern handback. The first migration left the dormant local logging unit shadowing the packaged service. The final run included the reviewed inactive, disabled unit and binary in the predecessor manifest. Active, incomplete, or overridden logging requires separate review.
- **Uninterrupted repeat.** All eight original predecessor files matched their earlier hashes. The final transaction began at 10:15:25 CST and completed without intervention. Four inhibited starts deferred route verification and one final start verified GPIO4. Before and after, GPIO4 was exact, clock/GPIO/DMA were quiescent, and Transmit was false. The configuration digest sampled every 250 ms stayed unchanged. All seven record payload hashes matched. Both enabled services ran the packaged executable with the daemon headless. Web was absent and logging remained disabled under the vendor unit. DKMS reported both installed kernels, dpkg audit and package verification were clean, and no pending hold or predecessor remained. A repeat finish preserved both PIDs and the four application and provider receipts. A live removal preview refused before service stop with the provider still bound. Local checks passed 194 Python regressions and eight package build tests.
- **Setup and reset findings.** Eleven failed units predated this work. One broken pipe during initial predecessor setup and two failed requests during test reset brought the baseline to 14. No failed units were cleared or added during either migration window. Reset exposed that core removal could strand the packaged route companion. Core removal now requires prior runtime retirement. With core removed but its dependency record retained, RP1 removal reported ambiguous package inventory after DKMS removal. Reset required core purge, verification of provider absence, and completion of terminal retirement through the provider tool. This is separate from migration and is not a qualified unattended teardown. The disposable Pi retains the test feed and headless packages. Local evidence is under `Release-Evidence/WsprryPi/phase4/wspr5a-e2140152`.
- ✅ **Residual core record removal retest on wspr5a, 2026-12-16.** Published RP1 v2.0.2 rejected the live dependency-only dpkg entry after removal. The local provider correction accepted only the exact versionless `unknown ok not-installed` response without diagnostics. The installed helper removed itself, returned `providerAbsent=true` and `retirementPending=false`, and left `wsprrypi-core` in `config-files` without purging it. The corrected WsprryPi APT hook also accepted reinstall from this state and retained the 1.x upgrade refusal. All 165 provider lifecycle and 195 consumer checks passed. The Pi retains the local lifecycle helper and enrollment hook alongside the published 2.0.2-1 package.
- **Restoration boundary.** Restoration used provider apply, core reinstall, neutral activation, service start, and explicit `runtime_reconcile.py install`. Starting against neutral produced one failed request (`73-178223-0`) before GPIO4 restoration. The next normal restart added no failures. All seven station records matched, both services were active and enabled, both DKMS kernels were installed, and GPIO4 was exact and quiescent with transmission disabled. This verifies removal and controlled restoration only. Test logs are in `/root/residual.IGWtcf` on the disposable Pi.
- ✅ **Controlled reinstall and route restoration, wspr5a, 2026-12-16.** The previous neutral-start failure did not recur. The signed test core `4.0.0~rc.2.2-1+trixie.local1797436629487731889+restore1` (SHA-256 `1d51eca213ed167589206da80baaef8122bd1843929d67e86002938eee1fa7ee`) repackaged the prior ARM64 candidate with only the rendered worker and package metadata changed. The test used RP1 2.0.2-1 with the locally corrected provider lifecycle helper and enrollment hook. After actual removal and reinstall, two starts against the verified neutral installation waited with transmission inhibited. Explicit `runtime_reconcile.py install` restored GPIO4. The restoration restart and a subsequent ordinary restart both verified the route. An identical APT reinstall preserved both service PIDs. All seven saved record hashes matched. Both services remained enabled and finished active, GPIO4 was exact, clock/GPIO/DMA were quiescent, and transmission stayed off. The same 15 failed units remained throughout, with no new failures in the journal and no resets. A kernel power-LED link warning was separate from systemd. Evidence on wspr5a is under `/root/residual.IGWtcf` (pass1, journal1.log, baseline1.failed, current1.failed, and repeat1.log). GPIO20 received software coverage only. This test used controlled restoration, with no RF qualification.
- ✅ **RP1 v2.0.3 published-release preflight, 2026-12-16.** The working tree based on `e2140152` selects [v2.0.3](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.3) at `4120fa3509ecf6cd048f02c3075384f18a7dc3ea`. Production `auto` and local CI pin checks passed. All seven downloads matched the retained candidate byte for byte. SHA-256 for `rp1-gpclk-dkms_2.0.3-1_all.deb` is `b5d724c5089ebac6c575fc5a8ba738add27e2f8e596d2a5d22f7f8fa9f3f9edc`. The independent rebuild and publication audit with WsprryPi requirements passed. GPIO4 and GPIO20 matched UI and CLI selections of 2, 4, 8, and 12 mA. Substituted source commits and trees were rejected. All 156 focused tests passed. No installation or live migration ran during preflight.
- ✅ **Formal v2.0.3 consumer acceptance passed, 2026-12-16.** Clean WsprryPi commit `b01ea66a25bb64905e8d532241fb5c0dd3dc853c`, tree `cc0a072aef287c828fd8a7e6720df5f958f14b7d`, accepted the published provider above. The Debian run of `python3 -B scripts/maintainer/accept_rp1_release.py --provider-source /provider --candidate /downloads --compare-retained /retained --verify-publication --release-tag v2.0.3 --output /checks/formal` verified the independent rebuild, all seven published assets against the retained candidate, and both GPIO routes. Both source checkouts remained clean. The receipt reports `publicationVerified=true`, `productionSelectable=true`, and `installationPerformed=false`. Receipt SHA-256 `adf98eb76781f56033a5393f4aac237522bcfdb985dd10ffa7d1c92f32a38515`. All 152 focused clean-checkout tests passed. The four additional reconciliation tests in the earlier preflight belong to uncommitted Phase 4 work. This check did not exercise live hardware or joint migration.
- ✅ **Phase 4 coordinator qualification, 2026-12-16.** All 40 isolated systemd cases passed on Bookworm and Trixie, each with arm64 and armhf userspace, full and headless. The [guest procedure](station-package-build.md#check-station-provisioning-in-systemd-guests) used one disposable snapshot per case, no network or hardware passthrough, a private signed file feed, a synthetic Pi 4, the original application archives above, and published RP1 2.0.3-1. Enrollment SHA-256 `984740e0a9fa1e534f0eaf3296e169ba9c194f477d708a7d5da4643807c23cc1`, script reconciliation worker `e9849d4dd25b978c1d5205483ee78c3248586e0583dcf8b4191941fc7853354a`. This qualifies the external coordinator. The final package results appear below.
- **Matrix.** Run `bash /input/station_recovery_guest_test.sh --disposable-guest "$suite" "$arch"` for each profile with five kernel argument sets. `normal` covered interrupted upgrades, configuration refusal and repair, identical reinstall, legacy entry guards, web removal where installed, removal and purge with return, and reset with fresh admission. `joint scheduled` and `joint scheduled driveronly` exercised 2.0.2-1 → 2.0.3-1 alongside the application and independently with simulated scheduling. The joint case included provider and combined reinstalls. The predecessor application dependency remained intact. `provider` refused 1.1.5-1 replacement before mutation on core and upgraded inactive 2.0.0-1 on full. `takeover published bridge` refused direct RC.2.2 takeover and a stale coordinator, then accepted the matching intermediate script build and preserved the checked SQLite records. These fixtures used constructed service units and locally built intermediaries. They do not establish public installer migration, active RP1 recovery, credential usability, or RF behavior.
- **Assessment and retest.** Two initial headless ARM64 reset tests queried local control before it was ready. The fixture now retries only the explicit unavailable response for up to 30 seconds while the daemon is active, rejects restarts, and requires JSON boolean false for transmission. Bookworm armhf observed the transient and recovered. All eight lifecycle cases passed, followed by four more successful ARM64 lifecycle repeats. Eight isolated readiness probes, 202 Python tests, and the C++ migration validator passed. Each final guest log had the expected markers, package transitions, exit status zero, and shutdown. The deliberate ambiguous-path configuration failure preceded successful repair. Guest swap, autofs, and Apache ServerName diagnostics were unrelated to station verification.
- **Evidence.** Maintainer storage `~/Release-Evidence/WsprryPi/phase4/coordinator-b01ea66a/` contains input manifests, build and serial logs, fixtures, readiness probes, and the verified matrix. SHA-256 of `verified.json` is `d012707034ed9179a376bc6cae2c4bd2524655ef26a613f10c867110dd366384`.
- ✅ **Local script migration and authentication, 2026-12-16.** All eight isolated systemd cases passed on Bookworm and Trixie, each with armhf and arm64, full and headless. Run the same guest command as the coordinator matrix with `takeover published bridge paired`. The local intermediate build `4.0.0-rc.2.2-codex-apt-packaging+b01ea66a` used the working tree and the private APT candidates listed above. The [paired takeover fixture](station-package-build.md#private-lifecycle-qualification) uses the published RC.2.2 executable and an installer-rendered service set. It starts the RC with the simulated backend and transmission off, populates the RC-created database through its storage owners, and checks direct refusal before replacement. The local installer stages the matching intermediate executable, checks the ABI and runtime as an unprivileged account, replaces the old executable under the idle policy, and admits the saved state. A stale coordinator and an edited predecessor unit must fail before the private signed APT transaction succeeds. Shell and systemd paths, profile, saved listeners, installed versions, database records, authority, enabled-on-boot preference, stopped handoff, and simulated package startup are checked. This is a local executable update using installer functions. Public download selection and the entire online installer remain untested.
- **Credential evidence.** Five checks per guest cover the RC baseline, direct refusal, intermediate installation, APT takeover, and packaged service restart from the stopped state. The C++ probe loads the saved Pico profile from SQLite and uses the production TLS client against a loopback peer requiring the original certificate. The Pi pairing owner reopens the manager record for a TLS handshake with the original key and rejects a changed key. The seeded relationship exercises existing authorization, with no new pairing or credential import during takeover. Independent Trixie ARM64 fault runs rejected a substituted peer secret and a client key with mode 0644. No operator credentials, physical Pico, discovery, live Pi, or RF path were used.
- **History boundary.** The four ARM64 cases passed. Both stopped stores retained their records. The script account setup must include the logging group before History creates its socket directory. The packaged observer reopened the original database with the same inode, incarnation, lanes, and authority, a new clean session, and unchanged loss state. A separate armhf RC experiment outside the supported Insights matrix refused observation because lock-free counters were unavailable. The RC wrote a receipt database before refusing. The standalone armhf tests require that an absent optional store stay absent.
- **Reassessment.** All 40 client certificate checks, 40 existing Pi management authentications, and 40 wrong-key refusals passed. The first Trixie armhf full run that reported a busy lock revealed an early read in the fixture. The bounded startup check passed eight deterministic readiness cases and the repeated matrix with transmission off and no service restarts during the observation. The migration validator, 202 Python regressions, SQLite catalog tests, and 268 pairing TLS checks passed. The audit rejected missing milestones, added failures, and a simulated secret leak.
- **Local evidence.** `/Users/lbussy/Release-Evidence/WsprryPi/phase4/migration-b01ea66a` contains the intermediate source and four binaries, probe builds, test fixtures, per-platform input digests, and serial logs. All 72 evidence files verified. The final v14 matrix summary `verified.json` has SHA-256 `67422797b4333a2570ea88c7e0546891923a11d63842a3970867e881a021f060`. The four additional armhf diagnostic runs preserved residual receipt stores while observation remained unavailable. They confer no armhf Insights support.
- ⏳ **Item 3, active recovery, 2026-12-16.** The provider-only retry replaced a changed archive witness before unpack. Both APT retry and dpkg now verify the held attempt and intent without admitting a new nonce. Combined recovery retained its witness. The packaged Apache proxy dropped the external Host and upgrading its configuration left old workers serving the previous rules. Station endpoints now preserve Host, and service handback reloads an active Apache before releasing the pending marker for an affected running web service. A reload failure keeps the marker.
- **Candidate boundary.** The installed station binaries are the coordinator matrix inputs above. The corrected web fixtures replace only the Apache configuration and package checksum metadata, using local versions in disposable feeds. Their SHA-256 digests are aarch64-trixie `825337ec74cb7ecbda0ef78929c99c03c94108abed4645cfdab6a97f42656ef7`, aarch64-bookworm `8ce600298942050058e923ac2b5d4a074fe9ce90b66850c80ec3857d955a3a55`, armv6-trixie `57d159051467b1ab93fd2d0a998abd728ac9886db41f7811dd34089bdcf78372`. These are qualification inputs, not published packages.
- **Installed recovery.** 68 isolated cases produced 72 checked boot logs. Bookworm arm64 and Trixie arm64 and armhf each exercised eight scenarios with full and headless packages. Cases covered provider-only and combined upgrades, interrupted APT retries with altered evidence on both paths, dpkg recovery after acceptance and after route completion, changed GPIO intent, and a repeat with a single corrected candidate. In the first feed, dpkg-scanpackages selected the corrected archive over a duplicate version. The audit checks the selected filename and both hashes. Four additional ARM64 cases verified reboot reporting, a same-boot hold, and restoration once after a changed boot ID through the installed recovery service in an isolated target. Bookworm armhf is outside active RP1 support.
- **Operator conflicts.** Sixteen additional Trixie arm64 cases in that total distinguish attempted writes from changes to the simulated configuration. Installed route helpers refused clear, GPIO20, and Si5351 while a transaction held the route. A modeled changed GPIO20 selection prevented GPIO4 restoration and produced a route-review notice. Injecting a missing GPIO selection or a different backend directly into the model bypassed admission. Recovery refused that inconsistent state before restoration and completed after the fixture restored the original evidence. These injections do not represent accepted Setup edits.
- **Two-browser checks, separate from the 68 cases.** Two further Trixie arm64 full upgrades passed with independent desktop and mobile Chrome profiles. Provider-only Scheduling changes read back before the transaction, during retry, in recovery, and after restoration. The combined upgrade stopped the web service. A draft survived disconnection, the editor read the previous value after reconnection, and recovery and final edits succeeded. Both guests verified the final locator in SQLite and transmission off. QEMU forwarded connections reset some parallel asset requests. The final browser checks paced resource requests and kept the guest pairing listener available with the simulated backend. Update checks were blocked. The simulator does not advertise GPIO hardware.
- **Evidence limits.** Real signed local APT indexes, dpkg, installed services, and RP1 2.0.2-1 to 2.0.3-1 archives ran with inactive provider hardware and modeled ownership, retirement, activation, configuration, and route acknowledgements in a guest copy of the enrollment hook. The station ran with transmission disabled. Emulated swap service failures were unrelated. These checks do not qualify physical routing, enabled scheduling with an active driver, or all D01–D13 scenarios against unchanged binaries.
- **Reassessment.** All 205 Python tests, the C++ migration validator, and six UI suites passed. The retained evidence in `/Users/lbussy/Release-Evidence/WsprryPi/phase4/active-b01ea66a` passed `python3 audit.py` and `shasum -a256 -c SHA256SUMS` (1,151 entries). The SHA-256 digest of `verified.json` is `992fa31cb73ddcd0112e6864314fca2efa6d5d650101c911f9edd265b2729e75`. The directory includes negative controls and diagnostic runs outside that passing matrix.
- **Item 3 follow-up, 2026-12-16.** 28 Trixie arm64 isolated systemd guest cases passed (14 each, full and headless). The signed local feed supplied RP1 2.0.2-1 → 2.0.3-1. Debian unattended-upgrades 2.12 installed the provider alone with unchanged service identities and the combined set with application replacement. Stopped and masked stations stayed inactive. The running daemon remained disabled at boot.
- **Service policy correction.** Both original combined retries bypassed a denied start. The hook now checks stop and start permissions before release and service shutdown, rejects unexpected active units, and rechecks start policy before releasing the package hold and starting each inactive unit. Stop refusal left service identities unchanged. Start refusal during retry and after unpack retained recovery custody. Lifting the denial allowed completion.
- **Scheduling and retries.** Provider-only and combined cases modeled enabled intent, Stop between attempts, and Stop just before handback. Unchanged intent yielded one resume acknowledgment, including combined retry. Stop yielded none. The fixture modeled RP1 ownership, route operations, scheduling observations, and daemon acknowledgment. Production grant eligibility and commit verification ran against those observations. The installed simulated daemon stayed off. No live scheduling, GPIO, or RF claim. Five controlled-clock tests ran inside guests. The host retry test and six UI regressions passed along with 206 Python tests and the C++ migration validator.
- **Audit.** The 28 accepted logs in `/Users/lbussy/Release-Evidence/WsprryPi/phase4/policy-b01ea66a` passed `python3 audit.py | cmp verified.json -` and 122 checksums passed. The emulated swap failure was unrelated. Excluded diagnostic `auto3` showed unattended selection of a held application when both updates were offered. The provider-only test used a feed offering only the provider update. The diagnostic did not independently verify the hold before APT started.
- **Hold reassessment.** Sixteen additional full and headless cases passed (44 guest runs total across both rounds). With both updates offered, verified dpkg holds survived unattended provider-only replacement with default and disabled APT caches. The diagnostic cache cause remains unproven. New combined transactions check dpkg selections directly before taking custody. Even an explicit APT override of a held core failed before provider retirement or service changes. Both profiles completed after explicit unhold. The final hook passed 12 of the 16 additional runs, including the forced conflict, unattended joint and held provider-only updates, late policy denial and recovery, and interrupted scheduling retry with and without Stop. The other four characterized holds before the guard. All 207 Python tests and the C++ validator passed on reassessment. The evidence subdirectory `holds` passed `python3 final-audit.py | cmp verified.json -` and all 47 checksums.
- ✅ **Item 4, inactive RP1, 2026-12-16.** Offline QEMU systemd snapshots used simulated station output with transmission off. Trixie ARM64 covered an older Pi 4 with automatic policy and a Pi 5 with explicit opt-out. Bookworm armhf covered Pi 5 and CM5 with automatic inactivity. The Si5351 fixtures check the saved backend, policy, absence of an RP1 receipt or route intent, and disabled transmission after interrupted upgrade recovery, identical reinstall, removal and return, and purge and return.
- **Admission and retirement.** The former worker returned operator-switch authority on inactive fixtures. Startup, explicit selection, recovery, and final activation now consult provider policy. A missing helper cannot authorize a managed station. The real 2.0.3-1 preflight and a simulated prior owner ran on Pi 5 and CM5 model fixtures in both guest environments. Each model rejected a foreign binding, retired attributable GPIO4 and GPIO20 routes exactly once across retries, and refused reactivation. Eligible ARM64 admitted selection and adding the disable marker blocked it. Owner retirement and installed package lifecycle were separate tests, with no physical GPIO or RF activity.
- **Automatic migration.** On Bookworm armhf, Pi 5 core and CM5 full both refused direct RC.2.2 migration and accepted the local intermediate with automatic inactive policy and preserved station data. An absent receipt alone is insufficient. The enrollment hook requires affirmative inactivity for automatic policy, no stale binding or ownership, and disabled scheduling. An active predecessor route still requires an eligible driver policy or prior retirement by its owner.
- **Fixture corrections.** Both original Bookworm web fixtures returned HTTP 403 on the same-origin WebSocket check. The current Apache configuration corrected the old fixture. Two headless runs returned success while reporting a failed reconciliation unit. Initial setup now waits for the queued systemd job before replacing station state. The observed four-second reconciliation exceeded the previous three-second delay. The audit rejects failed station units independently of script exit status.
- **Item 4 evidence.** All 14 selected boot logs passed (eight full or headless lifecycle runs, two migrations, and four policy probes including repeats). The Trixie build used the working tree at cf098802 with local edits. Bookworm used the existing armhf executable with a locally repacked web configuration and, for the final lifecycle runs, the corrected packaged worker. The bridge used the corrected enrollment script. These are private fixtures, not final four-platform release candidates. The unrelated Trixie emulated swap failure was left untouched. All 212 focused Python tests and the C++ migration validator passed. In `/Users/lbussy/Release-Evidence/WsprryPi/phase4/inactive-cf098802`, `python3 audit.py | cmp verified.json -` and all 47 SHA-256 checks passed.
- ✅ **Insights migration and recovery, 2026-12-16.** Eight offline Bookworm and Trixie ARM64 systemd guests covered published RC.2.2 direct refusal, a local takeover-capable intermediate, and actual APT migration interrupted after script retirement before unpack. Full and headless profiles each ran with forwarding on and off. The installed Insights station supplied its accounts and runtime. The initial forwarding-on case reproduced an unowned service command after unpack because the observation override still used `/usr/local/bin/wsprrypi`. The external enrollment hook now verifies the installer-owned command, activation receipt, station revision, and live installation under the shared lock, retires the script units, and updates the owned executable path and activation receipt with retry protection. Both disabled profiles per suite kept the producer socket absent and preserved the stopped History store. All enabled profiles reopened History and each delivered six queued records exactly once with a matching checkpoint. The effective vendor command was checked before simulating output.
- **Installed station recovery.** Four additional full ARM64 guests interrupted actual upgrades after unpack. With forwarding enabled, a policy denial after SQLite admission held startup until dpkg repair. With forwarding disabled, ordinary APT retry completed. Checks covered worker identity and policy, credentials, enrollment, queue, receipt identity, independent station removal and return, and Insights owner refusal while enabled. Separate disabled fixtures rejected edited units and exercised Insights removal, repeated removal, and reinstall. Both enabled cases delivered six records apiece after WsprryPi returned. The test endpoint was a loopback HTTPS receiver. The dedicated Ubuntu collector, PostgreSQL, hardware, and RF were outside the Raspberry Pi OS fixture. No Insights installation on armhf and no Insights repository changes.
- **Deferred provisioning.** On all four platforms, three boots per offline core installation verified deferred setup, refusal with a deliberately unsafe symlink, repair with the original input, and preservation of an administrator edit after another boot. The intentional service failure was followed by successful startup. Unrelated Trixie emulated swap failures were left untouched.
- ✅ **Interruption coverage, 2026-12-16.** Eight additional Bookworm and Trixie armhf cases covered core and full stations, complementing the prior ARM64 recovery results. Each profile interrupted before unpack and after unpack, with the full profile also interrupted between core and web. Four reboot cases held startup across a real guest reboot and resumed with dpkg configuration and preserved data. Four simulated scheduling cases recovered from configuration failure and post-admission start denial and preserved enabled intent through reinstall. The old Trixie armhf web fixture failed same-origin WebSocket validation with HTTP 403. Both Trixie profiles passed after repacking the existing executable with the current Apache configuration as `4.0.0~rc.2.2-1+trixie.local1797516000000000000`. Reboot and admission fixtures used distinct input sets. These private tests do not qualify the final release bytes.
- **Audit and evidence.** The 24 selected cases across 36 guest boots passed. The external enrollment changes affect script retirement. Repeated migrations used the corrected hook with real signed local APT feeds and simulated station output. All 217 focused Python tests and the C++ migration validator passed, including tests for an interrupted receipt update, edited files, a concurrent installer, a missing runtime lock after reboot, and a mismatched installation. In `~/Release-Evidence/WsprryPi/phase4/interrupt-insights-cf098802`, `commands.txt` records the runs, `python3 audit.py | cmp verified.json -` passed, and all 57 checksums verified.

### Final Phase 3 regressions on Phase 4 candidates

✅ 2026-12-16. The final local release and debug builds used the working tree at `cf098802d4c8a6e01ae0e32515d451bbb0d782ac` and versions `4.0.0~rc.2.2-1+<suite>.local1797519900000000001` and `4.0.0~rc.2.2-1+<suite>.local1797519899999999999`, respectively. ARM64 rebuilt application objects. The armhf builds reused dependency-checked objects and rebuilt affected sources and metadata. Earlier resource-limited build attempts were discarded. The later guest test change does not ship in the packages. Preserve the earlier evidence against its original versions.

| Suite | Architecture | Accepted cases | Boots | Release core SHA-256 |
| --- | --- | ---: | ---: | --- |
| Bookworm | arm64 | 17 | 19 | `dfeaed1eeebde364e0ee69c99eb252ff7628fadc551f6d6b8a3e82a765533cdb` |
| Bookworm | armhf | 15 | 17 | `53a984a2eba887d3512d5ed827613c72a3b03f2f2d2834a1eedd352bdf3d6b00` |
| Trixie | arm64 | 17 | 19 | `c964a179e88a13e5e4524cc38fff513662f2d7c822a3d9152058ae7669e3a027` |
| Trixie | armhf | 15 | 17 | `3cbc6c296ba0670b6aa4c00c53e94728f165695d5970684d9fd9fbb12e69134b` |

- All 64 selected cases passed across 72 disconnected systemd boots. Each platform covered live, denied, masked, deferred, and retried provisioning, protected upgrades, standalone operation, developer debug-to-release installs and holds, and core and full interrupted upgrades, scheduling, identical reinstall, diagnostics, removal, purge, reset, and return through a private version fixture. The deliberate unsafe symlink refused startup on the second deferred boot and recovery passed on the third.
- Installed Insights with forwarding on and off, removal, recovery, and dual-store WAL checks passed on ARM64. Four initial armhf lifecycle attempts incorrectly requested Insights history enrollment and stopped on the lower version before upgrade. The supported standalone lifecycle passed on both armhf suites. No armhf Insights installation claim.
- Bookworm armhf exhausted the four retained job slots during busy captures. The guest now retries backup and upload admission only on an explicit busy refusal with empty stdout and exit 2. Five focused checks covered transient and persistent busy, denial, ambiguous output, and transport failure. Trixie armhf core reported `storage_unavailable` once during backup. A separate fresh guest passed with identical bytes. The cause remains undetermined. The test still fails on this error. Unrelated Trixie loop and swap unit warnings remained visible.
- All eight sets passed package inspection, shared web and metapackage byte comparison within each suite and profile, uploader content and root ownership with mode 0644, and debug symbol checks including executable debug-link CRCs. The symbol-only files produced a readelf interpreter warning. The focused suite passed twice with 217 Python tests and the C++ migration validator per run.
- Local evidence in `~/Release-Evidence/WsprryPi/phase4/candidates-cf098802` includes packages, manifests, drivers, selected logs, and failed attempts. SHA-256 of `SHA256SUMS` is `c343cbeae640308b2863ac8cee6d8c3abfbe8c321920dbfc72bceac6749f5589`. These results cover private software fixtures only.
### Published intermediate and Phase 4 closure

- On 2026-12-17, `6973f92d` passed [29 validation jobs](https://github.com/WsprryPi/WsprryPi/actions/runs/50113714087) and [five station build jobs](https://github.com/WsprryPi/WsprryPi/actions/runs/50113714341). All 12 package hashes matched their clean-source manifests. Enrollment now recognizes verified inactive pre-RP1 stations without requiring a Pi 5 reconciliation worker and resolves the owned helper after unpack.
- [Merged devel](https://github.com/WsprryPi/WsprryPi/actions/runs/50132033361) and the [annotated tag](https://github.com/WsprryPi/WsprryPi/actions/runs/50142281968) each passed 29 jobs at `506b3a65c80b212cf0ce5ba35ffc363bfe0c8a1b`. Runner acquisition cancellations, one recovery capture failure, and one unexpected browser dialog passed on targeted retries without edits. The recovery suite and three local Setup browser runs passed. The two intermittent test failures have no confirmed cause.
- [v4.0.0-rc.2.3](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-rc.2.3) is a testing prerelease. The stable selection remained `v3.2.1`. All six draft and public downloads matched the staged bytes. Publication manifest SHA-256 was `de0a995129011dcccd43df81a0a5cccd5ff718e537467cd006e7231730b64f3c`. The installer fetch helper downloaded the correct executable in Bookworm and Trixie armhf and arm64 userspaces. All four matched the public assets and reported `4.0.0-rc.2.3+506b3a65`.
- Two networked Trixie arm64 systemd guests with synthetic Pi 4 identity refused direct RC.2.2 enrollment before takeover. Full and headless public installer commands then installed byte-identical RC.2.3 executables. With station services stopped and RP1 inactive, both profiles transferred ownership to the private signed file feed using CI packages `4.0.0~rc.2.2-1+trixie.local1797528390145687994`. Station metadata, records, and record versions matched at both transitions. State validation and dpkg audit passed. These checks cover software migration only. The guest SSH generator reported a boot warning unrelated to the station.
- Evidence under `~/Release-Evidence/WsprryPi/phase4/rc223` includes the release packet, downloaded assets, CI manifests, fetch output, and `vm/publicfull.log` and `vm/publiccore.log`. No public APT feed or production signing was used. Phase 5 was on hold at Phase 4 closure.

## Phase 3 local package qualification

✅ 2026-12-15. WsprryPi commit `215abfcc00727a3c96818e4b1d3e98969f964676` on `codex/apt-packaging` selects [RP1 v2.0.1](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.1) at `1f2aeb641279888ab06733db0eb8b017d10ebc14`, tree `a8bde106d5b6a30a806b4d80b422d305c2e9cc89`. CI reads the same installer pin. The published `rp1-gpclk-dkms_2.0.1-1_all.deb` SHA-256 is `b37a7de3a03251f9e84e2cf17879c4368416eeb998b3bb2816f03597fac67e1f`. Keep it separate from the Phase 2A synthetic successor with the same Debian version.

- ✅ All seven downloads matched retained assets. The release-profile rebuild, publication audit, automatic production bootstrap, CI source check, and working-tree UI and CLI comparison passed for both routes at 2, 4, 8, and 12 mA. With `RP1_DKMS_SOURCE` set to the fresh tag checkout, 151 focused Python tests, two package checks, and two real provider contract tests passed. A regression rejects the synthetic successor before helper execution.
- ✅ The Phase 3 core package requires `rp1-gpclk-dkms (>= 2.0.1-1)` and `(<< 3~)`. All 16 simulations with repacked local3 dependency fixtures across both suites, architectures, profiles, and recommendation settings accepted the RP1 bound. The initial picotool blocker was resolved in [3a](#3a-pico-usb-support). These fixtures are not rebuilt station candidates. No installation or hardware check was performed.
- ✅ Formal published-release consumer acceptance passed on 2026-12-15 from the clean WsprryPi tree `b889a4b43706ba30ffc773cd10c58d2ec04d4d7c`. The verifier independently rebuilt the release, verified publication and all seven retained assets, matched the installer tag and commit, and confirmed both GPIO routes and the UI and CLI drive choices. The clean checkout passed 54 installer and acceptance tests and two public provider contract tests. The prior clean revision was rejected for its old pin. Evidence is at `/Users/lbussy/Release-Evidence/RP1-GPCLK-DKMS/2.0.1-1/1f2aeb64/evidence/wsprrypi-215abfcc/acceptance.json` with SHA-256 `ac651c6225a9c36494b219bcd28e68116bd04753699f1caab624a04fc699e7a4`.
- ✅ Phase 3 complete. Item 3a and [fresh installation across all four platforms](#fresh-station-installation-matrix) passed. [Reinstalls and lower-version upgrades](#identical-reinstall-and-lower-version-upgrade) passed with scheduling on and off, including late operator Stop. The [service policy and provisioning matrix](#service-policy-and-provisioning) passed locally. The [developer package matrix](#developer-builds-and-holds) passed locally. [Installed Insights coexistence](#installed-insights-coexistence) passed for all supported cases. [Clean CI builds and final verification](#candidate-verification) passed.

To repeat acceptance, use the clean consumer revision above and a clean full provider clone at the tag. Supply absolute paths to the provider, downloads, retained assets, and a new external evidence directory.

```sh
python3 -B scripts/maintainer/accept_rp1_release.py --provider-source "$PROVIDER" --candidate "$DOWNLOADS" --compare-retained "$RETAINED" --verify-publication --release-tag v2.0.1 --output "$OUTPUT"
```

### Candidate verification

✅ 2026-12-15. [Station candidates](https://github.com/WsprryPi/WsprryPi/actions/runs/49675559406) passed all five jobs on clean commit `4ec7a2c255d72545f3a66d04a2a33117a6c96259`, source digest `394c14999ee0d16bf7cc657c1296ef411b20d755b39e440ea24eb496ea505aa2`. [Non-hardware CI](https://github.com/WsprryPi/WsprryPi/actions/runs/49675559597) passed all 29 jobs on attempt 2. The initial macOS backup returned `storage_unavailable` before interruption. Ten focused runs and the full local `make recovery-integration-after-portable-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=` matrix passed with hardware disabled. Only the failed job was rerun. The cause was not established. No assertion or recovery behavior changed.

Use the unsigned `4.0.0~rc.2.2-1+<suite>.local1797377848376495630` set below for Phase 4. Download with `gh run download 49675559406 --pattern 'station-*' --dir "$OUTPUT"` within the 14-day retention window. Local verification files are temporary under `/private/tmp/phase3-ci-49675559406`. Each builder ran `python3 -B scripts/tests/station_developer_test.py` and `python3 -B scripts/build_station_debs.py --output "$HOME/packages" --ci-sequence 1797377848376495630 --jobs 4`. All 12 package downloads matched their manifests, including identical architecture-independent packages within each suite. Checks covered package relationships, ownership, permissions, ELF architecture, loaders, and installed library resolution.

| Suite | Package | Architecture | SHA-256 |
| --- | --- | --- | --- |
| bookworm | wsprrypi | all | `c3ee2a72cd53eaa532e42c259dedefe6bb00af1e489f662904e610ce7bab06a4` |
| bookworm | wsprrypi-core | arm64 | `639e1fd04f8823f07a2542cc0c29340c6d7b4bdebc87748356e27c878030d4f7` |
| bookworm | wsprrypi-core | armhf | `48caacc99eeaee6fb9f9ab295fd6a6a1c56eef73e0d4fcb9d486c8850b4f0ff3` |
| bookworm | wsprrypi-web | all | `04d408dc45134d23ee98af7eae35a0c85b9b15938390ef2810b0b50dc24701d3` |
| trixie | wsprrypi | all | `cbad7c0db3285e87d4318a42dacad93d0e5b0aa5a6161b2fed1ef02bd813fa70` |
| trixie | wsprrypi-core | arm64 | `c4ce176d68f24e31010b286c77f996c340ffaed2b256c21db1ca68213947bc4f` |
| trixie | wsprrypi-core | armhf | `cdf740fd1ee2628f342089d24134fca1d038d6921488584c258f81cf7c47097d` |
| trixie | wsprrypi-web | all | `1cb802ace9078d2a6adc57a725fbbc26b609da553238ae1195b0ed11d56b100e` |

All 16 isolated systemd guests passed with the published RP1 2.0.1-1 above and project picotool 2.3.1. Each cell tested both core-only and full installation with recommendations off, followed by identical reinstall or upgrade from `local6`. The downloaded candidates preserved operator state and disabled scheduling. Checks covered running executable identity, maintenance access, full-profile Apache and readiness, core-only web absence, transaction cleanup, and boot state. The first Trixie arm64 check incorrectly rejected a retained first-install reboot notice. All four cases passed again with a check for unchanged boot files and boot identity and no additional notice. Scheduling-on, policy, and Insights evidence below used local builds. These simulated guests did not exercise physical hardware, RF, migration, or a public APT feed.

**Build policy follow-up.** Use [local builds](station-package-build.md#choose-where-to-build) for routine changes. Reserve the full four-platform CI build for candidate verification. Matching packaging branch pushes currently trigger it automatically. Revisit that trigger when on-demand dispatch is available on the default branch.

### Installed Insights coexistence

✅ 2026-12-15. All eight supported scenarios passed. [Guest procedure](station-package-build.md#check-station-provisioning-in-systemd-guests) and [test assertions](../../scripts/tests/station_insights_guest_test.sh). The isolated Raspberry Pi OS Lite guests used systemd, a synthetic Pi 4 identity, no network adapter or passthrough, a signed private file feed, and the full WsprryPi web profile. The lower version was `4.0.0~rc.2.2-1+<suite>.local6`. Candidates were the edited release builds listed below in the developer matrix. Source baseline was `63069370a08d679cf9417539fdcba53b19b4a2b4` with local Phase 3 changes.

| Target | WsprryPi alone and foreign override | Installed station off | Installed station on and recovery | Candidate core SHA-256 |
| --- | --- | --- | --- | --- |
| Bookworm armhf | PASS | Unsupported | Unsupported | `241a4bdab654550c3dedead165ae41898e1fb15a1f5565d6248bf0480af2a42a` |
| Bookworm arm64 | PASS | PASS | PASS | `2d74776019576ec874c4e49fa74519ff972cef78781c855b2098761b7a99ed33` |
| Trixie armhf | PASS | Unsupported | Unsupported | `e51b3a7b840505e5d5c8f22809f0d85a485bac30aedb05c8c5c61adff48ae4c7` |
| Trixie arm64 | PASS | PASS | PASS | `3aa083124988a9b35f0b86823ba34af745d890205d80c8223587ed78feeb4b8f` |

The standalone case rejects a foreign observation override before package installation and compares protected files and units before retrying. It checks the install plan, installed packages, runtime, and units for unintended Insights, PostgreSQL, or Grafana dependencies. After configuring a valid idle simulated station, the installed caller must report ready and the role missing before and after identical reinstall and upgrade. The guest overrides select the simulator and clear the hardware startup hooks that reject simulator arguments. Transmission remained off.

The [station policy](../../config/history-station.json) matched the rebuilt Insights 0.1.0 archive at `785c2c44009d5d319b094e0f0d92d0a7ab2d76a9`, SHA-256 `67b96dd30350a6e4a2a6aef7faebcb7da30021919c34b94f0962cb97d7ab5428`. Both arm64 guests installed it independently with an offline wheelhouse and disposable credentials. Reinstall, upgrade, and candidate reinstall preserved device identity, local History incarnation and receipt database identity, lane positions, custom Apache configuration, runtime target, enrollment and credential hashes, worker PIDs and unit policy, and queued payloads. The installed presence and status routes, vendor unit, effective command, and live executable agreed. Explicitly disabled workers stayed stopped with no observation override. Editing the owned override blocked the enabled upgrade before unpack without changing the running daemon or protected snapshot. Restoring the original allowed retry.

With the endpoint down, the installed spool validated a software capture and the forwarder reported delivery pending. Each restored loopback HTTPS receiver verified the bearer and received all six expected records once. The forwarder applied digest acknowledgments, removed the acknowledged records, and retained the checkpoint matching the installed reader's live producer head. The fixture and live producer have different incarnations. No physical transmission was used.

Early fixture runs exposed incorrect simulator override ordering, a process argument separator error, and transient HTTP 409 responses. The final fixture checks the running command against systemd and retries only read-only target requests returning 409 with code `capacity`. All eight final logs matched the same fixture and enrollment scripts and completed with zero status. Eight package tests and 166 related regression tests passed. Generic-kernel automount and swap warnings and Apache hostname fallback were unrelated to the station checks.

The [supported station targets](https://github.com/WsprryPi/Wsprry-Insights/blob/cb5bc33e6aa77506efdd06208f6d7b5f8cd4c16a/docs/first-station.md) are arm64. The [collector guide](https://github.com/WsprryPi/Wsprry-Insights/blob/cb5bc33e6aa77506efdd06208f6d7b5f8cd4c16a/docs/install-collector.md) specifies a dedicated Ubuntu 24.04 arm64 machine and the [installer](https://github.com/WsprryPi/Wsprry-Insights/blob/cb5bc33e6aa77506efdd06208f6d7b5f8cd4c16a/packaging/install/host.py#L274-L275) refuses colocated packaged roles. No shared collector, PostgreSQL persistence, query, Insights migration, or physical hardware result is claimed.

### Developer builds and holds

✅ 2026-12-15. The [developer workflow](station-package-build.md#install-or-hold-a-developer-build-in-an-isolated-station) passed in disconnected Bookworm and Trixie armhf and arm64 builders and systemd guests. The corrected builder ran against a clean, shallow checkout of `63069370a08d679cf9417539fdcba53b19b4a2b4` and a disposable edited copy with local packaging changes, a tracked README edit, and an untracked fixture. No developer checkout was replaced. Builds used UID 1000, offline pinned dependencies, and incremental object caches for matching inputs. The clean replay used a dpkg build hook to restore cache inputs after cleaning. Edited builds used `-nc` in fresh temporary copies. This is local developer qualification, not the clean CI rebuild.

| Platform | Clean debug → release | Edited debug → release | Full clean / full edited / core edited |
| --- | --- | --- | --- |
| Bookworm armhf | 1797375292020365250 → 1797375451743034754 | 1797375287467941012 → 1797375439240995763 | PASS / PASS / PASS |
| Bookworm arm64 | 1797373719039846883 → 1797373777043309549 | 1797373662755141843 → 1797373872966476052 | PASS / PASS / PASS |
| Trixie armhf | 1797375382526389875 → 1797375559587143138 | 1797375372412725134 → 1797375544215927089 | PASS / PASS / PASS |
| Trixie arm64 | 1797373719088088758 → 1797373773783206714 | 1797373668558957096 → 1797373879478559596 | PASS / PASS / PASS |

The numbers are suffixes of `4.0.0~rc.2.2-1+<suite>.local`. All 16 builds produced the three version-matched packages. Manifest and artifact hashes, source identity, split debug information, GNU debug-link filename and CRC, and immediate dynamic binding passed. Input SHA-256 was `f1cdaa8490b96e721e000c2f8a5983f3f90b767acfd8583eabef9cf12a893617` (clean) and `0b21b53508be69f0e7cf2c6b8cfaf47ec91f8ea91d74dc012c9747bd2af67a27` (edited). Earlier clean pilots were excluded because the empty temporary index and generated changelog made the executable report dirty. After correction the running full-profile API agreed with the manifest on branch, commit, and dirty state for both builds in each full guest.

Each builder ran `python3 -B scripts/tests/station_developer_test.py`. Thirty-two simultaneous allocations with a fixed clock and a subsequent clock rollback produced distinct increasing versions. Real `dpkg --compare-versions` checks put each pair above the base and below revision 2 and the stable release. A forced debian/rules failure published no package and left source hashes, Git status, dpkg status, and holds unchanged. The offline Trixie arm64 regression pass also passed 8 package and 166 related tests.

Twelve disposable guest overlays used a private signed file feed and the actual APT hooks. Each installed debug without adding holds, then upgraded to release with explicit holds. Checks covered exact versions, debug file removal, maintenance, service state, disabled transmission, preexisting OS and application holds, a blocked upgrade, refusal of a downgrade, selective unhold, and refusal after an administrator removed and reapplied a hold. The tool held only core for headless installations and the three application packages for full installations. An intervening dpkg status change conservatively requires manual review.

Debhelper reported too few files for multifile optimization, loader diversions, and an armhf `__aeabi_atexit` symbol warning. The matching versioned symbol was present in libstdc++. An exploratory emulated `ldd -r` crashed under qemu-user. The final checks instead ran each extracted binary with `LD_BIND_NOW=1` and `--export-udp-logging-worker`, then verified installed operation under systemd. Guest swap and automount limitations did not prevent the station tests. No hardware, RF, public feed, installer cutover, or official-version return was exercised.

### Service policy and provisioning

✅ 2026-12-15. Six scenarios passed on each of Bookworm armhf, Bookworm arm64, Trixie armhf, and Trixie arm64 (24 scenarios, 32 guest boots). The [fixture instructions](station-package-build.md#check-station-provisioning-in-systemd-guests) describe the disconnected QEMU guests, real systemd and APT/dpkg, guest-only signing, and synthetic Pi identities. Both userspaces used an arm64 guest kernel. No physical devices, Pi firmware, GPIO, driver activation, or RF were tested.

| Scenario | Evidence required and observed in each cell |
| --- | --- |
| Full live install | The configured listener and Apache proxy responded. The custom site, unrelated reboot notices, and unrelated failed unit survived. Hardware setup completed once without an automatic reboot. |
| Masked daemon | The daemon stayed masked and inactive, web stayed inactive, and maintenance answered. |
| Core only with start denial | A Pi 5 fixture with explicit RP1 opt-out kept the provider inactive and the sound file unchanged. Host policy denied maintenance and the daemon ran without starting it indirectly or waiting on web. |
| Deferred core install | On an enrolled fresh image, installation deferred hardware setup and left the daemon stopped. On boot two an unsafe sound symlink interrupted setup after the I²C edit. Correcting it and starting the unit completed pending work without duplicating directives. Boot three preserved hashes of the completion record, administrator override, and boot configuration. The fixture explicitly started the enabled unit after providing board identity. |
| Refusals and retry | APT refused an incompatible 3.0.0-1 provider fixture. Controller, script, foreign proxy, unsafe enrollment, and busy maintenance fixtures also failed before installation. Protected file, permission, and service snapshots matched. An invalid logging account then interrupted configuration with private transaction state intact and the daemon stopped. Correcting the account and running `dpkg --configure -a` completed installation. |
| Protected upgrade | Denied replacement, unsafe preferences, and a suspended maintenance process each blocked replacement with unchanged service PIDs, policy, and protected hashes. After repair the upgrade preserved a disabled but running daemon, administrator drop-in and settings, and the installed web profile despite stale enrollment. |

The initial denial test exposed an indirect maintenance start through the daemon dependency. The package now guards that path and checks policy before protected replacement. Repeated boots exposed a test race between systemd activation and socket readiness. The final boot runs retry only the unavailable-backend response, with at most 30 attempts. Every successful station observation required transmission off. The masked case required an inactive daemon. Guest kernel automount limitations and the intentionally failed unrelated unit did not constitute station failures.

Inputs were `63069370a08d679cf9417539fdcba53b19b4a2b4` plus local changes, RP1 2.0.1-1, project picotool 2.3.1, and `4.0.0~rc.2.2-1+<suite>.local7b` qualification packages. These repack local6 with updated version relationships, provisioning code, the boot drop-in, and refreshed checksums. The application executable is unchanged. The earlier local7a pilot was excluded because architecture-independent package timestamps differed. The final web and metapackage bytes match within each suite. Repeat affected checks on clean build outputs before Phase 3 closure.

| Suite | Core armhf SHA-256 | Core arm64 SHA-256 | Web SHA-256 | Metapackage SHA-256 |
| --- | --- | --- | --- | --- |
| bookworm | `0ab7e76780e6611960ba957a680e2fc3cb06a82163af1f885c729c8b0d2ea51f` | `cb6fa9ce11712b3a17b72126aa5f3add7a831ac67851f188e2950fdd70f268f2` | `e338a2de48b86cbf18ec2a0bf59ab9f0345e7cbe8529f144fb7c8dffad964cd2` | `15bc6e9ee17cb086e8c21e5083e04c2a7d983306de677c21fedcc0a52de611f7` |
| trixie | `186469e4f3316478ad0dbd013816b1a62846761907a9976caac70c5f2a001afd` | `37c16f9185efc859608b1c3fa355aaae1b3b85c921fa95a34a3222bb96c05ff4` | `14c8af046380868bda658bb2143c124f08ab3e3f792273ed85ca4bd6dee95978` | `cd4a0cbcaaf5a5ec1fbeccf5ea4c19f9bab5ed15325321f0948bbc0666c80ae6` |

Provisioning SHA-256 `c089c0af5b2cc9a0c65cfdc2d1e90db35402c2a5abed83cf5df40880e1faded3`, enrollment SHA-256 `79a74e92e24594e2517eed7336fff25909803da91c826eb5f063d0090c499fad`. The offline Trixie arm64 builder passed 8 package tests and 166 related regressions.

### Identical reinstall and lower-version upgrade

✅ 2026-12-15. Reinstall and upgrade qualification passed on Trixie and Bookworm, arm64 and armhf. Each cell passed eight independent cases (core-only and full, scheduling enabled and disabled, identical reinstall and upgrade) and a ninth full upgrade with an accepted late Stop. The original scheduling failure is resolved.

The candidate packages used the local changes at `4b054f936d7ff6c442dc8f52e6b4156f40a6730f` and version `4.0.0~rc.2.2-1+<suite>.local6`. The real lower packages were the `local5` fresh-install artifacts listed below. The production enrollment helper was supplied separately to each signed file-source fixture (SHA-256 `ddec45886afec267c06fe078dd35a36d9c3642a1691cfc41837b01ad2b56b2f2`). The final candidate SHA-256 values follow.

| Suite | Architecture | Core SHA-256 | Web SHA-256 | Metapackage SHA-256 |
| --- | --- | --- | --- | --- |
| trixie | arm64 | `7dffa4992c9057248520b15588a62b6b23d516c8c722d6b35a520bafa5183b11` | `c85f8d368797f5738984a1a4d54f9faf52bdbfdd958aa00f0d5f648b4215ec1c` | `863bab86aa5ea937f1cbf693acf47aedc187513d1e741c8804fc53af022263df` |
| trixie | armhf | `8da406ef201e32cf97506bc87d8ce3bc5e39bae31aea2af838959d0c5f494ad8` | `c85f8d368797f5738984a1a4d54f9faf52bdbfdd958aa00f0d5f648b4215ec1c` | `863bab86aa5ea937f1cbf693acf47aedc187513d1e741c8804fc53af022263df` |
| bookworm | arm64 | `bc77d5cd54eebc77183de52448aa6a0a420186765ee2b168eafd6ca35ff9f1b9` | `2810e72f5db7f290718d6b2cb09939fc43bfbe1215f0121ecb8b1ec03d118fa2` | `3d2154a0e0fd9c35ba87b806d3b479572f742667eb9ae03bd1f88aaac08a9ed3` |
| bookworm | armhf | `ae7c378c770d07c9e65c5380e88c1c9c2f0ecf3897c17485f5cb678e6b916357` | `2810e72f5db7f290718d6b2cb09939fc43bfbe1215f0121ecb8b1ec03d118fa2` | `3d2154a0e0fd9c35ba87b806d3b479572f742667eb9ae03bd1f88aaac08a9ed3` |

- Each offline QEMU snapshot ran systemd as PID 1 with Raspberry Pi OS userspace, a simulated Pi 4 identity, and no passthrough or external network. The initialized station explicitly selected the simulated backend. To enable scheduling in core-only cases, a transient local browser service submitted the operator action and stopped before APT. No web package, Apache, or PHP was installed on core-only guests.
- Each guest ran `apt-get -y --no-install-recommends -o Acquire::Retries=0 --reinstall install wsprrypi-core` or refreshed the signed source and substituted `--only-upgrade`. Full guests also named `wsprrypi-web wsprrypi`. Checks covered APT counts, dpkg transitions and installed status, exact archive receipts, stable station identity, operator files, enrollment, saved configuration, recurrence, listeners, maintenance, and web readiness and policy where installed.
- All 16 `local6 → local6` reinstalls retained the daemon PID, process identity, scheduling generation, and station records. The helper checks per-package receipts, installed versions, running executable bytes, and loaded libraries. The post-install path checks saved listener settings through the running owner to avoid competing for exclusive database admission.
- All 16 ordinary `local5 → local6` upgrades replaced the running image and preserved active but disabled service policy. Enabled schedules resumed only after complete unpack and configure evidence, startup validation, and a private one-use handback. Disabled schedules stayed off. All eight additional stopped-service cases on arm64 remained stopped.
- In four separate instrumented upgrades, the operator submitted Stop through the production control endpoint after the grant was written and before submission. All four accepted Stops invalidated the grant and scheduling stayed off. Both arm64 builds also refused 14 invalid handbacks each without mutation, then accepted the original valid record. The driver and migration authorizations remain distinct. A Bookworm Pi 4 startup race exposed an unnecessary backend query before checking board applicability. Known pre-RP1 boards now skip that query. Ambiguous board evidence retains normal checks.
- The package and five Python regression suites passed 107 tests. The local transport and managed-main targets passed with a disposable machine ID. After compiler memory pressure, retries used staggered builds. DWZ and shlibdeps warnings included the existing armhf `__aeabi_atexit` diagnostic. All four extracted candidates passed `LD_BIND_NOW=1 /tmp/core/usr/bin/wsprrypi --version`. Temporary scripts and logs are under `/private/tmp/p3resume.e8bljjf2` (`final-results.txt`, `final*` on arm64, `r1*` on armhf). Unrelated guest swap, autofs, time sync, and Apache hostname diagnostics remained outside the station checks.
- This closes only the reinstall and lower-version upgrade row. It does not qualify physical hardware, RF, provider replacement, legacy migration, public enrollment, or the other Phase 3 rows.

#### Earlier scheduling-off baseline

Both rounds passed all 16 combinations of Bookworm and Trixie, armhf and arm64, core-only and full, reinstall and upgrade. Each transaction used an independent offline systemd QEMU snapshot from the fresh-install matrix, with Pi 4 identity, hardware access disabled, and an explicit simulated backend for the initialized station. No device passthrough or physical RF testing occurred.

The baseline candidates were the exact `4.0.0~rc.2.2-1+<suite>.local5` packages recorded below for fresh installation at `4b054f936d7ff6c442dc8f52e6b4156f40a6730f` plus local changes. The synthetic `4.0.0~rc.2.2-1+<suite>.local4` predecessors retained the executable, maintainer scripts, and provisioning logic. Repacking adjusted version metadata, matching dependencies, and checksums. This tests package ordering and provisioning with a lower version, not migration from a historical binary. Predecessor SHA-256 values follow.

| Suite | Architecture | Core SHA-256 | Web SHA-256 | Metapackage SHA-256 |
| --- | --- | --- | --- | --- |
| trixie | arm64 | `637260fdf556c5b830322352db778512304aeac96668cfc316b500a788ff258c` | `1075442c99848a88af632907922ddff25d63305465fa2ac4fa71b4ad7f3326c3` | `53ab971f223fcb4c836d65439cb27a19f499266ed390ba93cdc7e676c5f49e1c` |
| trixie | armhf | `f42492a694958fe2987ab616f4891f889aedf9037b62be00bba22d780e720ae0` | `771f586704596ef3fdfca5b2dfaee7891e35744fa6f95eb344d7dce45543d4f8` | `990084c8b19ad8cae8b3b8533f21deab2de307adcac1c6e2204781bb8e898a35` |
| bookworm | arm64 | `c6b2e2530b3688ed2221eb3e2301b0bc1831938f25ca5c2c499deeb3f9d73de0` | `953c5569c8ee21984f1ebd71ab8e59c699a59f73e3f6e7b09c5096056ed15505` | `39abbf8c63c320d430e254a460bb42e8f2709519e89377141b0dbafc06d639d6` |
| bookworm | armhf | `572f726dd26e0a0d3462da4438d02a237c08573005c928f9e762a89dd90152af` | `0a9783007232913c52cccdf42a8be57acd34d1e34291af2aa553f354a8f01a9a` | `44d46593e0a5f7066b0e6eaa177008190dfa316eb46f235357600b6298a58309` |

- The production enrollment script configured a disposable signed file source. After installing and seeding the station, each guest ran `apt-get -y --no-install-recommends -o Acquire::Retries=0 --reinstall install wsprrypi-core` or refreshed the source and used `--only-upgrade` in place of `--reinstall`. Full guests also named `wsprrypi-web wsprrypi`. APT reported one or three reinstalls or upgrades. Each dpkg log showed `local5 → local5` or `local4 → local5` and installed status for each selected package. At daemon start, the handback record contained matching archive hashes and complete unpack and configure sets.
- Station identity, configuration, managed settings, recurrence, revisions, enrollment, listeners, administrator files, and custom Apache policy survived. The active but disabled daemon restarted and stayed disabled. Maintenance worked headless. Full guests returned ready with the saved locator and one Apache alias. Core guests remained free of PHP, Apache, and web files. Package verification allowed only the deliberately edited policy. No pending handback, reboot request, or failed application unit remained. Four additional Trixie arm64 checks preserved stopped services across both actions and profiles.
- Ten of 16 first-round cases exposed a transient maintenance socket diagnostic during successful startup. The enrollment helper now captures stderr only while waiting for readiness. Nonwaiting admission and terminal failures still report failure. The repeat used helper SHA-256 `f09b271ce9b721c00f20f90c72f94c2974479d5c16e195155f14975420c5d828` and passed without that diagnostic. The package, retry, reboot, application state, reconciliation, and route suites passed 100 checks. Temporary inputs, scripts, and logs are under `/private/tmp/p3up.pfAM8t` (`python3 verify b c`, `stop.*`, `proof.*` and `confirm.*`).
- The baseline exposed a lost enabled schedule on both actions in Trixie arm64 full guests. The corrected results above supersede that failure.

### Fresh station installation matrix

✅ 2026-12-15. Fresh APT installations passed for both profiles in all four cells. Each of the three additional platforms passed twice on independent snapshots. The [earlier Trixie arm64 run](#trixie-arm64-fresh-station-installation) has separate evidence below.

| Raspberry Pi OS userspace | Core only | Full | CPU evidence |
| --- | --- | --- | --- |
| Trixie arm64 | Pass | Pass | Earlier QEMU HVF run |
| Trixie armhf | Pass | Pass | Cortex-A72 system guest plus ARM1176 executable check |
| Bookworm arm64 | Pass | Pass | QEMU HVF |
| Bookworm armhf | Pass | Pass | Cortex-A72 system guest plus ARM1176 executable check |

The three new builds used the same working-tree archive at `4b054f936d7ff6c442dc8f52e6b4156f40a6730f` plus uncommitted changes (SHA-256 `86c78694ca3261b4efa0bb61428145ae690f94e7be92624dcd47918986f6c93d`). Each disposable offline builder ran `DEB_BUILD_OPTIONS=parallel=4 dpkg-buildpackage -nc -us -uc -b` with pinned inputs. Package versions were `4.0.0~rc.2.2-1+<suite>.local5`. The web and metapackage bytes matched across architectures within each suite.

| Suite | Architecture | Core SHA-256 | Web SHA-256 | Metapackage SHA-256 |
| --- | --- | --- | --- | --- |
| trixie | armhf | `5acb5cb3c7c8868e44762def412627fc786093fff6dd9cd978a32b105b388976` | `33dbaa39ccc6ac89d35c33145bfcb0e5e7a8d38e5de8da403f31ac53928567d9` | `a172090f29e1deaf1a9abfa9ae5a423d9c47d9d26f128950d01a9b19a6f2a37a` |
| bookworm | arm64 | `f624a283544c1d3ab2a37c2f4f211122e8a605fb3c56c38aa8d58cd7d3d73c17` | `71793a4b9182bdfbf500bfa09710d330dbf3075753f103c88214136ec7724979` | `0028aa73e4fe2c57a6d456eaa195715e7f48595210efc3a236694cdc679e69d6` |
| bookworm | armhf | `3e7984a949c078945d3166558212aa21d9a9f9f2b65b02f9125960b918419dbf` | `71793a4b9182bdfbf500bfa09710d330dbf3075753f103c88214136ec7724979` | `0028aa73e4fe2c57a6d456eaa195715e7f48595210efc3a236694cdc679e69d6` |

- Every new guest ran systemd as PID 1 with the Debian `6.12.121+deb13-arm64` kernel, a Pi 4 identity fixture, no network adapter, and no hardware passthrough. The checks asserted the suite, dpkg architecture, and userspace bitness. Distribution indexes were refreshed during image preparation after stale Apache URLs returned 404. Each snapshot enrolled a disposable signed local feed with RP1 auto, selected web enabled or disabled, and ran the matching APT installation command below with recommendations disabled.
- Verified exact station and provider versions, project picotool 2.3.1, dependency closure, package integrity, private permissions, Pi role, daemon and maintenance readiness, effective unit and executable paths, logging defaults, exported helper bytes, and USB deployment hashes. No station restart loop, outstanding transaction, reboot request, or active RP1 route was observed. Transmission stayed off. Core omitted the web stack. Full served writable initialization and Setup, passed Apache validation, and matched the regenerated web manifest.
- Ran the installed executable as nobody with eager binding. Both 32-bit guests also ran `runuser -u nobody -- env LD_BIND_NOW=1 /input/qemu-arm-static -cpu arm1176 /usr/bin/wsprrypi --version` and matched the native userspace output. ARM1176 coverage is limited to executable startup. Both binaries passed `scripts.precompiled_binary.inspect`. The armhf binaries used ARMv6/VFPv2 hard-float and `go version -m` confirmed GOARM=6 for the recovery helpers. CGO was disabled in all three. Loader traces confirmed that libstdc++.so.6 resolved the armhf dpkg-shlibdeps warning for `__aeabi_atexit`. DWZ and diversion warnings were nonfatal.
- Separate configured simulated stations passed maintenance backup, encrypted download and upload, restore preview and cancellation, logging status, and support archive checksum checks without HOME. Early armhf trials stopped on explicit capture and validation lock contention. The temporary harness now follows the [recovery regression](../../src/tests/recovery_maintenance_test.py) with at most five attempts. Only a matching failed capture with `capture_busy` permits a new backup. Validation requires a durable closed busy proof for that job and boot without preview or confirmation. No unknown outcome was replayed. Across the twelve accepted runs, two captures and three validations met the busy retry criteria and subsequently passed. Production retry behavior was unchanged.
- Independent review verified the source snapshot, artifact comparisons, per-profile serial markers, zero exits, and shutdown. Temporary logs under `/private/tmp/p3rest.rnc8RA` use `review` and `confirmed` for Bookworm arm64 and `audit1` and `audit2` for armhf. Earlier trials are excluded, including an overlapping Bookworm armhf rerun that reused a temporary log path. Each accepted run has distinct logs and input disks per round. The generic kernel lacked autofs4 and Trixie reported unrelated Pi swap setup failures. Offline chrony and Apache hostname warnings did not prevent station readiness.

This closes the fresh-install row only. Identical reinstall, lower-version upgrade, additional service policies, and other Phase 3 rows remain separate. No physical Pi, RF, restore application, or public repository was exercised.

### Trixie arm64 fresh station installation

✅ 2026-12-15. Both headless and full fresh installations passed twice on independent QEMU disk snapshots with Raspberry Pi OS Lite Trixie arm64 userspace, Debian 6.12.121+deb13-arm64, systemd as PID 1, and a Pi 4 identity fixture. Guests had no external network, hardware passthrough, or transmission. The test used cached distribution dependencies and a disposable signed file repository. Enrollment selected RP1 auto and web disabled for core or enabled for full. Each guest ran a real APT transaction with the package hooks.

The offline unprivileged build used the working tree at `4b054f936d7ff6c442dc8f52e6b4156f40a6730f` including uncommitted changes, pinned build inputs, and a temporary local5 version. SHA-256 values follow.

| Input or artifact | SHA-256 |
| --- | --- |
| `source.tar` | `743fbb13262cccef016e8e058af2f96583ea2809d681157db001a0abadbefc61` |
| `wsprrypi-core_4.0.0~rc.2.2-1+trixie.local5_arm64.deb` | `e52427384cd74755275bdc4c2a0b280e23ae8d298a71dc5954582e44daa9ed19` |
| `wsprrypi-web_4.0.0~rc.2.2-1+trixie.local5_all.deb` | `33dbaa39ccc6ac89d35c33145bfcb0e5e7a8d38e5de8da403f31ac53928567d9` |
| `wsprrypi_4.0.0~rc.2.2-1+trixie.local5_all.deb` | `a172090f29e1deaf1a9abfa9ae5a423d9c47d9d26f128950d01a9b19a6f2a37a` |
| `picotool_2.3.1-1+wsprrypi13u1_arm64.deb` | `b7583a1740bda95a5482665b070614f9769aaed2c41d68535e0dd8deb014ccdb` |
| `rp1-gpclk-dkms_2.0.1-1_all.deb` | `b37a7de3a03251f9e84e2cf17879c4368416eeb998b3bb2816f03597fac67e1f` |

- Fresh handback initially failed with APT exit 100 because deb-systemd-helper refused invocation after dpkg exited. Fresh provisioning now checks masks and uses systemctl enable with separate policy-aware deb-systemd-invoke starts. The regression checks both profiles.
- The daemon and maintenance service were enabled and active with zero restarts. Transmission stayed off. Package verification, dpkg audit, state permissions, helper binary comparisons, and handback cleanup passed. Logging was available and off by default. RP1 reconciliation skipped activation on the Pi 4 fixture. No reboot request or failed application, RP1, or Apache unit remained.
- Core omitted the web payload, Apache, PHP, and web listeners. Full passed Apache configuration validation and served version, Setup, and writable first-run initialization status. The initial configuration endpoint returned 409 until configured.
- In a separate configured-state check after fresh assertions, a seeded station used an explicit simulated backend with fixture-only service overrides. Both profiles created, downloaded, uploaded, validated, and previewed an encrypted backup. The test canceled before restore. Backup was unavailable during first-run initialization. Support collection initially failed without HOME. The corrected collector passed with HOME unset, including archive and checksum checks.
- Both final runs (v11 and v12) returned zero in each guest. The second added private file, executable, and service checks. Four package tests, 60 focused Python tests, and the support collector shell regression passed. Temporary local harness and serial logs are under `/private/tmp/p3arm.Mofp1R`.

```sh
DEB_BUILD_OPTIONS=parallel=5 dpkg-buildpackage -nc -us -uc -b
# In separate enrolled guests
apt-get -y --no-install-recommends -o Acquire::Retries=0 install wsprrypi-core
apt-get -y --no-install-recommends -o Acquire::Retries=0 install wsprrypi
# Offline builder regressions
python3 -B debian/test_package.py
PYTHONPATH=scripts/tests python3 -B -m unittest scripts.tests.apt_retry_test scripts.tests.apt_reboot_test scripts.tests.application_state_install_test scripts.tests.udp_log_control_test scripts.tests.route_application_test scripts.tests.picotool_install_test
bash scripts/tests/collect-support-bundle_test.sh
```

The generic kernel left unrelated Pi swap setup units failed before installation. They were left untouched. Offline chrony lacked an estimate and Apache used its fallback hostname. Build warnings concerned DWZ and dpkg-shlibdeps diversions. This result covers fresh provisioning on this guest only. The additional platform results are recorded above. Upgrades, service policy variants, restore application, Insights coexistence, physical hardware, and RF are outside this result.

### Earlier local3 baseline

⏳ 2026-12-14. WsprryPi `codex/apt-packaging` at `a82a4e61704750088a80ed529fda0908b09b10e5` plus local changes. Builds use disposable Linux containers. See [build and test instructions](station-package-build.md). Local evidence is under `/private/tmp/wspr-p3.oIm8e8Fy`. These candidates are unsigned and unqualified for station installation.

- ARM64 Bookworm and Trixie produced matched metapackage, core, and web packages with `dpkg-buildpackage -b -nc -us -uc` on prebuilt packaged objects. The daemon and logging executable passed the suite loader and library checks. The recovery helper passed ELF identity inspection. The application uses the suite Avahi and SQLite libraries. Debhelper warned about missing DWZ multifile output and package diversions.
- The WsprryPi adapter uses `/usr/bin/wsprrypi`, the vendor unit, and the packaged policy. The script adapter retains its original executable and unit. Reviewed Insights at the pinned station revision `785c2c44009d5d319b094e0f0d92d0a7ab2d76a9` and main `cb5bc33e6aa77506efdd06208f6d7b5f8cd4c16a`. Both consume the same observation socket. No Insights change. Extracted ARM64 packages passed absent, incomplete, and matching receipt fixtures, both service profiles, and foreign override refusal. Both suites passed simulated observation with a dedicated reader and without initialization. These fixtures do not establish forwarding, collector, or installed service coexistence.
- RP1 `main` at `5b830fc5bf8e3ffa80342dabebab0ad3171fa6db` plus local changes passed 313 provider tests and the documentation link check. The local provider and extracted ARM64 packages passed both owner and witness checks using fixture dpkg metadata, including refusal of a second owner or a modified companion. These checks preceded the v2.0.1 publication.
- All 16 APT simulations for full and core-only with and without recommendations across both suites and architectures refused the original local3 combination. All four Raspberry Pi OS index checks found no qualifying picotool. Bookworm offers none and Trixie offers 2.1.1+dfsg-1. The existing minimum is USB-capable 2.3.0 within 2.x. Published RP1 2.0.0-1 assumes the script companion. The December 15 dependency check supersedes this provisional bound.
- Keep open the installed station lifecycle, deferred boot and interruption recovery, service and hardware policies, local APT installation and hold management, clean CI matrix, and live Insights coexistence. No takeover, station changes, publication, or Phase 4 handoff.

- Both armhf suites passed ARMv6 hard-float, library, and recovery helper checks (`GOARM=6`, CGO off). Despite a dpkg-shlibdeps warning for `__aeabi_atexit`, eager binding resolved it in libstdc++ in both suites. Emulated Bookworm `ldd -r` crashed, so the actual executable was checked using `LD_BIND_NOW=1 LD_DEBUG=bindings` and `--version`.
- Earlier ARM64 developer builds (Bookworm debug with separate symbols and Trixie release) passed companion ownership and simulated observation checks. The final adapter regression also verifies that a foreign override cannot prevent opt-out for a verified station or be overwritten. Ambiguous station ownership blocks dispatch. The 126 focused parent tests passed. The browser fixture exercised Insights Setup with disposable peers.

SHA-256 values for `4.0.0~rc.2.2-1+<suite>.local3` under `aarch64-<suite>/` and `armv6-<suite>/` follow. Both architecture-independent packages matched byte for byte within each suite.

| Suite | Core (arm64) | Core (armhf) | Web (all) | Metapackage (all) |
| --- | --- | --- | --- | --- |
| bookworm | `0e8fc54f8b836cecd95b5bd2f1769bedd38a2e586e546c36d633937a64f92447` | `3265a7941554d55dca3a49f0638cdfa9669152a04dc3515043d0775b71eb62bc` | `b3a012dfee56e3b92c4c3a78901983636db32681dac2e2501322bd5c9875b088` | `5dc07777c1e16c657529cefbc05a236fbd69aa0d585e94cf03716ee61d69c5c5` |
| trixie | `c6ea6d8e6532f64d12e767650fd1c479d4d5c6a1c108588dddf4b56064087528` | `1e898a0cd87eeca82ba1a552be7266a0023e3edd181373ce491c737b43b07cc8` | `2882b4bedee11fcb0fff770712def4e67659c85c349a734d5c8f2faf60fae177` | `d0ed560abeca8d2942eb122b4873b0d338bd5d775a6834f6719f05def08a515e` |

### 3a Pico USB support

✅ 2026-12-15. [TODO item 3](../../TODO.md) tracks delivery through APT. The [pinned picotool inventory](../../config/picotool-release.json) identifies separate 2.3.1 binaries for each OS and architecture. Hardware results apply only to the specified executable and host.

| Host and userspace | Executable | Physical USB evidence |
| --- | --- | --- |
| wspr4 · Bookworm armhf · 4 KiB pages | Project 2.3.1 armv6-bookworm | ✅ Hardware matrix passed. Both restorations matched the fresh 4 MiB backup. |
| wspr4 · Bookworm arm64 · 4 KiB pages | Project 2.3.1 aarch64-bookworm | ✅ Hardware matrix passed. Both restorations matched the fresh 4 MiB backup. |
| wspr4 · Trixie Raspbian armhf · 4 KiB pages | Distribution 2.1.1+dfsg-1 and project 2.3.1 armv6-trixie | ✅ Hardware matrix passed independently for both. |
| wspr4 · Trixie arm64 · 4 KiB pages | Project 2.3.1 aarch64-trixie | ✅ Hardware matrix passed. Both restorations matched the fresh 4 MiB backup. |
| wspr5 · Trixie arm64 · 16 KiB pages | Debian 2.1.1+dfsg-1 arm64 and Debian armhf in a private userspace | ✅ Hardware matrix passed for both. Project 2.3.1 served as a reference. The separate Raspbian armhf binary required the wspr4 test because of ELF alignment. |

✅ On 2026-12-15, wspr4 (Pi 4B Rev 1.1, Raspbian 12, armhf) ran the [published armv6 Bookworm archive](https://github.com/WsprryPi/WsprryPi/releases/download/v4.0.0-beta.1/picotool-armv6-bookworm.tar.gz) pinned by WsprryPi `215abfcc`. The executable SHA-256 was `691850a79940cd36e3b8e12ab57e28e87a8bea9870c0605f107536d56f402148`. Both stock validators passed. The WsprryPico `0db1e1b6` installer ran as an ordinary user with an explicit tool path. The harness injected a host error after the actual load and before separate verification. Recovery completed on the first attempt. The RC4 reinstall preserved the saved settings observed on the fresh installation. The separate BOOTSEL test compared all 88 KiB of reserved storage, including a seeded 8 KiB History range and final sector. The Pico 2 W returned to BOOTSEL with its original development image `b5678828f5d4` and all original data. No RF qualification or physical power cut was performed.

✅ On 2026-12-15, wspr4 (Pi 4B Rev 1.1, Debian 12, arm64) ran the [published aarch64 Bookworm archive](https://github.com/WsprryPi/WsprryPi/releases/download/v4.0.0-beta.1/picotool-aarch64-bookworm.tar.gz) pinned by WsprryPi `215abfcc`. The executable SHA-256 was `241177cae7c1a1b2d786e4c7686c25ff2b8041acce8565786bc977c922d372fc`. Both stock validators passed. The unmodified WsprryPico `0db1e1b6` installer ran as an ordinary user with an explicit executable path. The injected host error after load required one successful recovery attempt. Install, upgrade, and erase transactions finished with no recovery pending. Both readbacks matched the pretest backup byte for byte (SHA-256 `c484dc997dbe17059726aa92be5b3e81dbf7dc205a5ba1089c92d4c14762b577`). The board remained in BOOTSEL with development firmware `b5678828f5d4` restored.

✅ On 2026-12-15, wspr4 (Pi 4B Rev 1.1, Raspbian 13, armhf) ran the [published armv6 Trixie archive](https://github.com/WsprryPi/WsprryPi/releases/download/v4.0.0-beta.1/picotool-armv6-trixie.tar.gz) pinned by WsprryPi `215abfcc`. The executable SHA-256 was `2d9c942f6ed5aff3adffcfa70eab9411342cc4989efdf1548ba51a7bba83ef15`. Both stock validators passed. Direct RC3 to RC4 programming preserved all 88 KiB of reserved storage. The unmodified WsprryPico `0db1e1b6` installer ran unprivileged with an explicit tool path and recovered on the first attempt after an injected host error following programming. The RC4 reinstall preserved saved settings. Both erases, the install, and the upgrade completed with no recovery pending. Both full 4 MiB restorations matched the original backup (SHA-256 `c02dfbd743f7484fa314e45c77a7045087eb9f3034a364b192ee2a7d9cb740c9`). The Pico 2 W remained in BOOTSEL with firmware `b5678828f5d4` restored. No physical power cut or RF test was performed.

✅ On 2026-12-15, wspr4 (Pi 4B Rev 1.1, Debian 13, arm64) ran the [published aarch64 Trixie archive](https://github.com/WsprryPi/WsprryPi/releases/download/v4.0.0-beta.1/picotool-aarch64-trixie.tar.gz) pinned by WsprryPi `215abfcc`. The executable SHA-256 was `0ba2c08bc284fc8796888d6431604135af9b03f38d993a00a7186b5f37b23cd5`. Both stock validators passed. Direct RC3 to RC4 programming preserved all 88 KiB of reserved storage. The unmodified WsprryPico `0db1e1b6` installer ran unprivileged with an explicit tool path. Recovery succeeded on the first attempt after an injected host error following programming. Reinstalling RC4 preserved the fresh installation’s saved settings. Install, upgrade, and erase completed with no recovery pending. Both 4 MiB restorations matched the original backup (SHA-256 `20bc84f1423971f136988a73124cf665833867e3948bbe4c0655feefc06ffa3d`). The Pico 2 W remained in BOOTSEL with development firmware `b5678828f5d4` restored. No physical power cut or RF test was performed.

The matrix covers wrong-serial rejection, repeated full backups, erase and blank verification, clean programming, persistent-region and final-sector comparisons, recovery after application-sector damage, selective History erase, controlled host failure after programming, installer recovery, RC4 reinstall, USB reconnection, saved settings comparison, and original flash restoration. Trixie 2.1.1 testing used isolated validator exceptions. Production checks still require USB-capable 2.3 or newer within 2.x.

✅ The [RC3 to RC4 breaking change](https://github.com/WsprryPi/WsprryPico/releases/tag/v1.0.0-rc.4) is documented. The cross-version check used direct programming in BOOTSEL. The installer tests used RC4. No settings-preserving RC3 installer migration is claimed or planned here.

✅ **3a complete, 2026-12-15.** The approved supply for all four targets is the project’s USB-capable 2.3.1 build. The [offline builder](../../scripts/build_picotool_deb.py) packaged each pinned executable without recompilation or stripping. The shared package owns `/usr/bin/picotool`. Core requires `>= 2.3.0` and `<< 3~` through Depends. Distribution 2.1.1 remains comparison evidence only.

| Suite | Architecture | Local candidate | SHA-256 |
| --- | --- | --- | --- |
| bookworm | armhf | `picotool_2.3.1-1+wsprrypi12u1_armhf.deb` | `617cc77bbfa684633277da57ddd3fbbd833dbce9084676d85d30f23bfc3d8a37` |
| bookworm | arm64 | `picotool_2.3.1-1+wsprrypi12u1_arm64.deb` | `8213062ad4bd26ffb8ab971e308dc7657e11a07dcb77386b672737b53cad3074` |
| trixie | armhf | `picotool_2.3.1-1+wsprrypi13u1_armhf.deb` | `d2e86a5a9de0e28f9301af816f43c438e45f46c570f802cbd3ddda70d4cabddd` |
| trixie | arm64 | `picotool_2.3.1-1+wsprrypi13u1_arm64.deb` | `b7583a1740bda95a5482665b070614f9769aaed2c41d68535e0dd8deb014ccdb` |

- The [guest regression](../../scripts/tests/picotool_deb_guest_test.sh) ran in four fresh network-disabled Raspberry Pi OS containers using [these instructions](station-package-build.md#build-and-check-picotool). Repeat builds under different umasks matched byte for byte. Each target passed real APT install, reinstall, upgrade, and purge of picotool for both profile checks without recommendations. Trixie started the upgrade from its native `2.1.1+dfsg-1`. Bookworm used a synthetic `2.2.0-1` package because its index supplied none. The installed executable, runtime data, and licenses matched the pinned inventory. ELF and USB option validation passed.
- APT resolved both full and core-only local3 station candidates with recommendations on and off. A second 16-case simulation updated the local3 control fixture to the current RP1 lower bound and selected the matching picotool and published RP1 `2.0.1-1` in every case. These are dependency simulations. Complete station installation, service behavior, and signed feed publication remain separate.
- Corrupt archives, unmanaged and diverted executables, unsafe file permissions, and an incompatible 3.x version fixture were rejected. A compatible installed package was retained. With a conflicting executable first on PATH, the staged adapter selected `/usr/bin/picotool` in all four guests. The WsprryPico `0db1e1b6` tool validator and empty-device discovery passed. The script installer retains its existing selection policy. No hardware was attached to these guests.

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

The Phase 2A downstream input was `rp1-gpclk-dkms_2.0.0-1_all.deb` from the release pinned at that time. The installer rejects product majors below 2 and requires matching lifecycle, runtime, capability, and UAPI contracts. Automatic selection remains pinned to the exact commit. The station fixture uses an exact package dependency. Neither synthetic neighbor is a distribution candidate. The published compatibility manifest contains no qualified hardware entries. Real WsprryPi package and signed-feed qualification remain deferred.

Two evidence reviews passed, including guest completion markers and reboot counts. The final review repeated both identity checks and matched all seven GitHub asset digests. Local evidence is under `/private/tmp/2a-post.wdLHoWwc` with index `evidence.sha256` (SHA-256 `c6dea6fc01e18f23b28e4803ca72a0eba3c205e1d65e7d6fff02978cbd48a9c9`). Phase 2A is complete. Phase 3 is in progress. See [local qualification](#phase-3-local-package-qualification).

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
- Local evidence is under `/private/tmp/phase2a-independent.S2FJop`. The evidence index `evidence.sha256` has SHA-256 `5608a6712c59ef3bad2fb4e67d0ea5ad7187bc43e0cce5e5d8d6ff960986eaef`. The separate historical recovery copy is under `/private/tmp/rp1-phase2a.OZZ1osvZ/recovery/RP1-GPIO-CLK-DKMS`. No deletion or post-deletion test was performed. Phase 3 is in progress. See [local qualification](#phase-3-local-package-qualification).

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

These are proposed packaging dispositions for the Phase 1 inventory. Migration and repeated attempts require the same identity and ownership evidence. Where evidence is insufficient, preserve the object and report the conflict. Remove retires attributable package payload. Purge additionally retires explicitly approved, attributable configuration. For Phases 3–6 apply [decision 10](raspberry-pi-os-apt-plan.md#local-development-and-lifecycle). Remove and purge preserve operator data. Only a separate confirmed factory reset clears it.

| Paths and owning evidence | Migration and retry | Remove and purge |
| --- | --- | --- |
| /usr/local/bin/wsprrypi or wsprrypi_debug, companion code under /usr/local/lib/wsprrypi, and /var/lib/wsprrypi/application-files.json. The receipt covers its listed members only. [File inventory](../../scripts/install_ownership.py) · [Binary installer](../../scripts/copy_exe.py) | Verify attributable legacy release, owner, regular file, digest, effective command, and destination package manifest. Package under /usr/bin and a package-private library directory. Retain compatible previous executable until recovery finishes. | Retire exact owned payload; retain modified, foreign, or unproven files and outstanding recovery backup. |
| /etc/systemd/system/wsprrypi*.service, drop-ins and masks, target enablement links, and /usr/local/etc/wsprrypi-listeners.json. [Units](../../systemd) · [Installer](../../scripts/install.sh) | Put vendor units in /usr/lib/systemd/system. Compare effective FragmentPath, DropInPaths, ExecStart, enablement, mask and active state. Preserve admin overrides; regenerate only attributable listener/runtime controls. | Retire owned units/drop-ins only. Preserve administrator masks, overrides and unrelated links across remove/purge. |
| /var/lib/wsprrypi/application-state, authority.json, admitted generation's state.sqlite3, WAL/SHM, identity, pairings, credentials, /usr/local/etc/wsprrypi.ini and its .sqlite-migrated backup. [State helper](../../scripts/application_state_install.py) · [Storage contract](sqlite-storage-contract.md) | Preserve root, modes, identity and admission journal; use coherent native capture for committed WAL and companions. One-time INI import resumes from the admitted generation. No default reset or older writer after admission. | Preserve on removal. Retain on purge, including credentials and pairings. |
| /var/lib/wsprrypi-history including incarnation and history-receipts.sqlite3 with sidecars, /etc/wsprry-history, /opt/wsprry-history, and 60-history-observation.conf. [History owner](../../src/history_udp/server.cpp) · [Station provisioning](../../scripts/history_install.py) | Preserve history rows, incarnation, queues, existing forwarding policy, and separately installed station ownership. Use the admitted store owner and installer receipts. | Retain populated data and separately owned station. Retire only attributable app integration. |
| /var/lib/wsprrypi-maintenance, recovery jobs and archives, /run/wsprrypi*, maintenance helper/modules under /usr/local/lib/wsprrypi, web worker state. [Recovery installation](../../scripts/recovery_runtime_install.py) · [Recovery contracts](../../src/application_recovery/README.md) | Keep private permissions and independent maintenance availability including no-web. Verify idle when applicable and preserve unfinished jobs. Ship immutable helpers privately. | Remove packaged helpers. Retain archives and private state; unresolved jobs block teardown. |
| Provider dpkg files, /usr/src/rp1-gpclk-dkms-*, /var/lib/dkms, eligible kernel modules, /var/lib/rp1-gpclk-dkms/provider-installation.json, retained facade, plans, journals, overlays and shared group. Pi startup receipt /var/lib/wsprrypi/rp1-startup-files.json. [Provider lifecycle](../rp1-gpclk-dkms-installation.md) · [Startup owner](../../scripts/install_runtime_reconcile.py) | Provider validates source and native artifacts, actual identity, and opaque digests. Pi owns only its startup inventory. Preserve saved route and opt-out, use owner APIs on retry. | App removal grants no authority to remove independently owned driver or shared group. Provider owns terminal retirement and cleanup. |
| Web assets, /etc/apache2/sites-available and sites-enabled, managed proxy blocks, custom webroots, www-data and systemd-journal membership. [Installer](../../scripts/install.sh) · [Web unit](../../systemd/browser.service) | Ship static assets under package-owned share paths. Preserve existing site and unrelated contents. Correlate active configuration and original managed block/backup before editing. | Retire only attributable integration/assets. Preserve custom sites, memberships, shared packages, and modified copies. |
| /usr/local/lib/picotool, USB helper tree, /etc/udev/rules.d/70-wsprrypico-usb.rules, /usr/lib/tmpfiles.d/wsprrypico-usb.conf, private USB cache/state, dialout membership. [USB deployment](../../scripts/pico_usb_deploy.py) · [Shared tool validation](../../scripts/picotool_install.py) | Validate capability and payload records; reuse shared picotool and preserve private state. Exact package rules may move to vendor-owned locations after conflict checks. | Remove only attributable integration; preserve shared tool, user/group memberships, and foreign rules. |
| /var/lib/wsprrypi/support-bundles, installer log under invoking user's home or custom path, journal, /var/lib/wsprrypi-logging/policy.json and wsprrypi-log executable/service. [Collector](../../scripts/collect-support-bundle.sh) · [Logging owner](../../scripts/udp_log_control.py) | Preserve bundles, logs, queue and policy; install helpers privately. No credential or archive content in diagnostics. | Remove helper payload. Preserve bundles through purge. At factory reset delete only managed bundles outside the shared backup tree. Retain exports, backups, custom logs, and shared journal. |
| /boot/firmware/config.txt or selected boot config, /etc/modprobe.d/alsa-blacklist.conf, I²C and sound settings; provider route configuration is separate. [Installer](../../scripts/install.sh) | Preserve unrelated directives; attribute managed lines and retain existing reboot notice. No inferred permission to reboot or activate a route. | Shared boot/host configuration survives. Remove only proven owned changes if the disposition expressly allows it. |

**Executable path contract.** Historical provider v1.1.2 calls the trusted application companion at /usr/local/lib/wsprrypi/route_application.py. The Pi-owned companion verifies the trusted executable, effective systemd path and argv, state root, and idle/maintenance capabilities. Its current checks name /usr/local/bin/wsprrypi literally. History integration and recovery also contain absolute executable checks. For the proposed packaged layout, bind each allowed absolute path and companion to its actual owner and verified release, keep strict argv checks, and compare shell resolution and effective unit command. If both paths exist, retire only an attributable predecessor after the guard has custody. A shadowing or modified binary, foreign unit or ambiguous service command requires preservation and refusal. The provider and application owners must agree the companion path or transition contract before changing it. [Provider caller](https://github.com/WsprryPi/RP1-GPCLK-DKMS/blob/cc53e2024ccf186ff158b296817f6dad7f30bf76/scripts/runtime_application.py) · [Pi companion](../../scripts/route_application.py) · [Recovery executable selection](../../src/application_recovery/paths.cpp)

**Maintenance and non-Pi boundary.** The inspected Maintenance UI action opens the release URL; it does not transact with dpkg. The installed recovery worker owns maintenance jobs. The separate checkout helper scripts/update_local.sh runs make install and copies UI assets, so that path and script install/uninstall must recognize package ownership before Phase 4 migration. Historical copies need independent treatment. The controller-only installer dispatch and /var/lib/wsprrypi-controller-install check precede Pi provisioning. Keep all non-Pi setup, update, and recovery scripts. [UI action](../../WsprryPi-UI/data/site.js) · [Checkout updater](../../scripts/update_local.sh) · [Installer](../../scripts/install.sh)

## Unattended station choices

For station enrollment, capture initial web and provider choices before exposing the feed. Apply [decision 5](raspberry-pi-os-apt-plan.md#package-layout-and-provisioning) after installation. Shared repository-only enrollment must not invent station preferences. The following table describes provisioning obligations for the eventual package. Subsequent operations reread that configuration with confinement and integrity checks; package reinstalls do not overwrite it. Preserve existing effective choices unless explicitly changed. Missing evidence on an established station requires a specific resolution. Phase 1 has not introduced a live configuration key or changed a default.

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
