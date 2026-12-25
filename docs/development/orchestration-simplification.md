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
| ▧ | 1. Make RP1 independent | RP1-GPCLK-DKMS |
| ▧ | 2. Activate driver upgrades at reboot | RP1-GPCLK-DKMS |
| ▧ | 3. Reduce WsprryPi to an optional RP1 client | WsprryPi |
| ▧ | 4. Return package management to Debian | WsprryPi |
| ▧ | 5. Convert legacy installations directly | WsprryPi |
| ▧ | 6. Replace install.sh outright | WsprryPi |
| ▧ | 7. Delete the leftovers | RP1-GPCLK-DKMS, WsprryPi |
| ▧ | 8. One-time release order for the transition | RP1-GPCLK-DKMS (driver), WsprryPi (packages, installer, redirects, and release notes), WsprryPi-Docs (handbook) |

## 1. Make RP1 independent

Remove station discovery, service control, transmission-inhibition witnesses, application database access, ownership handoffs, and WsprryPi-specific controller overrides from the driver. Remove the corresponding paths in `provider_lifecycle.py`, `runtime_controller_admin.py`, `runtime_application.py`, `runtime_layout.py`, and `apt_first_install.py`. Keep the device interface, exclusive access, route control, safe shutdown, and cleanup on client exit. Preserve identifiers required by the existing ABI.

## 2. Activate driver upgrades at reboot

Ship the complete runtime in Debian packages. Let DKMS build and install both modules on disk. Remove install-time GitHub downloads and live module replacement. Leave the running pair alone until reboot. Report when a reboot is required. If the running interface is incompatible, reject new output requests and allow shutdown. Confirm that the packaged modules and boot configuration take effect together before claiming reboot activation works.

Handle the existing managed package once. Its installed `prerm` runs the old preflight before replacement. Stop the old client, release the route, and retire the managed runtime using the installed release's supported procedure, including a reboot if required. Replacing the incoming scripts alone cannot bypass that check. Skip this step when RP1 is absent. Keep this transition out of ordinary upgrades.

## 3. Reduce WsprryPi to an optional RP1 client

Only request the saved GPIO4 or GPIO20 route when RP1 is selected. If unavailable, keep transmission off and the interface usable. On a route change, stop output, release the old route, request the new one, and save only on success. Remove `runtime_reconcile.py`, `install_runtime_reconcile.py`, provider installation helpers, and cross-project route orchestration as the client takes over. Other backends require no RP1 package or checks.

## 4. Return package management to Debian

Use a signed APT source with scoped `Signed-By`, normal package dependencies, and `dh_installsystemd`. Let APT and dpkg resolve versions, verify packages, install files, and run standard service actions. Preserve shared Insights resources and administrator holds.

Retire both `92wsprrypi-admission` hooks and `apt_enrollment.py`. Remove transaction files, duplicate receipts, and custom global admission checks. For installed RC.2.7 packages, keep the old enrollment helper available until the last installed maintainer script that calls it has finished. Remove the obsolete hooks and helper together when those dependencies end. Leave no permanent compatibility framework.

## 5. Convert legacy installations directly

Use one path for v1 through v4 script installations, including RC.2.2. No intermediate release, backup, recovery journal, or migration test framework. Use APT for existing package-managed installations. Determine the configuration from the actual files, including v4 INI installations.

1. Stop transmission and disable the legacy services. Set `Transmit` to false in the active legacy INI before import.
2. Use the existing valid SQLite application state under `/var/lib/wsprrypi/application-state/` first. Stop with a clear error if the existing database is unreadable or invalid. Otherwise, when no database exists, prefer `/usr/local/etc/wsprrypi.ini`, then `/usr/local/etc/wspr.ini`, then defaults.
3. Merge recognized INI values into current defaults. Strip inline semicolon comments. Force `Transmit = False` and `Enable on Boot = Never` for legacy conversion. Leave re-enabling to the operator. Preserve settings on ordinary APT upgrades.
4. Remove backup creation from `scripts/application_state_install.py` and `src/application_storage/state_migration.cpp`, including `.sqlite-migrated` copies. Delete the imported INI only after the new configuration is saved.
5. Remove obsolete project binaries (`wspr`, `wsprrypi`, and debug variants), shutdown and watch scripts and units (including underscore variants), legacy web directories under `/var/www/html/`, the project Apache site, logs, and logrotate entries. Leave shared web infrastructure and package-owned files alone.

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

## 7. Delete the leftovers

Remove dead entry points, obsolete tests covering only deleted behavior, stale references, and duplicate documentation. Review both repositories together for relocated logic. Report total lines added and removed, surviving hooks, and the specific reason for each remaining exception. Do not defer deletion to this phase when the replacement already works.

## 8. One-time release order for the transition

For the transition from managed to independent RP1, publish the independent driver first, compatible WsprryPi packages second, and the installer and redirects last. Once the redirects are live, compatible releases and upgrades proceed independently. Do not enforce this sequence in routine release workflows.

Update the handbook and release notes with direct conversion, optional RP1, when to reboot, and how to re-enable transmission. Remove bridge and backup requirements. Use controller and node throughout.
