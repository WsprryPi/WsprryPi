# TODO

- ✅ Verified [support submission alignment](docs/development/support-submission-qualification.md), immutable SSH publication, and both manual pins. Controlled intake is active.
- ▧ In the next WsprryPi release notes, explain how testers can submit one support bundle per valid open WsprryPi GitHub issue or use a one-time maintainer PIN for a follow-up or private submission.

Status: ▧ not started · ⏳ in progress · ✅ complete.

Remaining feature items:

**1.** ▧ Sign and distribute controller releases for Ubuntu, macOS, and Windows, including macOS notarization. Track [issue #486](https://github.com/WsprryPi/WsprryPi/issues/486), the distribution follow-up to [#475](https://github.com/WsprryPi/WsprryPi/issues/475).

**3.** ✅ Published and qualified [signed Raspberry Pi OS station packages](docs/development/station-packaging.md) on Bookworm and Trixie for armhf and arm64. [Acceptance evidence](docs/development/station-package-acceptance.md) · [#491](https://github.com/WsprryPi/WsprryPi/issues/491) remains open for release.

   - ▧ **Insights Forwarder** — Package the forwarder for installation and updates through APT.

**4.** ▧ Update `install.sh` to automatically fetch, verify, and install a compatible Insights station package when forwarding is enabled and the installed package is incompatible. Preserve all queued observations through the upgrade. Coordinate package selection with item 6.

**6.** ▧ Review cross-project pins that force coordinated releases when an interface is unchanged. Start with [Insights station package selection](scripts/history_install.py) and its [manifest](config/history-station.json). Allow a trusted, compatible station update without editing or releasing WsprryPi. Verify the selected artifact’s integrity and its supported observation contract. For each remaining pin, identify the failure it prevents and remove or narrow pins that only duplicate release bookkeeping.
