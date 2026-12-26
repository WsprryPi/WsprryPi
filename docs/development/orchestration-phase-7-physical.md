# Phase 7 station package qualification on wspr5a

> **Mandatory Codex instructions for both repositories. Copy this entire block into every implementation plan, phase handoff, and Codex prompt for this work.**
>
> **Ruthlessly simplify. Remove complexity. Do not move it around. Apply deterministic behavior by force, not finesse.** Set the required state directly. Give each operation one owner and one path. Delete superseded code in the same change. Do not hide it in another script, module, package, service, or repository. Name what disappears and count the net change across both repositories. A smaller wrapper around the same machinery fails this requirement.
>
> **Keep releases independent in every phase.** Apply TODO item 2 wherever this work touches a dependency. Allow Insights, RP1-GPCLK-DKMS, WsprryPico, picotool, and other components to release and upgrade without a WsprryPi release while interfaces remain compatible. Remove redundant version pins, release manifests, and coordinated release requirements as encountered. Keep or add a constraint only to prevent a demonstrable incompatibility or ensure artifact integrity. State the specific reason for each. Do not build a replacement dependency management system. The publication order in section 8 applies only to the initial transition.

**Passed on 2026-12-26.** The [Phase 6 physical procedure](orchestration-phase-6-physical.md) supplies the standing safeguards, trial options, and restoration checks. P7 uses the following candidate and the restored P6-D baseline.

## P7-A — Establish a read-only baseline

Confirm local recovery, protected original disk, disconnected transmitter and GPIO loads, isolated Pico, disabled automatic transmission, and inbound access limited to the qualification host. Inventory over SSH using P6-A. Require Pi 5 serial `3cdb9ef74307beba`, sole disposable SD CID `ad4c534d5353443020000001db019300`, root on mmcblk0p2, boot on mmcblk0p1, Trixie ARM64, and kernel `6.18.65+rpt-rpi-2712`. Compare with the verified P6-D inventory. Require clean dpkg, quiet package management, no pending reboot, zero failed units, and no station, enrollment, Insights state, picotool, port, or path conflict.

Match both P6-A resident note hashes for RP1 `9d1c4fb` (3.0.0-1). Require neutral state, zero flags and error, no route overlay or endpoint, and immutable `output_inhibit=1` (Y, 0444). Record the current boot ID, session, generation, modules, and DKMS state. Recheck around every transaction. Monitor voltage, throttling history, and journals throughout. Preserve the full off-host inventory, shared-file recovery copies, and a ledger of every change before proceeding.

## P7-B — Verify inputs and contain service starts

Verify all 838 files in `~/Release-Evidence/WsprryPi/orchestration-phase7-92674fc7` against `inventory.sha256` (SHA-256 `92674fc7499d42f4570df5a97f9e803363398d5df3e822f940b6d95ba0b51a66`). Use only `final/aarch64-trixie/input` for packages and installer files. Verify `sums` (SHA-256 `c0094e804a094a3af7bee71c39b497251268a37318f40a4ea0a62d66ddcb630f`) and each member before transfer and verify transferred bytes again on the Pi. The core SHA-256 values are `76bdf03fecbe2ac4c375172ef1f4bb3f49fa4f6317409fcbe644244d4d3e9b11` for `4.0.0~rc.2.8-1` and `3f117f8a8f0201f773c4e68853230d4349abe9b56cb7128c3df5a460b368df1a` for synthetic `-2`. These hashes identify this trial only.

Apply P6-B isolation with fresh host-signed file indexes for the two revisions, isolated APT lists and caches, and command-scoped local delivery of the companion and keyring. Keep secrets, guest harnesses, guest INIs, and VM images off the target. Suppress automatic package and EEPROM activity only as necessary. Simulate every transaction and allow only the keyring, station packages, and missing members of the 22 verified dependency archives. Record the dependency baseline separately.

Use temporary service policy and a runtime override clearing boot provisioning before permitting station starts. Require the exact P6-B simulated command and hardware access disabled in the effective unit and running process. Permit only test Apache and required station units. No public feed transactions or global transport replacement.

## P7-C — Run three isolated trials

