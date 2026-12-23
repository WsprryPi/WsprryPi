# Wsprry Pi Release Punchlist

## RC.2.6 baseline

[RC.2.6](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-rc.2.6) is the latest published candidate. **Stable publication is blocked by the first shared Pi/Pico control-policy transition.** The remaining gates below apply to the final v4.0.0 sources and artifacts.

- ✅ Published [RC.2.5](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-rc.2.5) from `792b30cd` with RP1 reboot reconciliation and startup diagnostics. [Tag CI](https://github.com/WsprryPi/WsprryPi/actions/runs/50657728452), four executable targets, six public assets, and the pinned installer passed verification.
- ✅ Published RC.2.6 from [`da0032c03eebb239c9a474ca928fab0fa424d9eb`](https://github.com/WsprryPi/WsprryPi/commit/da0032c03eebb239c9a474ca928fab0fa424d9eb) on December 20, 2026, with RP1 installer sequencing, pairing lock retention across service restarts, and recovery diagnostics. All 29 [tag CI jobs](https://github.com/WsprryPi/WsprryPi/actions/runs/50676846540) passed on the first attempt. Verified the [publication manifest](https://github.com/WsprryPi/WsprryPi/releases/download/v4.0.0-rc.2.6/publication-manifest.json), [checksums](https://github.com/WsprryPi/WsprryPi/releases/download/v4.0.0-rc.2.6/SHA256SUMS), and all four public executable downloads through the pinned installer helper. ARMv6 and AArch64 on Bookworm and Trixie reported `4.0.0-rc.2.6+da0032c0`.
- ✅ Upgraded wspr5 from RC.2.5 using the published RC.2.6 command with RP1 2.0.3. The executable checksum matched, settings were unchanged, and GPIO4 reached `exact_ready` after installation and three consecutive reboots. All 68 route-manager requests succeeded with transmission disabled. This covers idle GPIO4 recovery only. GPIO20, active output, and RF qualification require their own evidence.
- ✅ Verified [support submission alignment](../docs/development/support-submission-qualification.md), immutable SSH publication, and both manual pins. Retain the RC.2.5 guidance in the stable notes. In Maintenance, use an eligible issue number for an initial bundle. For a follow-up, start a fresh bundle and choose a private PIN even if an issue exists. Over SSH, use `--invitation` without an issue number.

<a id="saved-items"></a>
<a id="future-final-40-stable-release-gate"></a>

## v4.0.0 stable release gates

✅ Complete · ⏳ In progress · ▧ Not started

Work in the order below. Record candidate identities, checks, limitations, and sign-off in the [release evidence](4.0.0-Release-Evidence.md). If any source, dependency, or artifact changes, repeat the affected checks before publication.

### 1. ▧ Confirm release scope and disposition feedback

- Review beta and RC reports, including reports outside GitHub. Resolve confirmed blockers and record deferred items. Match each [Ready for Release issue](https://github.com/WsprryPi/WsprryPi/issues?q=is%3Aissue+is%3Aopen+label%3A%22Ready+for+Release%22) to delivered behavior and acceptance evidence. Keep publication-dependent issues open.
- Decide which Standard Feld-Hell capabilities and qualification claims ship under [#444](https://github.com/WsprryPi/WsprryPi/issues/444). Keep unaccepted capabilities outside stable support claims.

### 2. ▧ Freeze the shared Pi/Pico control contract

- Review the authoritative WsprryPico schema, record its first stable release identifier and canonical digest, and transition the policy to released. Retain control major 1. Synchronize the Pi policy, generated contract, provenance, and companion checks.
- The RC.2.6 [vendored policy](../src/device_management/contract/control-policy.json) is still prerelease. Ordinary validation passed against Pico `0db1e1b6`, but stable validation failed. Follow the [shared control gate](README.md#shared-control-first-release-gate) in both repositories. Require the following check against the intended Pico checkout before tagging.

```sh
python3 -B scripts/generate_control_contract.py --source ../WsprryPico --check --stable-release
```

### 3. ▧ Publish and accept stable Pico firmware

- Reconcile the vendored revision with the intended Pico release source. Freeze the candidate and pass both production network and USB integration suites using the exact Pi/Pico pair. [Pico RC.4](https://github.com/WsprryPi/WsprryPico/releases/tag/v1.0.0-rc.4) is a prerelease.
- Publish the accepted stable Pico firmware. Verify board coverage, supported image selection, channel, checksums, and public downloads. Adopt the immutable published revision in WsprryPi and repeat both integration suites against that selection.

### 4. ⏳ Complete RP1 acceptance for [#412](https://github.com/WsprryPi/WsprryPi/issues/412)

- The [installer](../scripts/rp1_gpclk_dkms_install.py) selects [RP1 v2.0.5](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.5) at `39ee92fa4cbac10c5bfe265e050d597848a1b725`. Verify the published package, provenance, interfaces, and production selection. Document where the older [qualification metadata](rp1-qualification-lock.json) applies and where new evidence is needed.
- Follow the [RP1 dependency order](#rp1-dependency-order). Require the [drive-selection record](../docs/rp1-provider-acceptance.md) for GPIO4 and GPIO20 at 2, 4, 8, and 12 mA in the UI, CLI, and provider. Verify the provider tag and package digest and recheck the Pi commit and tree after the final freeze.
- Resolve the [#429](https://github.com/WsprryPi/WsprryPi/issues/429) handoff in #412. Verify that correction guidance explains internal chipset defaults, additional manual or Chrony correction, and how to avoid double application. Cite fixes and validation for provider-rejection exception containment and the eight-second finite-TONE failure. Two-second checks alone are insufficient. Track any remaining defect and resolve its release impact.

### 5. ⏳ Finalize the stable manual and release notes

- ▧ The documentation maintainer must complete the [Pico documentation cleanup](https://github.com/WsprryPi/WsprryPi-Docs/blob/devel/TODO.md#high-priority). Review `docs/Install/pico.md`, connection and USB-update instructions in `docs/User_Interface/Setup/Transmitter/index.md`, and linked setup pages. Replace prerelease pairings, candidate hashes, and image workarounds with verified stable firmware and Pi installation links. Preserve historical manuals, provenance, recovery procedures, and compatibility safeguards.
- Reconcile Pi 5 support, the RP1 pin, stable installation behavior, INI defaults, CLI examples, calibration, GPIO resolution and selector lifecycle, transmission and reconnect behavior, Spots, and logging. Review upgrade, backup, recovery, and rollback guidance for pre-4.0 and RC installations.
- Update the [cumulative release notes](4.0.0-Release-Notes.md) since 3.2.1. Replace the RC.1 opening with the stable installer below. Include support-bundle issue and invitation workflows, RP1 changes, backup reliability, hardware limits, and known issues. Complete editorial review.
- Build the exact manual revision with stable metadata. Review rendered pages, navigation, and links before publishing either the manual or Pi release. Check unpublished destinations against planned artifacts and verify the live links in step 9.

Proposed stable command for verification after `main` is integrated:

```bash
curl -fsSL https://raw.githubusercontent.com/WsprryPi/WsprryPi/refs/heads/main/scripts/install.sh | sudo env REPO_BRANCH=main bash
```

### 6. ▧ Reconcile main, freeze the candidate, and run regression checks

- Review [main and devel divergence](https://github.com/WsprryPi/WsprryPi/compare/main...devel), including the earlier merge reversal, PHP2Shell mitigation, installer fixes, and 3.2.1 maintenance changes. Preserve applicable fixes and verify stable update and binary selection behavior.
- Freeze the intended integration result. Record the Pi commit and tree, UI and supporting sources, companion revisions, package digests, and manual revision. Reconfirm the RP1 record against this exact source.
- Run full non-hardware CI, stable contract validation, both Pi/Pico integration suites, provider checks, installer and upgrade tests, ownership, migration, backup, restore, and interrupted recovery tests. Repeat affected desktop and mobile UI review since [#423](https://github.com/WsprryPi/WsprryPi/issues/423). Resolve actionable regressions and recheck them.
- Prepare the [four executable targets](Build%20Orchestration.md) for acceptance. Verify release identity, architecture, dependencies, checksums, and simulated version output.

### 7. ▧ Complete applicable target qualification

- Map existing evidence to the frozen candidate and identify gaps. Under separate hardware authorization, verify clean installation, upgrades from 3.x and an RC, settings retention, rollback, backup, and restore. Check both Pi 5 GPIO4 and GPIO20 routes independently, including restoration after reboot.
- Review representative legacy Pi GPIO, Si5351, and physical Pico network and USB operation against supported claims. Record applicable timing, output, and [direct PPS evidence](../docs/direct-pps-validation.md) and its limits. Obtain separate authorization for any necessary transmission or RF testing.

### 8. ▧ Build and publish v4.0.0

- Integrate the accepted result into `main`. Confirm its identity and repeat affected acceptance if it changed. Create the annotated `v4.0.0` tag and follow exact-tag CI through successful completion.
- Verify final ARMv6 and AArch64 executables for Bookworm and Trixie against accepted inputs. Generate `SHA256SUMS` and `publication-manifest.json`. Verify all six draft downloads, release metadata, and the installer opening.
- Coordinate stable manual and application publication. Publish v4.0.0 as the latest stable release.

### 9. ▧ Verify public delivery and close the release

- Download all six public assets and verify bytes, digests, and identities. Check the published command, `main` installer, stable channel selection, and all four production installer consumers.
- Verify the served [stable manual](https://pidocs.wsprrypi.net/stable/) matches the reviewed candidate and that installation, firmware, and section links resolve. Record exact Pi/Pico artifacts, documentation revision, commands, results, URLs, and reviewer sign-off. Keep the linked documentation TODO open on any mismatch.
- Close #412 only after application and manual publication, required checks, and target acceptance are verified. Close the documentation gate and applicable Ready for Release issues, reconcile branches, and complete the release record.

## Deferred work outside the stable gates

Track these separately unless explicitly added to v4.0.0 scope.

- [Signed APT hosting and enrollment](https://github.com/WsprryPi/WsprryPi/issues/491), Insights Forwarder packaging, automatic Insights installation, and cross-project pin review remain in the [feature backlog](../TODO.md).
- [Signed desktop distribution and notarization](https://github.com/WsprryPi/WsprryPi/issues/486), [optional dashboard HTTPS](https://github.com/WsprryPi/WsprryPi/issues/476), and [advanced scheduling research](https://github.com/WsprryPi/WsprryPi/issues/333).
- Documentation enhancements beyond accuracy and safe upgrade guidance, including expanded developer material, accessibility instructions, scheduler diagrams, and additional examples.
- Monitor the packaged ALSA rule and Linux power-LED device-link warnings separately. Neither affected RC.2.6 GPIO4 readiness.

<a id="rc24"></a>

## RC.2.4 release

- ✅ [Release notes](4.0.0-rc.2.4-Release-Notes.md) drafted with the pinned installer command. Local preflight builds from `136d29c1` reported `4.0.0-rc.2.4+136d29c1` for Bookworm and Trixie on ARMv6 and AArch64. Incremental builds used the cached RC.2.3 toolchains. Checksums, ELF targets, linked libraries, and simulated version output passed.
- ✅ Option B verified offline against Support Inbox `c57d2b7`. The Maintenance browser used a local HTTP fixture. The Pi HTTP backend and standalone SSH zipapp ran separately with synthetic trust and HTTPS doubles. Their captured issue requests and file pairs passed replay against the candidate Worker with local storage and mocked Dropbox. Both mixed-version directions refused issuance. The old empty request consumed no allowance, two valid requests succeeded, and a third was refused. The candidate package matched across macOS and Debian for both issue and invitation commands.
- ✅ Published [v4.0.0-rc.2.4](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-rc.2.4) from frozen commit `657852a1` after CI and four-target verification. Verified the published ARMv6 and AArch64 binaries for Bookworm and Trixie.
- ✅ Rebuilt the standalone SSH package from the tag and verified the hosted bytes. The LAN console and digest-pinned SSH package passed [live delivery and Mac inspection](../docs/support-bundle-private-intake.md#option-b-issue-upload-wire-contract) under signed policy generation 9. All issue allowances are closed.

## Earlier release records

✅ **RC.1 publication complete.** The six Beta 7 items below remain complete. The selected RC.1 cycle reuses published Pico RC.3 and RP1 1.0.0; it does not publish companions or qualify hardware.

- ✅ Current Pi/Pico software support, strict parsing, explicit image planning, operator guidance, local production carrier recipes, and submitted-source review.
- ✅ Release-note proofreading and AI Detector review through Grammarly; recommended editorial changes applied without changing protected terms.
- ✅ Freeze the RC.1 source and complete exact-tag CI, four-target exports, executable identity, dependency, and simulated smoke checks.
- ✅ Publish and verify the matching versioned Read the Docs manual.
- ✅ Verify the six draft assets, publish the prerelease, verify public bytes and all four production installer consumers, and record closeout.

Beta 1 acceptance, source identities, publication, and qualification limits remain in the [release evidence](4.0.0-Release-Evidence.md), [source inventory](4.0-Beta-1-Source-Inventory.json), and [candidate manifest](4.0-Beta-1-Candidate-Manifest.json).

RC.1 record: [WsprryPi 4.0 RC.1](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-rc.1), application `f88c951dcfcb03abf5cf236a02a2d9688ad49b57`, Pico RC.3 `b4e966797cf016f6b8ed873dbe638522fc4d81c7`, and RP1 `v1.0.0`. All nine exact-tag checks, four exports and simulated smoke checks, six-asset draft/public verification, four production installer consumers, and the versioned manual passed. ARMv6 dependency tracing used the documented emulator adapter. See the [RC.1 evidence](https://github.com/WsprryPi/WsprryPi/blob/0982b325044c4a913aa2fb9ac9252041cd61d5ec/release_tools/4.0.0-Release-Evidence.md#rc-1-publication). Final stable and hardware qualification remain separate.

Beta 7 record: [WsprryPi 4.0 Beta 7](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-beta.7), application source `3db74d7b5311d904a56f8b7ad0543bed4020e6df`, with published Pico RC.2 source `971f7bf9f8075d64ff086f777356bdd06c3d8b53` and unchanged published RP1 RC.2. All nine exact-source tag CI jobs, four executable exports, draft/public byte verification, and four production installer-consumer checks passed. The [versioned manual](https://wsprry-pi.readthedocs.io/v4.0.0-beta.7-docs.1/Install/beta7.html) and [release evidence](https://github.com/WsprryPi/WsprryPi/blob/0982b325044c4a913aa2fb9ac9252041cd61d5ec/release_tools/4.0.0-Release-Evidence.md#beta-7-publication) record the selected cycle and retained qualification limits. Companion releases were reused, not republished. Final stable acceptance remains separate.

<a id="completed-items"></a>

## Completed items from earlier cycles

1. ✅ **Increase Fleet capacity to 32 remote devices.** The shared limit covers runtime, persistence, API, UI, and documentation. Both Pi/Pico integration suites passed.
2. ✅ **Prepare, integrate, validate, and publish the selected RP1 RC.** Record the selected version and immutable source revision; accept the exact provider candidate in WsprryPi before provider publication, and verify the published artifacts and their identities.
3. ✅ **Prepare, integrate, validate, and publish the selected Pico RC.** Record the selected version and immutable source revision, validate the intended Pi/Pico source pair, and verify the published firmware artifacts.
4. ✅ **Pin and validate WsprryPi against the published RP1 RC.** Pin the explicitly selected version and immutable source revision, verify artifact identities, and complete affected consumer integration checks.
5. ✅ **Pin and validate WsprryPi against the published Pico RC.** Use the selected RC's immutable source revision and complete both required actual Pi/Pico network and USB integration suites against the intended sources.
6. ✅ **Validate the final WsprryPi candidate, publish its beta and documentation, and verify public downloads.** Record exact application, companion, and documentation revisions and artifact checksums. Both companion-consumption gates must pass before publication; changed inputs require affected checks to be repeated. Verify public artifact identities and served documentation.

Steps 2–6 form a reusable release cycle. RP1 and Pico preparation may proceed independently; each publication requires its own accepted candidate. Keep the completed cycle's evidence and identities when starting a new cycle, and reset statuses only for the newly selected cycle. Publication requires explicit release authorization.

## Completed documentation hosting follow-up

- ✅ **Operator-documentation custom-domain TLS ([#468](https://github.com/WsprryPi/WsprryPi/issues/468)).** Completed December 20, 2026. The approved canonical WsprryPi manual is [pidocs.wsprrypi.net](https://pidocs.wsprrypi.net/); its DNS-only CNAME points to `readthedocs.io`, with TLS provisioned and renewed by Read the Docs/Cloudflare. The existing RTD domain and legacy `/en/` aliases redirect to the canonical host while preserving version routing. The prior punchlist item 15 was no longer present in the current punchlist; this entry records its disposition without changing release gates. The ecosystem [documentation nexus](https://docs.wsprrypi.net/) is hosted separately as a Cloudflare Worker serving static assets. [Production verification](https://github.com/WsprryPi/Documentation-Nexus/actions/runs/50664325987) passed independent DNS, HTTPS, canonical/legacy HTTP and HTTPS redirects, stable/latest/published beta.6 routes, representative CSS and internal pages, and the other three project roots. [Handbook validation](https://github.com/WsprryPi/WsprryPi-Docs/actions/runs/50664133014) passed after the repository README reference update. No release, application transport, transmitter, or manual-version policy changed. See the issue for certificate-chain evidence, deployment verification, and limitations.

## RP1 dependency order

For future changes, preserve the provider/consumer sequence: prepare the exact provider candidate, accept it in WsprryPi, integrate accepted changes in both repositories, freeze and publish the provider, adopt the published artifacts, and validate affected production integration before application release. Changed candidates require updated identities and affected requalification. Require the [drive-selection acceptance record](../docs/rp1-provider-acceptance.md) for both routes in the prepublication review and again for the package pinned by the selected Pi release. Verify the record's Pi commit and tree against the release UI and executable sources and its provider tag and package digest against the selected artifact. See the [published-release contract](../docs/rp1-gpclk-dkms-installation.md#published-releases) and [release evidence](4.0.0-Release-Evidence.md) for existing acceptance and its limits. Software tests do not establish physical or RF qualification.

This punchlist does not authorize implementation, issue edits, cross-repository writes, hardware or service operations, commits, pushes, or publication.
