# TODO

Status: ▧ not started · ⏳ in progress · ✅ complete.

Remaining feature items:

1. ▧ Sign and distribute controller releases for Ubuntu, macOS, and Windows, including macOS notarization. Track [issue #486](https://github.com/WsprryPi/WsprryPi/issues/486), the distribution follow-up to [#475](https://github.com/WsprryPi/WsprryPi/issues/475).

2. ✅ Review HTTP worker sizing for `wsprrypi-web`. Measure page latency, CPU use, resident memory, and backend capacity refusals with concurrent browser clients on a Raspberry Pi. Use the four-worker default as the baseline and assess whether a configurable worker count would help. See related issues [#490](https://github.com/WsprryPi/WsprryPi/issues/490) and [#492](https://github.com/WsprryPi/WsprryPi/issues/492).

3. ⏳ Publish a signed APT repository for Raspberry Pi OS Bookworm and Trixie on `armhf` and `arm64`. The [managed upgrade gate](docs/development/raspberry-pi-os-apt-phase-2-managed-upgrades-prompt.md) passed. [Phase 3 package qualification](docs/development/raspberry-pi-os-apt-phase-1-results.md#candidate-verification) passed. [Phase 4 migration and recovery](docs/development/raspberry-pi-os-apt-phase-1-results.md#published-intermediate-and-phase-4-closure) passed with the published RC.2.3 intermediate. Keep non-Pi setup scripts supported until each platform is expressly migrated to its native package system. Follow the [implementation plan](docs/development/raspberry-pi-os-apt-plan.md). Track [issue #491](https://github.com/WsprryPi/WsprryPi/issues/491).

   - ✅ **[3a — Pico USB support](docs/development/raspberry-pi-os-apt-phase-1-results.md#3a-pico-usb-support)** — Project picotool 2.3.1 passed hardware and isolated APT checks on Bookworm and Trixie, armhf and arm64. Both full and core-only profiles require it through core’s versioned dependency.
   - ✅ **[3b — Detect SD card moves and clones](https://github.com/WsprryPi/WsprryPi/blob/4c861c4c3a364d4c2d1b60eb80acb7161114aaf8/docs/development/raspberry-pi-os-apt-phase-1-results.md#3b-sd-card-moves-and-clones)** — Verified Pi 4 → Pi 5 → Pi 4 and same-board reboots on Trixie arm64. A board change preserves settings, keeps Setup accessible, and blocks transmission until the operator confirms a compatible output. Confirmation leaves Transmit off and Enable on Boot set to Never. Automated tests cover same-model replacements, missing hardware, and unsupported configurations. [Code](https://github.com/WsprryPi/WsprryPi/commit/4c861c4c3a364d4c2d1b60eb80acb7161114aaf8) is on `codex/apt-packaging`. The [operator guide](https://wsprry-pi.readthedocs.io/devel/User_Interface/Setup/Transmitter/index.html#confirm-a-raspberry-pi-after-an-sd-card-move) is live on Read the Docs.
   - ✅ **RP1-GPCLK-DKMS** — The installer and CI select [RP1 v2.0.3](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.3). See the [Phase 4 tracker](docs/development/raspberry-pi-os-apt-phase-1-results.md#phase-4-local-lifecycle-qualification) for clean-checkout acceptance at `b01ea66a`.
   - ▧ **APT hosting (Phases 5–6)** — Confirm the [GitHub repository and redirects](docs/development/raspberry-pi-os-apt-plan.md#hosting-and-support-boundaries) for `apt.wsprrypi.net`, verify zero incremental recurring cost, and qualify signed downloads and rollback. Keep Dropbox and diagnostic intake independent.
   - ▧ **Insights Forwarder** — Package the forwarder for installation and updates through APT.
   - ⏳ **WsprryPi** — Support `sudo apt install wsprrypi` after one-time enrollment. Support a one-time in-place takeover of prerelease stations managed by `install.sh`. Preserve station settings and data and automatically restore valid operating intent after verified recovery.

4. ▧ Update `install.sh` to automatically fetch, verify, and install a compatible Insights station package when forwarding is enabled and the installed package is incompatible. Preserve all queued observations through the upgrade. Coordinate package selection with item 6.

5. ✅ Add an “Output and Band Limits” page to the WsprryPi operator documentation and list it in the table of contents, following the WsprryPico example.

6. ▧ Review cross-project pins that force coordinated releases when an interface is unchanged. Start with [Insights station package selection](scripts/history_install.py) and its [manifest](config/history-station.json). Allow a trusted, compatible station update without editing or releasing WsprryPi. Verify the selected artifact’s integrity and its supported observation contract. For each remaining pin, identify the failure it prevents and remove or narrow pins that only duplicate release bookkeeping.

7. ✅ Verified under QEMU that WsprryPi `v4.0.0-rc.2.2` installed successfully on an emulated Raspberry Pi Zero (`raspi0`, ARMv6) running 32-bit Raspberry Pi OS Lite Trixie with the image’s default cgroup boot settings and UDP log sending and collection disabled. The emulated Zero stood in for the original Raspberry Pi Zero W. See [issue #490](https://github.com/WsprryPi/WsprryPi/issues/490).

8. ✅ [Fixed on `codex/apt-packaging`](https://github.com/WsprryPi/WsprryPi/commit/c3e09397da3f8e1a516585000cf6a2befc30ee31) — [macOS recovery validation](https://github.com/WsprryPi/WsprryPi/actions/runs/49579990291) distinguishes damaged backups from storage failures, logs the failed operation, and retries only confirmed busy refusals.

9. ✅ [Support bundle case isolation](docs/development/README.md#support-bundle-case-isolation) — [Merged into devel](https://github.com/WsprryPi/WsprryPi/commit/322a631a0bcfaca9a832651fe9d43bdc36c1dc24).

10. ✅ [Pi-side diagnostic submission](docs/support-bundle-private-intake.md#controlled-issue-uploads) — The Maintenance console and standalone SSH client support protocol 2 issue and invitation submissions. Intake remains closed. Gate J requires separate authorization, including disposition of the legacy File Request.