Follow P6-C in order. Run stable repository-only enrollment then core, development full, and direct conversion of the inert disabled v2 fixture. Include the checksum, option, hold, and rerun controls. In each trial perform one exact APT reinstall and one revision-only upgrade. Require all nine observations to preserve SQLite authority, expected configuration hold, Transmit off, Never startup, idle service state, and neutral RP1. Verify the full profile on loopback and the conversion values and sentinel against P6-C.

At each observation verify dpkg integrity and ownership. Compare the three changed helpers under `/usr/lib/wsprrypi` with the verified payload, including root ownership and modes 0755 for `history_install.py` and 0644 for `precompiled_binary.py` and `picotool_install.py`. Run `/usr/bin/python3 -IB /usr/lib/wsprrypi/history_install.py setup-presence 00000000000000000000000000000001`. Require JSON with that exact `device_id` and `package` equal to `missing`. Require no Insights files, activation override, worker, archive installation, or legacy admission hook. Verify dpkg owns `/usr/bin/picotool` and run only the installed validator’s version and help checks under isolated Python with bytecode writes disabled. Load the validator from the verified package directory explicitly. Require no unmanaged copy. Historical package, driver upgrade, and Insights installation tests stay in disposable guests.

Stop test units and purge only the trial station packages. Verify SQLite retention before retiring recorded synthetic state. Match and remove test enrollment, keyring, accounts, Apache changes, overrides, and fixtures. Prove the dependency baseline is restored between trials before continuing.

## P7-D — Restore and compare

Apply the P6-D stop and recovery rules immediately on identity or power drift, lost inhibition, ownership conflict, unexpected transaction, failed unit, implementation defect, unexplained change, or uncertain recovery. Preserve evidence and perform only safe attributable cleanup. Stop writes if power, identity, or recovery is uncertain.

Purge only added dependencies after simulation. Remove test staging, keys, feeds, policy, and caches. Restore shared files, package selections, marks, holds, services, timers, and EEPROM policy. Compare the full P7-A ledger. Require clean dpkg, zero failed units, no test residue, unchanged boot, storage, and neutral pair. Report journal, login, package history, and timer advances separately. Any missed check or unexplained difference blocks acceptance.

## Execution boundaries

Authorization covered P7-A through P7-D on the identified wspr5a and SD card only, including SSH inventory, verified transfers, temporary signed local APT and service controls, the three trials, monitoring, evidence collection, cleanup, and verified restoration. Keep RP1 neutral with immutable `output_inhibit=1`. No RP1 changes, endpoint opens, overlay or GPIO operations, Pico access, clock generation, DMA, RF, reboot, shutdown, media imaging, source changes, commits, pushes, publication, or Phase 8.

## Outcome and evidence

Stable core, development full, and direct conversion passed installation, exact reinstall, and revision-only upgrade. All nine checks preserved the SQLite authority and configuration, Transmit off, and Never startup. The two fresh profiles retained their protected configuration holds. Conversion preserved AA0NT, 1.25 PPM, and ports 32415 and 32416. The fixture initially checked the sleep wrapper before exec completed. Verification of the same PID, executable, and fixture contents allowed the trial to resume before installation. No package operation was repeated for recovery.

All nine checks verified helper contents, modes, and ownership, absent Insights, and package-owned picotool 2.3.1. The configured GPIO4 preference remained inactive. The live service ran with the simulated backend and hardware access disabled. All 65 trial observations matched the inhibited neutral pair, session, and generation. All 135 power samples were unthrottled at 4.81060–4.92048 V.

Each cleanup restored the dependency baseline. Final cleanup purged all 22 added dependencies and restored the APT timers. EEPROM settings stayed unchanged. Comparison matched 649 selections, 12,863 inventory entries, 41 active services, and both listeners. The boot ID was unchanged, with zero failed units and no new journal errors. Apache hostname notices, transient socket retries, and nonempty directory notices left no unresolved failures. Login, journal, and package histories advanced and timer deadlines changed.

The private directory `~/Release-Evidence/WsprryPi/orchestration-phase7-physical-c1uc2o` retains 89 files under `evidence.sha256` (SHA-256 `ea877830b443ca856399fb072bcd3e57cc1de1298ab40dece0244a1d40b9c76c`). Verify that digest and run `shasum -a 256 -c evidence.sha256`, `python3 -B verify.py`, and `python3 -B compare.py` there for offline review. The saved execution scripts are evidence only. This result covers passive package integration on wspr5a. Public delivery, active routes, and RF were outside scope.
