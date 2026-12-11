# TODO

Status: ▧ not started · ⏳ in progress · ✅ complete.

Remaining feature items:

1. ▧ Sign and distribute controller releases for Ubuntu, macOS, and Windows, including macOS notarization. Track [issue #486](https://github.com/WsprryPi/WsprryPi/issues/486), the distribution follow-up to [#475](https://github.com/WsprryPi/WsprryPi/issues/475).

2. ⏳ Review HTTP worker sizing for `wsprrypi-web`. Measure page latency, CPU use, resident memory, and backend capacity refusals with concurrent browser clients on a Raspberry Pi. Use the four-worker default as the baseline and assess whether a configurable worker count would help. See related issues [#490](https://github.com/WsprryPi/WsprryPi/issues/490) and [#492](https://github.com/WsprryPi/WsprryPi/issues/492).

3. ▧ Package WsprryPi for Raspberry Pi OS and publish a signed APT repository. After one-time enrollment, support `sudo apt install wsprrypi` on Bookworm and Trixie for `armhf` and `arm64`. Qualify the RP1 provider and support a one-time in-place takeover of script-managed prerelease stations. Preserve station data and require the operator to reselect the RP1 route once. Keep non-Pi setup scripts supported until each platform is expressly migrated to its native package system. Follow the [implementation plan](docs/development/raspberry-pi-os-apt-plan.md). Track [issue #491](https://github.com/WsprryPi/WsprryPi/issues/491).

4. ▧ Update `install.sh` to automatically fetch, verify, and install a compatible Insights station package when forwarding is enabled and the installed package is incompatible. Preserve all queued observations through the upgrade. Coordinate package selection with item 6.

5. ▧ Add an “Output and Band Limits” page to the WsprryPi operator documentation and list it in the table of contents, following the WsprryPico example.

6. ▧ Review cross-project pins that force coordinated releases when an interface is unchanged. Start with [Insights station package selection](scripts/history_install.py) and its [manifest](config/history-station.json). Allow a trusted, compatible station update without editing or releasing WsprryPi. Verify the selected artifact’s integrity and its supported observation contract. For each remaining pin, identify the failure it prevents and remove or narrow pins that only duplicate release bookkeeping.

7. ▧ Verify that WsprryPi installs successfully on an original Raspberry Pi Zero W running stock 32-bit Raspberry Pi OS with UDP log sending and collection disabled. Use the OS image’s default cgroup boot settings. See [issue #490](https://github.com/WsprryPi/WsprryPi/issues/490).
