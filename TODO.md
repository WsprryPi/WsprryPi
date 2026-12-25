# TODO

Status: ▧ not started · ⏳ in progress · ✅ complete.

Remaining feature items:

**1.** ▧ [Orchestration Simplification](docs/development/orchestration-simplification.md). Include the plan’s mandatory Codex instructions in every plan and prompt. Ruthlessly simplify both repositories. Remove complexity without relocating it. Apply deterministic behavior by force, not finesse.

**2.** ▧ Sign and distribute controller releases for Ubuntu, macOS, and Windows, including macOS notarization. Track [issue #486](https://github.com/WsprryPi/WsprryPi/issues/486), the distribution follow-up to [#475](https://github.com/WsprryPi/WsprryPi/issues/475).

**3.** ▧ Eliminate unnecessary cross-project release coupling. Allow Insights, RP1-GPCLK-DKMS, WsprryPico, picotool, and other independently maintained components to release and upgrade without requiring a WsprryPi release whenever their interfaces remain compatible. Remove redundant version pins, release manifests, and coordinated release requirements. Retain only constraints that prevent a demonstrable incompatibility or provide necessary artifact integrity. Ruthlessly simplify. Do not replace removed pins with another dependency management system.
