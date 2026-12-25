# Wsprry Pi Release Tools

These documents define selected release work, acceptance gates, and maintainer validation workflows. Completed execution handoffs are retired under the [cleanup instructions](../docs/development/repository-cleanup-prompt.md).

- [Release punchlist](Release%20Punchlist.md) for stable acceptance, outstanding decisions, and RP1 publication order.
- [Calibration Scope Decisions](Calibration%20Scope%20Decisions.md): RP1 direct PPS scope, Pi 1–4 host estimation, correction authority, and clock-parent decisions.
- [Release artifact preparation](Build%20Orchestration.md): source/version identity, four-target exports, and the separate publication boundary.
- [APT release opening](4.0.0-rc.2.7-Release-Notes.md), [station acceptance](../docs/development/station-package-acceptance.md), and [non-Pi inventory](non-pi-installation-inventory.md). Verify the live links against the target release.
- [4.0.0 release notes](4.0.0-Release-Notes.md): cumulative operator-facing draft since 3.2.1, including a separate section for actual bug fixes.
- [Release evidence](4.0.0-Release-Evidence.md) and [qualification records](qualification/) for source identities, test results, and limitations.
- [Picotool build inputs](../config/picotool-release.json), [package builder](../scripts/build_picotool_deb.py), and [original qualification record](https://github.com/WsprryPi/WsprryPi/blob/b1e8f71b3848df6255e12973c9de4995ecc172b3/release_tools/picotool-2.3.1-evidence.json). The record applies only to the artifacts identified there.


## Shared control first-release gate

The shared Pi/Pico control contract remains at major 1 while its authoritative Pico `engineering/protocol/control-policy.json` is in `prerelease` phase. Breaking current-schema changes are allowed before the first shared-control stable release, with coordinated consumers and successful production network/USB pair checks. Per-resource version generations and historical compatibility views are unsupported. Firmware/application SemVer and independent protocol/storage versions are unaffected.

Before publishing the first stable release that includes this control contract, record the reviewed release transition in the Pico policy using its documented `check_control_policy.py --record-first-release <actual-stable-version>` procedure, then vendor that exact policy/checker into Pi and verify:

```sh
python3 scripts/generate_control_contract.py --source /path/to/WsprryPico --check --stable-release
```

The check requires released phase and the immutable canonical schema digest. Pi non-hardware CI checks the vendored guard; when invoked on a stable SemVer tag, it also enforces the stable-release gate. Pico stable-publication CI enforces the same transition. An optimized `make release` candidate build is not a publication and remains available during prerelease. Existing historical Pi tags do not mark the first release of this new shared-control contract.
