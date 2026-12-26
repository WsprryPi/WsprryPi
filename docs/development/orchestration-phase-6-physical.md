# Phase 6 installer qualification on wspr5a

> **Mandatory Codex instructions for both repositories. Copy this entire block into every implementation plan, phase handoff, and Codex prompt for this work.**
>
> **Ruthlessly simplify. Remove complexity. Do not move it around. Apply deterministic behavior by force, not finesse.** Set the required state directly. Give each operation one owner and one path. Delete superseded code in the same change. Do not hide it in another script, module, package, service, or repository. Name what disappears and count the net change across both repositories. A smaller wrapper around the same machinery fails this requirement.
>
> **Keep releases independent in every phase.** Apply TODO item 2 wherever this work touches a dependency. Allow Insights, RP1-GPCLK-DKMS, WsprryPico, picotool, and other components to release and upgrade without a WsprryPi release while interfaces remain compatible. Remove redundant version pins, release manifests, and coordinated release requirements as encountered. Keep or add a constraint only to prevent a demonstrable incompatibility or ensure artifact integrity. State the specific reason for each. Do not build a replacement dependency management system. The publication order in section 8 applies only to the initial transition.

**Passed on 2026-12-26.** The following procedure qualified the unpublished installer on one Trixie ARM64 station. The [Phase 6 record](orchestration-simplification.md#6-replace-installsh-outright) covers the disconnected Debian matrix. Keep historical RC.2.7 and RP1 replacement confined to disposable guests. This test uses the existing standalone RP1 installation throughout.

## P6-A — Verify the baseline before writing

Require confirmation of local recovery, protected original disk, disconnected transmitter and GPIO loads, isolated Pico, disabled automatic transmission, and inbound access restricted to the qualification host. Begin with read-only SSH. Match Pi 5 serial `3cdb9ef74307beba`, sole disposable SD CID `ad4c534d5353443020000001db019300`, root and boot partitions mmcblk0p2 and mmcblk0p1, Trixie arm64, and kernel `6.18.65+rpt-rpi-2712`.

Match installed RP1 `9d1c4fb` (3.0.0-1) and the SHA-256 of each resident GNU build ID note against the accepted clock (`916f7bf6ce721893ed55cd9902fbde22848794c18fe1164683e9d609febec111`) and controller (`881054fe7251fec5a5deeea9398e6ca8ca9443e05e0927755392d7501cc9f7df`). Require immutable `output_inhibit=1` (Y, 0444), neutral route, zero flags and error, no overlay, no pending reboot, and absent `/dev/rp1-gpclk`. Record boot ID, pair, session, and generation. Recheck before and after each transaction. Monitor voltage and journals throughout. Require zero throttling history, voltage alarm, and failed units.

Capture private before-state and a change ledger off-host. Include packages, selections, holds, APT marks and sources, DKMS, services, timers, listeners, accounts, boot files, reboot notices, Apache, PHP, and every path inspected or retired by provision.py. Require clean dpkg, adequate space, no package activity, and no station installation, retained data, port conflict, or pre-existing fixture path. Preserve contents, links, ownership, and permissions of any shared files that can change. Verify recovery inputs before writing.

Check the measured baseline against the [Phase 5 restoration](orchestration-phase-5-physical.md#outcome-and-evidence). Require no existing station keyring package, source, admission hooks, log account, installation override, policy-rc.d, or controller ownership. Inspect package-manager configuration, pending jobs, existing port users, and all intended temporary paths. Record previous timer deadlines and wait for a quiet package manager. Resolve any discrepancy before proceeding. Do not reuse an old boot ID as proof of the current session.

## P6-B — Bind inputs and isolate package operations

Verify all 396 entries in `~/Release-Evidence/WsprryPi/orchestration-phase6-e5ece4d8/inventory.sha256` against the [recorded digest](orchestration-simplification.md#6-replace-installsh-outright). Use only `final/aarch64-trixie/input` for package and installer inputs. Its `sums` SHA-256 is `09fc72c428f67ccabf42ce5d8c1e19e24df50f007f30464bc98c2a5d49e6d520`. Match these files with the checkout and verify again after transfer.

| Input | SHA-256 |
| --- | --- |
| scripts/install.sh | `7d87e6bf18edcb23c0a3b18c853477ce8558bf2d5cbfb968fff1a167696b34cb` |
| scripts/station_bootstrap.py | `25a7172f4b1fabce2247bf30e57c09aac9f969cb120530472ce8bca5b813f35d` |
| Initial archive keyring package | `ed3c3d2b304ff90f3a0d2cdfbda5b731229273be95282846d36671c933be8fec` |

Sign separate local indexes for `4.0.0~rc.2.8-1` and synthetic revision `-2` on the qualification host. Keep the signing secret there. Transfer only verified payloads, public verification material, reviewed passive fixtures, and test tooling. Never copy a guest disk, guest harness, or enabled guest INI to the Pi. Use private root-owned staging, a read-only feed accessible to _apt, and isolated APT configuration, lists, and caches for every invocation. Inspect the effective source list and candidate origins. Reject any other source or version. These identities constrain this test alone.

Temporarily suppress automatic APT and EEPROM work where necessary. Keep it suppressed until the bootstrap-written source has been removed. Supply the exact companion and keyring from local files through a private command-scoped curl fixture accepting only their expected URLs. Use the verified shell bytes on stdin for streamed cases. Retain both installer checksum checks and APT signature verification. No public network, global curl replacement, unsigned source, or production feed transaction. Inspect the generated production source as data only.

Simulate and compare each transaction with the expected package set before running it. Permit only the keyring, station core, web, and metapackage, and verified missing packages from the 22 dependency archives. Record the exact installed, automatic, manual, and held sets. No unrelated upgrades, removals, or recommendations. Keep an inventoried dependency baseline between trials. Apply temporary service-start policy before installation. Verify Apache configuration and permit only test Apache and the required station units. Preserve unrelated settings.

Before any station start, clear its boot-provisioning pre-start with a runtime drop-in, set `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1`, and require the effective command `/usr/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state --backend simulated`. Check the unit fragment, policy, environment, and command before allowing starts, then verify the live executable and arguments. Refuse any boot, module-policy, or reboot-marker change.

## P6-C — Run three independent trials

Start each trial with no station packages, enrollment, retained station state, or previous fixtures. Before the first install reject a historical release pin and a mismatched companion, verifying unchanged ownership and no temporary bootstrap directory.

1. **Core.** Stream `--repository-only --channel stable`. Require only the verified keyring and scoped main source, with no station executable. Reject a conflicting testing request without changing either. Run the local installer with `--core-only --no-rp1`. Require only core, no web package, and refusal of `--full`.
2. **Full.** Stream `--full --channel development`. Require main, testing, and development components, all three station packages, and a passive loopback version response. Reject `--core-only` without changes.
3. **Direct conversion.** Seed only recorded project paths with a disabled v2.2.1 configuration, a distinct stale v1 file, a shared sentinel, and an inert sleep service. Verify transmission off, startup disabled, and no real historical executable before placement. Stream `--no-rp1` with the default profile. Require the testing subscription, retired sleep process, selected INI removed, stale file and sentinel intact, and saved AA0NT, 1.25 PPM, ports 32415 and 32416, Transmit off, and Never startup.

On each fresh profile temporarily hold core, rerun without options, require an APT-managed no-op, and restore the exact prior selection. Check dpkg status before and after. Rerun conversion without reimport. In every trial use ordinary APT for one exact reinstall and one revision-only upgrade. At initial configuration, reinstall, and upgrade verify versions, package integrity, service state, SQLite authority, idle observation, unchanged enrollment, neutral RP1, and power. Require nine successful observations in total. Check web only on full profiles. Never request a route.

After each trial stop test services, remove and purge only the station packages, verify SQLite retention, and remove only recorded synthetic state, accounts, fixtures, overrides, and generated Apache changes. Match the generated source and keyring before removing that source and purging the test keyring. Recheck package marks, services, paths, power, and the independent driver against the dependency baseline before continuing.

## P6-D — Restore and decide

Stop testing on identity drift, power or inhibition failure, unexpected packages, ownership conflicts, failed units, unexplained changes, or recovery uncertainty. If safe, restore changed selections and finish only the known interrupted test transaction before attributable cleanup. Preserve evidence first. If identity, power, or recovery is uncertain, stop writing and involve the local operator.

Simulate and purge only added dependencies. Remove test feeds, caches, keys, temporary policies, overrides, and staging. Restore original shared files and service, timer, APT, and EEPROM settings. No blanket autoremove. Require clean dpkg, zero failed units, unchanged storage and boot identity, continuous output inhibition, unchanged neutral pair, original package selections and marks, accounts, listeners, services, and no test residue. Compare the full ledger with P6-A. Report expected journal, package history, and timer deadline advances separately. Any missed check or unexplained difference blocks acceptance.

## Outcome and evidence

On kernel `6.18.65+rpt-rpi-2712` with standalone RP1 `9d1c4fb`, the stable core, development full, and testing v2 conversion trials each passed installation, exact reinstall, and upgrade from `4.0.0~rc.2.8-1` to `-2`. Signed local indexes and a command-scoped transport fixture exercised local and streamed inputs. Public delivery was outside scope. Historical pins, checksum mismatches, and conflicting options failed as expected. Package holds survived.

All nine idle checks preserved each trial’s SQLite authority, disabled transmission, and Never schedule. Fresh trials retained the protected configuration hold. Conversion preserved AA0NT, 1.25 PPM, and ports 32415 and 32416 without that hold. The full station answered on loopback. The simulated backend ran with hardware access disabled. All 71 trial observations preserved the neutral pair, session, generation, and read-only output inhibition. All 194 power samples were unthrottled at 4.81462–4.92048 V.

A monitor variable collision interrupted a simulation before package changes. Cleanup encountered an already absent optional pairing directory. Both harness checks were corrected without repeating installation. Apache hostname warnings, transient socket readiness, and nonempty directory notices left no outstanding service or cleanup failure.

Cleanup removed all 22 added dependencies. Comparison matched 649 dpkg selections, 12,863 inventory entries, 41 active services, and two SSH listeners. Timer settings were restored and EEPROM settings remained unchanged. Login, journal, and package history advanced, as did scheduled timer deadlines. Boot identity was unchanged with no failed units or new journal errors.

The private directory `~/Release-Evidence/WsprryPi/orchestration-phase6-physical-QdGgcf` contains 56 inventoried files. The SHA-256 of `evidence.sha256` is `865c74137bb0f4852c7349728398d8207d4ad3aedac95003c46d3e7d89e11940`.
