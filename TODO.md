# TODO

Status: ▧ not started · ⏳ in progress · ✅ complete.

Remaining feature items:

**1.** ▧ [Orchestration Simplification](docs/development/orchestration-simplification.md). Include the plan’s mandatory Codex instructions in every plan and prompt. Ruthlessly simplify both repositories. Remove complexity without relocating it. Apply deterministic behavior by force, not finesse.

**2.** ▧ Sign and distribute controller releases for Ubuntu, macOS, and Windows, including macOS notarization. Track [issue #486](https://github.com/WsprryPi/WsprryPi/issues/486), the distribution follow-up to [#475](https://github.com/WsprryPi/WsprryPi/issues/475).

**3.** ▧ Package the Insights Forwarder for installation and updates through APT.

**4.** ▧ Update `install.sh` to automatically fetch, verify, and install a compatible Insights station package when forwarding is enabled and the installed package is incompatible. Preserve all queued observations through the upgrade. Coordinate package selection with item 5.

**5.** ▧ Review cross-project pins that force coordinated releases when an interface is unchanged. Start with [Insights station package selection](scripts/history_install.py) and its [manifest](config/history-station.json). Allow a trusted, compatible station update without editing or releasing WsprryPi. Verify the selected artifact’s integrity and its supported observation contract. For each remaining pin, identify the failure it prevents and remove or narrow pins that only duplicate release bookkeeping.
