# Wsprry Pi Release Punchlist

- ✅ Verified [support submission alignment](../docs/development/support-submission-qualification.md), immutable SSH publication, and both manual pins. Service activation remains separate.

Next release note — In Maintenance, use an eligible issue number for an initial bundle. For a follow-up, start a fresh bundle and choose a private PIN even if you already have an issue. Over SSH, use `--invitation` without an issue number.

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

Status key: ✅ Complete · ⏳ In progress · ▧ Not started

Latest completed cycle: [WsprryPi 4.0 RC.1](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-rc.1), application `f88c951dcfcb03abf5cf236a02a2d9688ad49b57`, Pico RC.3 `b4e966797cf016f6b8ed873dbe638522fc4d81c7`, and RP1 `v1.0.0`. All nine exact-tag checks, four exports and simulated smoke checks, six-asset draft/public verification, four production installer consumers, and the versioned manual passed. ARMv6 dependency tracing used the documented emulator adapter. See the [RC.1 evidence](4.0.0-Release-Evidence.md#rc-1-publication). Final stable and hardware qualification remain separate.

Previous completed cycle: [WsprryPi 4.0 Beta 7](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-beta.7), application source `3db74d7b5311d904a56f8b7ad0543bed4020e6df`, with published Pico RC.2 source `971f7bf9f8075d64ff086f777356bdd06c3d8b53` and unchanged published RP1 RC.2. All nine exact-source tag CI jobs, four executable exports, draft/public byte verification, and four production installer-consumer checks passed. The [versioned manual](https://wsprry-pi.readthedocs.io/v4.0.0-beta.7-docs.1/Install/beta7.html) and [release evidence](4.0.0-Release-Evidence.md#beta-7-publication) record the selected cycle and retained qualification limits. Companion releases were reused, not republished. Final stable acceptance remains separate.

<a id="saved-items"></a>

## Completed items

1. ✅ **Increase Fleet capacity to 32 remote devices.** The shared limit covers runtime, persistence, API, UI, and documentation. Both Pi/Pico integration suites passed.
2. ✅ **Prepare, integrate, validate, and publish the selected RP1 RC.** Record the selected version and immutable source revision; accept the exact provider candidate in WsprryPi before provider publication, and verify the published artifacts and their identities.
3. ✅ **Prepare, integrate, validate, and publish the selected Pico RC.** Record the selected version and immutable source revision, validate the intended Pi/Pico source pair, and verify the published firmware artifacts.
4. ✅ **Pin and validate WsprryPi against the published RP1 RC.** Pin the explicitly selected version and immutable source revision, verify artifact identities, and complete affected consumer integration checks.
5. ✅ **Pin and validate WsprryPi against the published Pico RC.** Use the selected RC's immutable source revision and complete both required actual Pi/Pico network and USB integration suites against the intended sources.
6. ✅ **Validate the final WsprryPi candidate, publish its beta and documentation, and verify public downloads.** Record exact application, companion, and documentation revisions and artifact checksums. Both companion-consumption gates must pass before publication; changed inputs require affected checks to be repeated. Verify public artifact identities and served documentation.

Steps 2–6 form a reusable release cycle. RP1 and Pico preparation may proceed independently; each publication requires its own accepted candidate. Keep the completed cycle's evidence and identities when starting a new cycle, and reset statuses only for the newly selected cycle. Publication requires explicit release authorization.

## Completed documentation hosting follow-up

- ✅ **Operator-documentation custom-domain TLS ([#468](https://github.com/WsprryPi/WsprryPi/issues/468)).** Completed December 20, 2026. The approved canonical WsprryPi manual is [pidocs.wsprrypi.net](https://pidocs.wsprrypi.net/); its DNS-only CNAME points to `readthedocs.io`, with TLS provisioned and renewed by Read the Docs/Cloudflare. The existing RTD domain and legacy `/en/` aliases redirect to the canonical host while preserving version routing. The prior punchlist item 15 was no longer present in the current punchlist; this entry records its disposition without changing release gates. The ecosystem [documentation nexus](https://docs.wsprrypi.net/) is hosted separately as a Cloudflare Worker serving static assets. [Production verification](https://github.com/WsprryPi/Documentation-Nexus/actions/runs/50664325987) passed independent DNS, HTTPS, canonical/legacy HTTP and HTTPS redirects, stable/latest/published beta.6 routes, representative CSS and internal pages, and the other three project roots. [Handbook validation](https://github.com/WsprryPi/WsprryPi-Docs/actions/runs/50664133014) passed after the repository README reference update. No release, application transport, transmitter, or manual-version policy changed. See the issue for certificate-chain evidence, deployment verification, and limitations.

## Future final 4.0 stable release gate

These requirements apply to a future stable release, not to completion of this punchlist. Final stable publication remains a separate gate: address Beta feedback, accept the exact final candidate, repeat affected implementation, operator-documentation, UI, packaging, and applicable runtime checks, and complete [#412](https://github.com/WsprryPi/WsprryPi/issues/412) at its proper publication boundary. Beta acceptance does not establish final stable readiness.

- ▧ **Remove Pico prerelease setup guidance before stable publication.** Owner: documentation/release maintainer. Follow the [Pico documentation cleanup gate](https://github.com/WsprryPi/WsprryPi-Docs/blob/devel/TODO.md#high-priority) for the stable release's documentation candidate. Review `docs/Install/pico.md`, the active Pico connection and USB-update sections in `docs/User_Interface/Setup/Transmitter/index.md`, and directly linked current setup references in WsprryPi-Docs.

  - **Before publication:** remove beta/RC version-pairing guidance, raw candidate hashes, and prerelease-only image-selection workarounds from the active stable instructions. Use the verified supported stable Pico image/channel and the intended stable Pi installation links; do not label an unavailable or incompatible image as stable. Build the exact manual candidate with its intended stable-version metadata and review the rendered pages, navigation, and link targets. Complete this review before publishing either the final stable Pi release or its manual. Validate unpublished release destinations against the intended artifacts and publication plan; a not-yet-public destination is not a completed public-link check.
  - **Publication closeout:** verify the served stable manual contains the reviewed changes and its installation, firmware, and section links resolve. Close this item and the linked documentation TODO only after that check. Record the documentation revision, selected stable Pi/Pico artifact identities, validation commands/results, served URLs, and reviewer sign-off in the existing release evidence. Changed candidate inputs require renewed affected review before publication; a served mismatch leaves closeout open.

  Preserve historical versioned manuals, release/install records, exact artifact provenance, compatibility safeguards, and required recovery procedures. This gate does not authorize publication or change runtime compatibility policy.

## RP1 dependency order

For future changes, preserve the provider/consumer sequence: prepare the exact provider candidate, accept it in WsprryPi, integrate accepted changes in both repositories, freeze and publish the provider, adopt the published artifacts, and validate affected production integration before application release. Changed candidates require updated identities and affected requalification. Require the [drive-selection acceptance record](../docs/rp1-provider-acceptance.md) for both routes in the prepublication review and again for the package pinned by the selected Pi release. Verify the record's Pi commit and tree against the release UI and executable sources and its provider tag and package digest against the selected artifact. See the [published-release contract](../docs/rp1-gpclk-dkms-installation.md#published-releases) and [release evidence](4.0.0-Release-Evidence.md) for existing acceptance and its limits. Software tests do not establish physical or RF qualification.

This completed punchlist does not authorize implementation, issue edits, cross-repository writes, hardware or service operations, commits, pushes, or publication.
