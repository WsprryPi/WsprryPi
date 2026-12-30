# Wsprry Pi Release Punchlist

## Station distribution

[Station releases](https://github.com/WsprryPi/WsprryPi/releases) use the [signed station repository](../docs/development/station-packaging.md). [Packaging acceptance](../docs/development/station-package-acceptance.md) passed. Keep [#491](https://github.com/WsprryPi/WsprryPi/issues/491) open for release. Stable publication still requires every applicable gate below.

## Synchronize versions before tagging

Apply this checklist to every prerelease and stable release. Synchronize references before freezing the build source. **Do not tag until every check passes on the exact commit to be tagged.**

- [ ] Record the intended Git tag, application version, installer branch, APT channel, archive identifier, and Debian versions for Bookworm and Trixie in the [release evidence](Release-Evidence.md). Distinguish the application tag from the APT archive tag.
- [ ] Check the [README](../README.md), current installation links in the [distribution guide](../docs/development/orchestration-simplification.md), applicable [prerelease](Prerelease-Notes.md) or [stable notes](Release-Notes.md), GitHub release draft, and matching [handbook source](https://github.com/WsprryPi/WsprryPi-Docs/blob/devel/docs/Install/index.md). Compare the rendered instructions, bootstrap command, default companion branch, channel, package versions, and release links. Check unpublished links against their planned destinations.
- [ ] From a clean checkout of the candidate commit, run `bash scripts/install.sh --version` and `dpkg-parsechangelog -SVersion`. Compare the banner, top changelog entry, build version, and packaged executable version with the recorded release. Verify package versions, exact dependency pins, and staged APT indexes for both architectures in each suite.
- [ ] Recompute the bootstrap digest pinned in the installer and the [installation inventory](non-pi-installation-inventory.md) checksums from the final files. Verify the installer banner test expects the intended version.
- [ ] Search both candidate repositories for the previous tag, release label, Debian version, and archive identifier. Review every match. Preserve historical evidence, prior changelog entries, compatibility thresholds, and intentional test fixtures. Check independently versioned dependencies against their own approved revisions.
- [ ] Record the application and handbook commit IDs and check results. If anything changes, repeat the affected checks and rebuild affected artifacts. Immediately before tagging, confirm the tag target matches the reviewed application commit. Stop on any mismatch.

<a id="saved-items"></a>
<a id="future-final-40-stable-release-gate"></a>

## v4.0.0 stable release gates

✅ Complete · ⏳ In progress · ▧ Not started

Work in the order below. Record candidate identities, checks, limitations, and sign-off in the [release evidence](Release-Evidence.md). If any source, dependency, or artifact changes, repeat the affected checks before publication.

### 1. ▧ Confirm release scope and disposition feedback

- Review prerelease reports, including reports outside GitHub. Resolve confirmed blockers and record deferred items. Match each [Ready for Release issue](https://github.com/WsprryPi/WsprryPi/issues?q=is%3Aissue+is%3Aopen+label%3A%22Ready+for+Release%22) to delivered behavior and acceptance evidence. Keep publication-dependent issues open.
- Decide which Standard Feld-Hell capabilities and qualification claims ship under [#444](https://github.com/WsprryPi/WsprryPi/issues/444). Keep unaccepted capabilities outside stable support claims.

### 2. ▧ Freeze the shared Pi/Pico control contract

- Review the authoritative WsprryPico schema, record its first stable release identifier and canonical digest, and transition the policy to released. Retain control major 1. Synchronize the Pi policy, generated contract, provenance, and companion checks.
- The [vendored policy](../src/device_management/contract/control-policy.json) is still prerelease. Ordinary validation passed against Pico `0db1e1b6`, but stable validation failed. Follow the [shared control gate](README.md#shared-control-first-release-gate) in both repositories. Require the following check against the intended Pico checkout before tagging.

```sh
python3 -B scripts/generate_control_contract.py --source ../WsprryPico --check --stable-release
```

### 3. ▧ Publish and accept stable Pico firmware

- Validate the vendored control contract against the intended Pico source. Freeze the candidate and pass both production network and USB integration suites using the exact Pi/Pico pair. [Pico RC.4](https://github.com/WsprryPi/WsprryPico/releases/tag/v1.0.0-rc.4) is a prerelease.
- Publish the accepted stable Pico firmware. Verify board coverage, supported image selection, channel, checksums, and public downloads. Record the immutable published revision as test evidence and repeat both integration suites against that selection. Compatible firmware releases require no Pi revision update.

### 4. ⏳ Complete RP1 acceptance for [#412](https://github.com/WsprryPi/WsprryPi/issues/412)

- Verify [independent driver installation](../docs/rp1-gpclk-dkms-installation.md), package provenance, interface compatibility, and production selection. Document where the older [qualification metadata](rp1-qualification-lock.json) applies and where new evidence is needed.
- Follow the [RP1 dependency order](#rp1-dependency-order). Require the [drive-selection record](../docs/rp1-provider-acceptance.md) for GPIO4 and GPIO20 at 2, 4, 8, and 12 mA in the UI, CLI, and provider. Verify the provider tag and package digest and recheck the Pi commit and tree after the final freeze.
- Resolve the [#429](https://github.com/WsprryPi/WsprryPi/issues/429) handoff in #412. Verify that correction guidance explains internal chipset defaults, additional manual or Chrony correction, and how to avoid double application. Cite fixes and validation for provider-rejection exception containment and the eight-second finite-TONE failure. Two-second checks alone are insufficient. Track any remaining defect and resolve its release impact.

#### ▧ Qualify managed RP1 retirement for existing production stations

Keep the production stop warning until the full transition passes review. The [earlier cleanup](../docs/development/orchestration-simplification.md#2-activate-driver-upgrades-at-reboot) followed a reconciliation failure. Successful hook removal or standalone driver upgrades alone do not qualify this transition.

- Under separate hardware authorization, preserve the original station and use a disposable copy of a healthy RC.2.7 revision 7 installation with WsprryPi-managed RP1 `2.0.6-1`. Verify successful reconciliation, disabled transmission, idle output, installed ownership tools, package provenance, and recoverable settings and receipts.
- Follow the [managed exit procedure](https://github.com/WsprryPi/RP1-GPCLK-DKMS/blob/v3.0.0/docs/maintenance.md#managed-exit) using the original installed enrollment tool and retained client. Verify route and lease release, no unintended service restarts, and removal of the old provider, hooks, and ownership records. Record each checkpoint.
- Install standalone RP1 `3.0.0-1` and the current WsprryPi candidate. Verify retained settings and service policy, reboot, and confirm driver readiness, independent package ownership, and disabled transmission. Exercise interrupted retirement and recovery on separate copies. Record exact revisions, logs, and recovery outcomes in the [release evidence](Release-Evidence.md) before approving production guidance.

### 5. ⏳ Finalize the stable manual and release notes

- ▧ The documentation maintainer must complete the Pico documentation cleanup. Review [`docs/Install/pico.md`](https://github.com/WsprryPi/WsprryPi-Docs/blob/devel/docs/Install/pico.md), connection and USB-update instructions in `docs/User_Interface/Setup/Transmitter/index.md`, and linked setup pages. Replace prerelease pairings, candidate hashes, and image workarounds with verified stable firmware and Pi installation links. Preserve historical manuals, provenance, recovery procedures, and compatibility safeguards.
- Reconcile Pi 5 support, optional RP1 interface requirements, stable installation behavior, INI defaults, CLI examples, calibration, GPIO resolution and selector lifecycle, transmission and reconnect behavior, Spots, and logging. Review upgrade, backup, recovery, and rollback guidance for pre-4.0 and RC installations.
- Update the [cumulative release notes](Release-Notes.md) since 3.2.1. Verify the stable opening against the signed stable channel and the installer on main. Include support-bundle issue and invitation workflows, RP1 changes, backup reliability, hardware limits, and known issues. Complete editorial review.
- Build the exact manual revision with stable metadata. Review rendered pages, navigation, and links before publishing either the manual or Pi release. Check unpublished destinations against planned artifacts and verify the live links in step 9.

### 6. ▧ Reconcile main, freeze the candidate, and run regression checks

- Review [main and devel divergence](https://github.com/WsprryPi/WsprryPi/compare/main...devel), including the earlier merge reversal, PHP2Shell mitigation, installer fixes, and 3.2.1 maintenance changes. Preserve applicable fixes and verify stable update and binary selection behavior.
- Freeze the intended integration result. Record the Pi commit and tree, UI and supporting sources, companion revisions, package digests, and manual revision. Reconfirm the RP1 record against this exact source.
- Run full non-hardware CI, stable contract validation, both Pi/Pico integration suites, provider checks, installer and upgrade tests, ownership, migration, backup, restore, and interrupted recovery tests. Repeat affected desktop and mobile UI review since [#423](https://github.com/WsprryPi/WsprryPi/issues/423). Resolve actionable regressions and recheck them.
- Prepare the [four executable targets](Build%20Orchestration.md) for acceptance. Verify release identity, architecture, dependencies, checksums, and simulated version output.

### 7. ▧ Complete applicable target qualification

- Map existing evidence to the frozen candidate and identify gaps. Under separate hardware authorization, verify clean installation, upgrades from 3.x and an RC, settings retention, rollback, backup, and restore. Check both Pi 5 GPIO4 and GPIO20 routes independently, including restoration after reboot.
- Review representative legacy Pi GPIO, Si5351, and physical Pico network and USB operation against supported claims. Record applicable timing, output, and [direct PPS evidence](../docs/direct-pps-validation.md) and its limits. Obtain separate authorization for any necessary transmission or RF testing.

### 8. ▧ Build and publish v4.0.0

- Integrate the accepted result into `main`. Confirm its identity and repeat affected acceptance if it changed. Complete the [version checks](#synchronize-versions-before-tagging) on the final commit. Create the annotated `v4.0.0` tag and follow exact-tag CI through successful completion.
- Verify final ARMv6 and AArch64 executables for Bookworm and Trixie against accepted inputs. Generate `SHA256SUMS` and `publication-manifest.json`. Verify all six draft downloads, release metadata, and the installer opening.
- Coordinate stable manual and application publication. Publish v4.0.0 as the latest stable release.

### 9. ▧ Verify public delivery and close the release

- Download all six public assets and verify bytes, digests, and identities. Check the published command, `main` installer, stable channel selection, and all four production installer consumers.
- Verify the served [stable manual](https://pidocs.wsprrypi.net/stable/) matches the reviewed candidate and that installation, firmware, and section links resolve. Record exact Pi/Pico artifacts, documentation revision, commands, results, URLs, and reviewer sign-off. Keep the linked documentation TODO open on any mismatch.
- Close #412 only after application and manual publication, required checks, and target acceptance are verified. Close the documentation gate and applicable Ready for Release issues, reconcile branches, and complete the release record.

## Deferred work outside the stable gates

Track these separately unless explicitly added to v4.0.0 scope.

- Insights Forwarder packaging and automatic Insights installation remain deferred.
- [Signed desktop distribution and notarization](https://github.com/WsprryPi/WsprryPi/issues/486), [optional dashboard HTTPS](https://github.com/WsprryPi/WsprryPi/issues/476), and [advanced scheduling research](https://github.com/WsprryPi/WsprryPi/issues/333).
- Documentation enhancements beyond accuracy and safe upgrade guidance, including expanded developer material, accessibility instructions, scheduler diagrams, and additional examples.
- Monitor the packaged ALSA rule and Linux power-LED device-link warnings separately. Neither affected RC.2.6 GPIO4 readiness.

<a id="rc24"></a>

## RP1 dependency order

For the initial transition, publish the independent driver first, compatible station packages second, and installer redirects last. Compatible releases and upgrades then proceed independently.

This punchlist does not authorize implementation, issue edits, cross-repository writes, hardware or service operations, commits, pushes, or publication.
