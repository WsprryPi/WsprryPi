# Orchestration Simplification

> **Mandatory Codex instructions for both repositories. Copy this entire block into every implementation plan, phase handoff, and Codex prompt for this work.**
>
> **Ruthlessly simplify. Remove complexity. Do not move it around. Apply deterministic behavior by force, not finesse.** Set the required state directly. Give each operation one owner and one path. Delete superseded code in the same change. Do not hide it in another script, module, package, service, or repository. Name what disappears and count the net change across both repositories. A smaller wrapper around the same machinery fails this requirement.
>
> **Keep releases independent in every phase.** Apply TODO item 2 wherever this work touches a dependency. Allow Insights, RP1-GPCLK-DKMS, WsprryPico, picotool, and other components to release and upgrade without a WsprryPi release while interfaces remain compatible. Remove redundant version pins, release manifests, and coordinated release requirements as encountered. Keep or add a constraint only to prevent a demonstrable incompatibility or ensure artifact integrity. State the specific reason for each. Do not build a replacement dependency management system. The publication order in section 8 applies only to the initial transition.

Approved direction for [WsprryPi](https://github.com/WsprryPi/WsprryPi) and [RP1-GPCLK-DKMS](https://github.com/WsprryPi/RP1-GPCLK-DKMS). Direct action stays within project-owned files and services. Preserve hardware interlocks, package authentication, and unrelated system configuration.

Status: ▧ not started · ⏳ in progress · ✅ complete.

| Status | Phase | Repository |
| --- | --- | --- |
| ✅ | 1. Make RP1 independent | RP1-GPCLK-DKMS |
| ✅ | 2. Activate driver upgrades at reboot | RP1-GPCLK-DKMS |
| ✅ | 3. Reduce WsprryPi to an optional RP1 client | WsprryPi |
| ✅ | 4. Return package management to Debian | WsprryPi |
| ✅ | 5. Convert legacy installations directly | WsprryPi |
| ✅ | 6. Replace install.sh outright | WsprryPi |
| ✅ | 7. Delete the leftovers | RP1-GPCLK-DKMS, WsprryPi |
| ▧ | 8. One-time release order for the transition | RP1-GPCLK-DKMS (driver), WsprryPi (packages, installer, redirects, and release notes), WsprryPi-Docs (handbook) |

## 1. Make RP1 independent

Remove station discovery, service control, transmission-inhibition witnesses, application database access, ownership handoffs, and WsprryPi-specific controller overrides from the driver. Remove the corresponding paths in `provider_lifecycle.py`, `runtime_controller_admin.py`, `runtime_application.py`, `runtime_layout.py`, and `apt_first_install.py`. Keep the device interface, exclusive access, route control, safe shutdown, and cleanup on client exit. Preserve identifiers required by the existing ABI.

## 2. Activate driver upgrades at reboot

Ship the complete runtime in Debian packages. Let DKMS build and install both modules on disk. Remove install-time GitHub downloads and live module replacement. Leave the running pair alone until reboot. Report when a reboot is required. If the running interface is incompatible, reject new output requests and allow shutdown. Confirm that the packaged modules and boot configuration take effect together before claiming reboot activation works.

Handle the existing managed package once. Its installed `prerm` runs the old preflight before replacement. Stop the old client, release the route, and retire the managed runtime using the installed release's supported procedure, including a reboot if required. Replacing the incoming scripts alone cannot bypass that check. Skip this step when RP1 is absent. Keep this transition out of ordinary upgrades.

**Phase 2 accepted with a limitation on 2026-12-26.** RP1-GPCLK-DKMS `9d1c4fb538dfa765295dda371c694178d7a1a5ff` passed offline and native ARM64 lifecycle checks. On wspr5a, separate GPIO4 and GPIO20 upgrades from the synthetic standalone predecessor preserved the running pair and route through upgrade and exact reinstall. Each reboot activated the new pair in neutral state. ARM64 and armhf passive checks passed with output inhibited.

The native matrix covered 25 scenarios and 69 distinct obligations. Physical checks used a Raspberry Pi 5 running `6.18.65+rpt-rpi-2712` with `output_inhibit=1`. These SHA-256 values identify the tested archives only.

| Debian package | SHA-256 |
| --- | --- |
| `rp1-gpclk-dkms_2.0.0~0-1_all.deb` | `655c3def388f45ddc638fc8af37280dac3cdaf0698513b044b57f404ce4fe804` |
| `rp1-gpclk-dkms_3.0.0-1_all.deb` | `00f49ff34da97e3a8bab6b8b9121a4272ac0a2984800e63b08beeb6493a88e3d` |

**Historical station limitation.** On a disposable RC.2.7 revision 7 installation with managed RP1 `2.0.6-1`, `wsprrypi-rp1-reconcile.service` failed after installation when `--route-maintenance` exited 2. Transmission was disabled and both pins were unclaimed. WsprryPi `b01a30f1` retains the same fallback from unavailable live observation to exclusive maintenance. Offline replay reproduced the failure path in both versions. The original diagnostic did not establish why maintenance refused access.

Qualification stopped at that failure. During cleanup the station owner retired the runtime and removed the station packages before the retained client removed the provider. The standalone baseline was restored and verified after boot. The outgoing guard refusal was exercised offline. Acceptance excludes a healthy end-to-end managed station run, independent proof of every no-restart checkpoint, and RF qualification.

Phase 3 removed the station reconciliation path. Release readiness, signing, and publication remain separate decisions.

## 3. Reduce WsprryPi to an optional RP1 client

Only request the saved GPIO4 or GPIO20 route when RP1 is selected. If unavailable, keep transmission off and the interface usable. On a route change, stop output, release the old route, request the new one, and save only on success. Remove `runtime_reconcile.py`, `install_runtime_reconcile.py`, provider installation helpers, and cross-project route orchestration as the client takes over. Other backends require no RP1 package or checks.

**Phase 3 accepted on 2026-12-26.** The station uses the independent driver command and ordinary settings writer. The reconciliation service, drop-in, runtime and installation scripts, provider installer, route helper, and duplicate ownership checks were removed. WsprryPi and RP1 can upgrade independently. The checkpoint removes a net 16,397 lines across both repositories, all in WsprryPi.

The final ARM64 Trixie matrix passed live installation, masking, denied service start, upgrade before Setup, configure retry, and deferred initialization across eight disposable guest boots. An inert driver package tested independent installation, upgrade, and station removal. Apache preserved configuration revisions with gzip requested. The subsequent offline audit corrected the redirect checker to require driver receipts only for driver downloads. That correction and its tests did not change the station packages.

On wspr5a with kernel `6.18.65+rpt-rpi-2712`, RP1 `9d1c4fb`, and immutable `output_inhibit=1`, P3-A through P3-G passed. Initial Setup selected GPIO20. Switching to GPIO4 succeeded, an idle lease blocked the return to GPIO20 without changing saved settings, and retry succeeded after release. Denied driver access left Setup usable and preserved GPIO20. Restart restored the route. Exact station reinstall preserved the route, generation, and revision. The initial storage hold did not recur after Setup. No clocks, DMA, or RF were exercised.

Cleanup restored neutral RP1, zero failed units, all 12,863 captured inventory entries, package selections, unit files, and listeners. Controller generation advanced from 4 to 12. The journal retained 14 additional error-level entries covering LED links, ALSA rules, initial storage hold, inhibition, and deliberate access denial.

The following SHA-256 values identify the tested inputs and evidence for this checkpoint only. The source digest covers the binary full-index working diff against `927a484da021621966345c13c1dd4f623619d3b0` before the offline audit and acceptance edits.

| Qualification item | SHA-256 |
| --- | --- |
| WsprryPi source diff | `ae729b084b9a9e2dbf263c9a393b519446e9be5da045263ad7e57c6fb74deb1a` |
| wsprrypi-core 4.0.0~rc.2.4-1 arm64 | `f7cbc79c1a06d533f68f9791114feb201e7ef4a7013a9c77d993366af8945cb3` |
| wsprrypi-web 4.0.0~rc.2.4-1 all | `3d5d31b4f518fc89f928b4c2f8334ded0e8249e4541c2d7c17e7f238cefc19a8` |
| wsprrypi 4.0.0~rc.2.4-1 all | `e840429d1624ec87ef1affca604a2052416521529ca5e38d0ad552bea606caf2` |
| Private qualification inventory, 159 files | `a7c7d4d6bc4e6783129f9322ab02eab3f0f0bad34404a0cc6cf5af0116d7b04b` |

## 4. Return package management to Debian

**Accepted on 2026-12-26.** APT authenticates the scoped `Signed-By` source and resolves dependencies and administrator holds. dpkg and `dh_installsystemd` own installation and service actions. Both global admission hooks, the enrollment helper, transaction receipts, and custom service handback are retired. The three station packages match because they share files and provisioning behavior. Insights and RP1 upgrade independently. The picotool CLI constraint protects the supported command interface.

**Guest qualification passed on 2026-12-26.** The final disconnected QEMU matrix passed 32 scenarios across 40 boots. Bookworm and Trixie each passed nine scenarios on ARM64 and seven on ARMhf. All four exercised signed APT installation, RC.2.7 revision 7 hook retirement, exact reinstall, revision upgrade, holds, service recovery, profile changes, removal, and standalone operation without Insights. Both ARM64 suites also preserved installed Insights with forwarding enabled and disabled. ARMhf used 32-bit userspace on an emulated ARM64 kernel. Debian `4.0.0~rc.2.8-1` is unreleased and `-2` is a test fixture only.

**Physical qualification passed on wspr5a.** P4-A through P4-D exercised a signed local installation with 22 dependencies, exact reinstall, three-package upgrade, full to headless and back, purge, and restoration on Trixie ARM64 with kernel `6.18.65+rpt-rpi-2712`. The saved settings and revision survived. The unconfigured station stayed in startup hold. All 27 observations of RP1 `9d1c4fb` showed the same resident pair and session, generation 12, no route, and immutable `output_inhibit=1`. There was no reboot, GPIO operation, DMA, or RF test.

Restoration matched 1,614 package, mark, and unit records, 12,863 inventory records, two TCP listeners, and four UDP sockets. No new error-level journal entries or failed units remained. Logs grew and randomized timer deadlines shifted. Timer settings and last triggers were unchanged. One Bookworm ARMhf guest logged a GPIO udev error during shutdown after the test passed. The guest matrix qualifies package behavior only.

Private evidence set `orchestration-phase4-417a67e74b17` contains the raw logs, signed indexes, inputs, and independent checks. SHA-256 identifies each inventory.

| Inventory | Entries | SHA-256 |
| --- | ---: | --- |
| Guest matrix | 158 | `417a67e74b171ee06fa002a23b20c5c6d02c2b7ff051c39a76960ed4d16b2a73` |
| Physical qualification | 47 | `6fe2c8c05ebe5f7fc7e4e05f970e700b9ab4acf2dfa56a19accce0c4f95f5bc3` |
| Physical package inputs | 28 | `edc8828c0d87286f7cbfe9e92fbc94130c0cf4c884b2468fb181bbfdabfb0334` |

Existing hook users run the updated bootstrap once before ordinary APT upgrades. APT reads its hooks before dpkg can replace the old scripts. The bootstrap downloads the packages before detaching verified hooks and retains the helper until no installed station maintainer script calls it.

## 5. Convert legacy installations directly

Use one path for v1 through v4 script installations, including RC.2.2. No intermediate release, backup, recovery journal, or migration test framework. Use APT for existing package-managed installations. Determine the configuration from the actual files, including v4 INI installations.

1. Stop transmission and disable the legacy services. Set `Transmit` to false in the active legacy INI before import.
2. Use the existing valid SQLite application state under `/var/lib/wsprrypi/application-state/` first. Stop with a clear error if the existing database is unreadable or invalid. Otherwise, when no database exists, prefer `/usr/local/etc/wsprrypi.ini`, then `/usr/local/etc/wspr.ini`, then defaults.
3. Merge recognized INI values into current defaults. Strip inline semicolon comments. Force `Transmit = False` and `Enable on Boot = Never` for legacy conversion. Leave re-enabling to the operator. Preserve settings on ordinary APT upgrades.
4. Remove backup creation from `scripts/application_state_install.py` and `src/application_storage/state_migration.cpp`, including `.sqlite-migrated` copies. Delete the imported INI only after the new configuration is saved.
5. Remove obsolete project binaries (`wspr`, `wsprrypi`, and debug variants), shutdown and watch scripts and units (including underscore variants), legacy web directories under `/var/www/html/`, the project Apache site, logs, and logrotate entries. Leave shared web infrastructure and package-owned files alone.

**Accepted on 2026-12-26.** The first core configuration uses the existing importer and settings writer. Ordinary upgrades and exact reinstalls skip conversion. Disconnected QEMU guests running Bookworm and Trixie on ARM64 and ARMhf passed all 20 cases and 68 settings and idle checks. Each platform converted v1.2.3, v2.2.1, v3.2.1, v4.0.0-rc.2.2, and candidate-written SQLite fixtures with an inert legacy service and simulated output. Each case included exact reinstall, a revision-only upgrade from `4.0.0~rc.2.8-1` to a synthetic `-2`, and purge. Each platform refused missing established state during reinstall and invalid SQLite authority during direct provisioning, then recovered without importing a stale INI.

**Physical qualification passed on wspr5a.** [P5-A through P5-D](orchestration-phase-5-physical.md) covered all five conversions and 17 state checks on the existing Trixie ARM64 card. The station returned to its standalone RP1 baseline. The pass covers passive integration with simulated output and an inert legacy service. It excludes historical executables, arbitrary historical database schemas, and RF output.

**Final review.** A failed replacement must leave the public v1 source subject to the same restrictions on retry. Only the newly published file receives private permissions. Cleanup refuses mounts at or below retired directories before stopping services or changing state. The physical run preceded these guards. The corrected guest packages reuse the tested binaries and replace only the provisioning script and its package checksum. The original ARMhf dependency scan warned about `__aeabi_atexit`. Both suites exported the required version and passed relocation and immediate binding checks.

Private evidence lives under `~/Release-Evidence/WsprryPi/`. SHA-256 identifies each inventory.

| Evidence directory | Entries | SHA-256 |
| --- | ---: | --- |
| `orchestration-phase5-757725a1` | 220 | `757725a12b3eef90de172ed0f9168a034d6621ef1896956a18292adec6e334fe` |
| `orchestration-phase5-physical-rgzBTv` | 50 | `5469a18e70f945f5e885560f58bd4096f4cc36ed334732778a1935bca0ed6d66` |
| `orchestration-phase5-final-185150c1` | 65 | `185150c1eddccaf0266b549709128589e3b4ce99ac73dbad6f2a6b7903bf5ab8` |

The final 20 guest runs repeated all 68 settings and idle checks. The last inventory contains the replacement core archives and logs. Use the first inventory for unchanged package inputs. The physical evidence review independently checked all 17 observations and rejected 30 contradictory variants. The checkpoint removes source and companion backup copies, the backup naming helper, and the separate conversion prerequisite. The direct importer, ownership checks, and retirement rules add a net 122 production lines in WsprryPi. RP1 is unchanged. No new cross-project release constraint was added.


### Legacy INI mapping

| Legacy setting | Destination |
| --- | --- |
| Call Sign, Grid Square, TX Power, Frequency | WSPR equivalents |
| Transmit Pin, Power Level | GPIO equivalents |
| Extended PPM | Calibration PPM and, when automatic correction is off, GPIO Manual PPM |
| Self Cal or Use NTP | GPIO Use System Clock Frequency Estimate |
| Offset | WSPR Use Random Offset |
| LED Pin, Use LED, Web Port, Socket Port, Use Shutdown, Shutdown Button | Operation equivalents |

## 6. Replace install.sh outright

Keep the public `scripts/install.sh` URL. Dispatch controller installs for Linux and macOS, keep native builds separate, and support full, core-only, no-RP1, repository-only, and channel choices. Reject obsolete historical pins clearly. Invoke the direct conversion path only when needed, then use APT. Delete the old installer. Aim for 350–700 lines across general installation code combined, counting helpers wherever they live. Exclude actual application and driver functionality.

**Accepted on 2026-12-26.** The installer retains the public URL and gives station enrollment to one verified Python entry point. Debian owns installation and script conversion. Linux and macOS controllers use their existing local entry points. Native builds run separately without root privileges. The old ownership classifier, direct binary installation, swap management, support collector installer, Pico USB runtime installer, and their obsolete installer tests are gone. RP1 remains separate in every profile. The companion and initial keyring digests protect bootstrap integrity. The station floor excludes packages requiring the retired admission hooks, and the downloaded candidate stays fixed through that transaction only.

General dispatch and enrollment total 310 lines (105 shell and 205 Python). Including the separate 158-line native builder and counting deleted helpers, the production change is 10,812 to 468 lines, down 10,344. Including unchanged platform controllers (1,072), Debian staging and provisioning (520), and application state and history helpers (680) expands that boundary to 2,740 lines. No implementation moved into those owners. Across both repositories including tests and documentation, WsprryPi removes 14,399 lines net and RP1 changes by zero.

Offline checks cover local and streamed dispatch, rejected historical pins, profile and channel conflicts, enrollment integrity, package requests, unprivileged build dispatch, and controller selection. Network-disabled Linux containers exercised fixture keyrings and recorded APT requests. A separate real APT run used inert local packages and empty hook fixtures to verify core and full installs, profile refusal, held transition refusal, hook retirement, and reruns after metapackage removal. Regression tests also cover incomplete dependency sets, dpkg error flags, pending removal, and package or hook changes during download. ShellCheck and focused Python, CI graph, package, and proxy tests passed.

**Debian lifecycle passed on 2026-12-26.** Sixteen disconnected systemd guests covered Bookworm and Trixie on ARM64 and ARMhf. ARMhf ran 32-bit userspace on an emulated ARM64 kernel. Each platform exercised fresh core, fresh full, direct v2 conversion, and historical RC.2.7 revision 7 retirement. The first three used the exact local or streamed installer, a local transport fixture, the verified bootstrap keyring, signed local indexes, and unchanged Phase 5 packages. They covered exact reinstall, synthetic revision upgrade, and purge. Historical tests called the current Python bootstrap with guest repository and key paths. They verified four pre-retirement refusals, preserved administrator settings and the independently held driver, then exercised reinstall, web removal, and purge. All 48 idle checks passed. Independent review rejected 144 altered histories.

The historical harness no longer supplies a stray argument to the parser. The fresh-install harness verifies hold state through dpkg directly. The historical harness intentionally fails an unrelated unit and corrupts one repository signature. It also logs package scanner and Apache hostname warnings. After purge all 16 disks lacked station packages and admission hooks. Only the historical cases retained the administrator fixture and two RC.2.7 Python cache files under the old helper directory. Neither helper source remained. No live repository delivery, native 32-bit kernel, or RF claim is made.

Private evidence under `~/Release-Evidence/WsprryPi/orchestration-phase6-e5ece4d8` contains 396 entries. The inventory SHA-256 is `e5ece4d8e7aa3fcb9c26aa2bf425f1de7268f7725406afd7c8b6347108e5408e`.

**[P6-A through P6-D](orchestration-phase-6-physical.md) passed on wspr5a.** Core, full, and legacy conversion trials preserved disabled transmission and neutral RP1 through reinstall and upgrade. The standalone baseline was restored. Final review verified both evidence inventories, compared installer bytes, replayed the guest and physical checks, and checked all eight station package subsets with and without holds and hook retirement. Publication and RF operation remain outside this qualification.

## 7. Delete the leftovers

Remove dead entry points, obsolete tests covering only deleted behavior, stale references, and duplicate documentation. Review both repositories together for relocated logic. Report total lines added and removed, surviving hooks, and the specific reason for each remaining exception. Do not defer deletion to this phase when the replacement already works.

**Offline review, 2026-12-26.** Removed the local update shortcut, release executable resolver, picotool installer and four-platform release staging, Insights archive installer and manifest, unused age dependency helper, and obsolete managed-station guests, tests, and instructions. Current guest coverage retains predecessor hook retirement and independent driver upgrades. No logic moved to RP1. Across both repositories the change adds 270 lines and removes 7,832, a net reduction of 7,562. Top-level production scripts account for 553 fewer lines before counting tests, fixtures, packaging, and documentation. RP1 changes by zero.

**Remaining package hooks.** Core postinst provisions application state and converts legacy installations. Both postinst scripts import pre-debhelper enablement. Web postinst activates its proxy and switches a running headless daemon to web mode. Web prerm withdraws its owned proxy and postrm returns the daemon to headless mode. Debhelper owns ordinary service actions. Picotool preinst protects diverted and unmanaged executables. RP1 preinst admits incoming packages before replacement, prerm checks outgoing removal or upgrade, and postinst handles eligibility, DKMS builds, and module indexes. No station APT or dpkg admission hook is installed. The bootstrap recognizes historical hooks solely to retire verified copies.

**Independent inputs.** The Pico USB installer requires USB-enabled picotool 2.3 through 2.x and checks its command options. Exact build sources and archive and member hashes authenticate package inputs. The Insights schema digest prevents incompatible observations from entering the installed queue. Its guest archive digest authenticates one test fixture. Neither dependency requires a matching WsprryPi release. The RP1 client retains GPIO route and endpoint checks for safe access. Historical distribution hashes identify immutable published artifacts only.

**Disconnected Debian qualification passed on 2026-12-26.** On devel `0b36ba81` the SHA-256 of `git diff --binary --full-index HEAD -- .github config debian scripts src` was `bbca9875d1452aef73dcc2d3d5f58a0e2afe7a3a7752182eee96a5dce5a36051`. The eight core archives reused verified Phase 6 binaries. Only the three staged Python helpers and package checksums changed. Bookworm and Trixie ARM64 and ARMhf userspaces passed 46 systemd scenarios across 54 QEMU boots, plus four Lite picotool package runs. Installed Insights and interrupted conversion ran on ARM64 only. All four platforms exercised independent driver upgrades with inert fixtures and historical hook retirement. Replay rejected 332 altered results. Independent inspection covered 14 installed and 32 purged disks. All 16 bootstrap and historical purge reports matched Phase 6, including retained enrollment and the historical operator file and two legacy bytecode files. No live admission hooks remained.

**Builder reassessment.** The maintainer builder and Debian packager now read picotool and SDK source identities from the same authenticated build inputs. The builder passes the exact commits to Docker and records them in the export. The revised SHA-256 of `git diff --binary --full-index HEAD -- .github config debian scripts src containers` is `136414f27279ca710c75267c6930a33cd519ffc0b7e0321cb918ab4116496de5`. Offline export simulations used the four verified archives. No new upstream compilation was performed. The station payload and lifecycle inputs are unchanged.

**Accepted on 2026-12-26.** [P7-A through P7-D](orchestration-phase-7-physical.md#outcome-and-evidence) passed on wspr5a. Final review verified both private evidence inventories, authenticated both signed file indexes and matched each of their 25 packages to the qualified inputs, replayed the guest and physical results, and rejected 122 independent mutations of the physical logs. The original standalone RP1 baseline was restored. No publication or RF qualification is implied.

## 8. One-time release order for the transition

**Do not begin phase 8 until [TODO item 2](../../TODO.md) is complete.** After phase 7, verify that each independently maintained component can release and upgrade without a WsprryPi release whenever its interfaces remain compatible. Resolve any remaining unnecessary coupling before publishing the independent driver.

For the transition from managed to independent RP1, publish the independent driver first, compatible WsprryPi packages second, and the installer and redirects last. Once the redirects are live, compatible releases and upgrades proceed independently. Do not enforce this sequence in routine release workflows.

Update the handbook and release notes with direct conversion, optional RP1, when to reboot, and how to re-enable transmission. Remove bridge and backup requirements. Use controller and node throughout.
