# RP1 Phase 2 third corrective return and independent reassessment

> **Mandatory Codex instructions for both repositories. Copy this entire block into every implementation plan, phase handoff, and Codex prompt for this work.**
>
> **Ruthlessly simplify. Remove complexity. Do not move it around. Apply deterministic behavior by force, not finesse.** Set the required state directly. Give each operation one owner and one path. Delete superseded code in the same change. Do not hide it in another script, module, package, service, or repository. Name what disappears and count the net change across both repositories. A smaller wrapper around the same machinery fails this requirement.
>
> **Keep releases independent in every phase.** Apply TODO item 2 wherever this work touches a dependency. Allow Insights, RP1-GPCLK-DKMS, WsprryPico, picotool, and other components to release and upgrade without a WsprryPi release while interfaces remain compatible. Remove redundant version pins, release manifests, and coordinated release requirements as encountered. Keep or add a constraint only to prevent a demonstrable incompatibility or ensure artifact integrity. State the specific reason for each. Do not build a replacement dependency management system. The publication order in section 8 applies only to the initial transition.

Work in `/Users/lbussy/GitHub/WsprryPi`.

Independently reassess the complete cumulative RP1 implementation, all three corrective assignments, and the final committed corrections described below.

Challenge every claim. Reproduce the original deficiencies and verify the corrected behavior independently. Expand the assessment beyond the supplied examples.

Preserve the approved resident two-module architecture and Phase 1 independence.

Keep Phase 2 open pending native lifecycle and physical validation. Do not begin Phase 3.

## 1. Authority and required reading

Read both repositories’ applicable AGENTS.md files, licensing policies, WsprryPi TODO items 1 and 2, and the following documents.

- `/Users/lbussy/GitHub/WsprryPi/docs/development/orchestration-simplification.md`
- `/Users/lbussy/GitHub/WsprryPi/docs/development/orchestration-phases-1-2-return.md`
- `/Users/lbussy/GitHub/WsprryPi/docs/development/orchestration-phase-2-corrective-handoff.md`
- `/Users/lbussy/GitHub/WsprryPi/docs/development/orchestration-phase-2-corrective-return.md`
- `/Users/lbussy/GitHub/WsprryPi/docs/development/orchestration-phase-2-second-corrective-handoff.md`
- `/Users/lbussy/GitHub/WsprryPi/docs/development/orchestration-phase-2-second-corrective-return.md`
- `/Users/lbussy/GitHub/WsprryPi/docs/development/orchestration-phase-2-third-corrective-handoff.md`
- `/Users/lbussy/GitHub/RP1-GPCLK-DKMS/engineering/development/orchestration-phases-1-2-handoff.md`

Read the current RP1 module, lifecycle, route, runtime update, output, versioning, packaging and release contracts alongside the operator guidance.

Verify physical paths, remotes, branches, history, nested instructions, staged changes and working trees before relying on any result.

The review is offline. Inspect all commands before execution.

Do not access targets, install packages, run native DKMS transactions, operate services, change configuration, load modules, apply overlays, operate GPIO, generate clocks, submit DMA, key transmitters or produce RF.

Do not modify RP1 or another sibling repository. Return implementation deficiencies to RP1 with concrete reproduction steps. Do not compensate for them in WsprryPi.

Do not stage, commit, merge, push, tag, create pull requests, create hosted drafts or publish anything.

## 2. Exact corrected source identity

| Input | Identity |
|---|---|
| WsprryPi checkout | `/Users/lbussy/GitHub/WsprryPi` on `devel` |
| WsprryPi HEAD immediately before this handoff | `e1bb2d3bd0bd1f55c70483652831c7a86946568d` |
| WsprryPi product baseline | `ef6552330549f28c92a588c4e5068bbeda2a3aee` |
| RP1 checkout | `/Users/lbussy/GitHub/RP1-GPCLK-DKMS` on `codex/rp1-independent-runtime` |
| Original RP1 baseline | `71ea451fcae9047b3bd14296b907166232f0e37d` |
| Original implementation | `58c987a4512611288191558fb47fbb37683883e2` |
| First correction | `a70b5a878133daa6e52dfee1ee7850aa06bd4749` |
| Reviewed second correction and sole parent | `1c4dcd5ca431b4a248d97641dff96bd7b8c66edd` |
| Parent tree | `9fdc1dc076aaf16c280339d6d2c5f98efc1b06d0` |
| Third correction, local project commit | `14841f08b0441ffff5423502c76478fdb1afc329` |
| Corrected project tree | `30a5fecdb1efb3c71f9ecc390307b9e54c8e4510` |

The final assessment found further cleanup evidence gaps after the first rehearsal. Use only this committed source and the fresh evidence below. The earlier temporary fixture `20ab5ddb76d1e14bc4693fbd307f0ec6b7c9096d` is superseded. No patch application or further project commit is required.

Both remotes use their canonical WsprryPi organization HTTPS URLs. The original untracked RP1 assignment remains excluded. Preserve WsprryPi’s plan edits and five existing untracked orchestration documents. Some required reading is local to these checkouts. Verify that the WsprryPi handoff commit changes only this file. Nothing was pushed.

### Binary full-index patch SHA-256

| Comparison | SHA-256 |
|---|---|
| Parent to corrected commit | `e0cf10e15aeffa489bf16f3b29c619d2c2f3cf61457dedc73e7416ca8f3c652a` |
| Original baseline to corrected commit | `783d77f5edf73883800cf8715c14f109a517066779a31f0786533fc3ce917a03` |
| Original baseline to reviewed parent | `7df0abf984f5d8ba98bd2f874a0405eae02a87ecaef37ff501a9d23b790078ec` |

### Corrected file inventory

| File | Added | Deleted |
|---|---:|---:|
| `engineering/contracts/route-manager.md` | 3 | 1 |
| `engineering/operations/package-lifecycle.md` | 16 | 0 |
| `scripts/package_preflight.py` | 10 | 3 |
| `tests/check_debian_packaging.py` | 6 | 0 |
| `tests/check_independent.py` | 18 | 0 |
| `tests/check_package_lifecycle.py` | 101 | 20 |
| `tests/package_lifecycle_linux.py` | 19 | 28 |
| `tests/package_upgrade_linux.py` | 15 | 20 |
| `tools/lifecycle_coverage.py` | 83 | 53 |
| **Total** | **271** | **125** |

No kernel implementation, canonical UAPI, overlay source, product version or station implementation changed in this correction.

## 3. Third corrective findings

### GPIO provider framing

Confirmed on the parent and corrected. For each property use fresh `Tests` fixtures from `tests/check_independent.py`, call `live(1)` and `live(2)` and replace `node.parent/'gpio/compatible'`. Invoke status and upgrade admission independently, then trusted REMOVE.

| Property | Parent | Corrected |
|---|---|---|
| `b'raspberrypi,rp1-gpio'` | Accepted | Refused |
| `b'other\0raspberrypi,rp1-gpio'` | Accepted | Refused |
| `b'raspberrypi,rp1-gpio\0fallback\0'` | Accepted | Accepted |

All eight invalid decisions changed to refusal. All four positive decisions remained accepted. Trusted REMOVE returned route zero in every reproduction fixture.

`scripts/package_preflight.py` uses `dt_strings()` to require nonempty, NUL-terminated entries through the last string. The existing `verify_route()` retains provider membership, uniqueness, bus, pinctrl, endpoint and device checks. Valid fallback entries work on either side of the RP1 identity. The kernel retains actual resource and topology validation through `single_available_compatible()` and `single_rp1_present()`.

Permanent regressions cover absent properties, malformed first and subsequent strings, unterminated fallback, empty leading and interior entries, valid lists, disabled, duplicated, misplaced and unrelated providers, and trusted shutdown on both routes.

The parent also accepted unterminated root `model` and `compatible` properties as an inactive synthetic A+ target. Both now fail. Board policy uses the same parser and requires one model string. Existing board and SoC policy remains in force.

### DKMS registration and source attribution

Confirmed on the parent and corrected. Capture the first valid case 17 input in `CoverageTests.test_upgrade_admission`. Deep-copy the complete value separately for each mutation to preserve shared references. Replace `steps[0]['after']['dkms']` or `steps[4]['after']['dkms']` with the following two lines.

```text
rp1-gpclk-dkms/9.9.9, 6.18.50+rpt-rpi-2712, aarch64: installed
rp1-gpclk-dkms/9.9.9, 6.18.50+rpt-rpi-2712, aarch64: installed
```

For the third challenge set `steps[4]['after']['sourceTrees']` to `['/usr/src/rp1-gpclk-dkms-2.0.0-0']`.

All three received `real-dpkg-dkms` credit with expected state `installed` on the parent. All three now fail. These are synthetic challenges. The evidence-class label describes the matrix obligation and supplies no native evidence by itself.

### Native formats and shared validation

The installed `/usr/sbin/dkms` formatter in the offline AArch64 image emits `package/version, kernel, architecture: installed`, the corresponding `built` state and `package/version: added`. It appends diagnostics for missing or differing modules. The inspected formatter is in `native-format`. The architecture belongs to the maintained test image. No product dependency on a DKMS release was added.

The runner and host share `state_is()` and `installed_build()` in `tools/lifecycle_coverage.py`. Configured-state evidence requires successful package and DKMS queries, the exact Debian version, exactly one product-version source tree and the exact multiset of native registrations. Both expected module paths per kernel must carry the product version, matching kernel vermagic and a well-formed installed SHA-256. The consumer must identify its controller interlock and dependency without autoload aliases. The runner checks that source paths are directories without symlink substitution.

The comparison permits reordered registrations, supported module compression and legitimate Debian revision changes. It rejects missing, repeated or additional kernels, stale versions, mixed registrations, foreign names, wrong architecture, built-only or weak installations, warnings, missing or extra sources, incorrect package versions, query failures, wrong paths, duplicate paths, invalid module metadata and contradictory transitions. Hash syntax alone cannot authenticate module content. The runner separately records file and ELF digests, and actual installation still requires native validation.

The shared check replaces two substring counts, the upgrade-only disk validator, duplicate kernel lists, separate failure counts, imported version-global mutations, redundant post-install snapshots and the separate predecessor-source absence assertion. The upgrade runner passes explicit successor and packaging-revision identities. It checks initial installation, repeat, same-version replacement, helper repair, upgrade, reinstallation and retry.

Additional challenges exposed false credit for installed, one-kernel, predecessor, failed removal, failed build, partial rollback and failed predecessor removal observations. All seven are refused. The validator distinguishes added, built, retained installed and absent states. Verify actual failure prefixes during native qualification.

### Final adversarial review of rollback and cleanup

The initial rehearsal still allowed omission of either intermediate purge and treated a half-configured package as absent. With the 13-step predecessor fixture, remove step 6 or 10 independently, or substitute `iF  3.0.0-1` after cleanup. The earlier validator credited all eight obligations. The committed validator requires the ordered chain, continuous snapshots, the correct rollback and successor archives, the named retry and purge commands, and successful cleanup.

A read-only `LC_ALL=C dpkg-query` in the isolated image verified the named missing-package diagnostic and exit 1. Unexpected query failures and partial configurations cannot prove absence. Removal may leave a matching Debian configuration record. Purge must clear it. Recheck this distinction with actual native transactions, including the packaging revision.

The permanent test now uses the full predecessor matrix without patching out other rules. The following valid synthetic observations passed.

| Case | Observation |
|---|---|
| 17 | Supported version-changing upgrade |
| 18 | Successor clean installation |
| 19 | Direct downgrade refusal |
| 56 | Failed predecessor rollback |
| 57 | Exact rollback retry |
| 58 | Restored predecessor |
| 66 | Failed owning predecessor removal |
| 67 | Successor installation after cleanup |

The separate `whole.py` challenge serializes and reloads the fixture to remove shared references. It rejected 39 individual DKMS, source and query corruptions across all 13 steps and 12 omitted, failed, residual or substituted cleanup challenges. Shared transitions do not count as separate native executions.

## 4. Reassessment of previous corrections

### Second corrective assignment

The fresh offline reproduction refused all 30 orphan pinctrl challenges, three alias/status challenges and twelve provider challenges. The compiled controller harness passed initialization, route-operation and fault-interlock tests.

The command trace reached simulated upgrade only after valid admission. Refusal, an incorrect `same` transition, changed predecessor snapshot, changed admitted archive, substitution before private copy and a wrong module path all stopped before upgrade. The wrong path now stops at initial predecessor validation. Preserve the private incoming copy, digest checks, extracted helper, controlled foreign overlay and admission sequence.

The rollback matrix describes inactive overlays under `/usr/lib`. Runtime overlays remain embedded in the controller. The native harness checks for unexpected boot overlay copies.

### First corrective assignment

#### Trusted endpoint identity

Require the named misc-device identity, major 10, correct minor, root ownership, mode 0600, distinct administration and clock devices, and descriptor verification after opening the administration endpoint.

Package inspection must remain read-only and must not open the devices.

Review malformed or missing sysfs identity, substituted descriptors, symlinks, foreign major/minor, wrong ownership and unsafe modes.

#### Installation ordering

Clean absence and a verified byte-identical standalone repeat have no outgoing version-changing mutation requiring an external guard.

A different standalone version requires external incoming admission before invoking APT or dpkg. The outgoing prerm can remove the existing DKMS registration before incoming preinst runs.

The supported administrative operation uses the authenticated incoming Debian archive.

```sh
work=$(mktemp -d)
dpkg-deb -x "$deb" "$work"
python3 -I "$work/usr/libexec/rp1-gpclk-dkms/package_preflight.py" \
  unpack --package "$deb"
```

These are lifecycle instructions for inspection only during this review.

Require the expected permitted transition and revalidate the exact bytes before installation. Preserve refusal, ownership and recovery boundaries.

#### Route status and activation

Cross-check controller response, active route parameter, effective endpoint, pinctrl children, named devices, running pair and repeated controller readback.

`rebootRequired=false` compares the running modules’ GNU build notes against staged modules for the running kernel.

It cannot establish boot activation, effective configuration, lease ownership, safety or permission to transmit.

#### Managed transition

The old 2.0.6-1 outgoing prerm uses the installed removal guard before version-changing replacement. Only an exact Debian version repeat skips that check.

The managed WsprryPi core dependency below `3~` prevents ordinary installation of the independent driver.

The old removal facade automatically confirms APT removal. Stop if simulation proposes changing other packages.

For separately authorized disposable station retirement, verify installed support for the client-owned procedure before any effects.

1. Disable transmission and confirm safe idle state.
2. Preserve authenticated provider client, matching requirements, recovery inputs and service evidence.
3. Use the owning enrollment operation `remove-station --prepare-rp1`.
4. Confirm station retirement, route and lease release, no daemon restart and safe output.
5. Repeat provider-removal simulation.
6. Only when removal is provider-only, use the retained authenticated provider client with `remove --remove true`.
7. Require verified absence before fresh installation.

Source support exists in WsprryPi, including commit `63b20f12`. Availability of that procedure in the installed station remains unverified.

Do not force dependencies, edit installed scripts, bypass preflight or start standalone preparation against the dependent station.

## 5. Cumulative architecture and simplification review

Retain the two resident kernel modules.

- `rp1_route_controller` owns route administration and embedded overlay lifetime.
- `rp1_gpclk_dkms` owns clock endpoint behavior, exclusive leases, bounded execution and cleanup.
- Debian owns package payload and administration files.
- DKMS owns the disk registration and both built modules.
- The boot unit requests the neutral pair.
- Applications own route preference, transmission policy and operator workflow.

The cumulative implementation removes the managed provider facade, separate runtime binding and bundle deployment, application discovery, station overrides, inhibition witnesses, deployment receipts, runtime restoration machinery, route-manager socket and service, route client, and independent first-install enrollment helper.

Confirm that equivalent machinery was not relocated.

Retained checks have specific purposes.

| Constraint | Reason |
|---|---|
| Canonical UAPI layout and identity | Prevent incompatible ioctl interpretation |
| Internal pair identity | Prevent mixed controller and clock builds |
| Running interface compatibility | Reject unsupported new work while preserving shutdown |
| Route allowlist and live device evidence | Prevent conflicting or unattributable route ownership |
| DT framing and exact lifecycle identities | Reject malformed provider evidence and stale or foreign builds |
| Administrator device ownership | Prevent substituted administrative or clock endpoints |
| Package receipt, source attribution and checksums | Establish artifact integrity and attributable ownership |
| External incoming admission | Protect outgoing disk state before version-changing prerm |
| Kernel, header, signing and compression validation | Reject unsupported native build and loading conditions |
| Managed predecessor retirement | Respect already-installed outgoing behavior and client dependencies |
| Exact synthetic versions and header fixtures | Reproduce defined validation conditions |

No new WsprryPi, Insights, Pico or picotool release dependency was introduced.

Review remaining original ABI and device-tree `wsprrypi` names separately from actual station dependencies. Residue checks protect foreign ownership. They must not become adoption or orchestration paths.

### Incremental and cumulative accounting

| Category | Added since parent | Deleted since parent | Net | Added since baseline | Deleted since baseline | Net |
|---|---:|---:|---:|---:|---:|---:|
| RP1 implementation | 10 | 3 | +7 | 448 | 10,866 | −10,418 |
| RP1 tests and fixtures | 242 | 121 | +121 | 844 | 11,240 | −10,396 |
| RP1 documentation | 19 | 1 | +18 | 438 | 2,878 | −2,440 |
| WsprryPi product | 0 | 0 | 0 | 0 | 0 | 0 |
| **Combined product** | **271** | **125** | **+146** | **1,730** | **24,984** | **−23,254** |

The reviewed parent reduced the product by 23,400 lines. The final correction adds 146 net lines, including seven production lines. The cumulative comparison spans 126 paths. Tests include the lifecycle matrix and coverage helper. Markdown is documentation. Remaining tracked changes are implementation.

Count the prior 853-line WsprryPi handoff and this return separately as administrative material. Existing plan edits and untracked prompts remain excluded. This return adds 725 lines. Including this return, the incremental two-repository change is +871 lines. Including both committed handoffs, the cumulative change is −21,676 lines.

## 6. Client interfaces and future WsprryPi impact

### Independent RP1 entry points

| Entry point | Semantics |
|---|---|
| `/usr/sbin/rp1-route status` | Read trusted controller and live route state |
| `/usr/sbin/rp1-route gpio4` | Select GPIO4 from verified neutral state |
| `/usr/sbin/rp1-route gpio20` | Select GPIO20 from verified neutral state |
| `/usr/sbin/rp1-route remove` | Remove an existing route after clients close |
| `/dev/rp1-route-admin` | Root-only fixed administration ioctl |
| `/dev/rp1-gpclk` | Root-only canonical clock UAPI |
| `/usr/libexec/rp1-gpclk-dkms/package_preflight.py` | Driver package and platform guard |
| `rp1-gpclk-boot.service` | Neutral boot loading |

Route 0 is neutral, route 1 is GPIO4, and route 2 is GPIO20.

Zero command exit returns JSON. Nonzero exit requires inspection because an effect may already have completed.

Verify `session`, `generation`, `overlay`, `error`, `route`, `flags`, and the additional running-pair, reboot and inhibition observations for status and selection.

Do not retry a failed effect blindly.

Consumers must preserve STOP, bounded drain, terminal observation, RELEASE and close when compatibility or new-work admission fails.

### WsprryPi caller inventory

Recheck these locations against current source before subsequent implementation.

| Location | Existing dependency |
|---|---|
| `debian/control:16` | Managed provider version bounds |
| `debian/test_package.py:239` | Version-bound assertions |
| `debian/provision.py:187` | Installed driver policy query |
| `scripts/maintainer/accept_rp1_release.py:156` | Removed lifecycle facade |
| `scripts/rp1_gpclk_dkms_install.py:33,294–310,526,706` | Provider lifecycle operations |
| `scripts/runtime_reconcile.py:32,247,607,1556` | Runtime orchestration |
| `scripts/install_runtime_reconcile.py:17–24` | Reconciliation installation |
| `scripts/apt_enrollment.py:42,324,1963,2599–2727,2976` | Admission and managed retirement |
| `src/rp1_gpclk_route_service.cpp:25,46,564` | Removed route-manager socket |
| `scripts/install_ownership.py:101` | Managed ownership |
| `scripts/rp1_qualification.py:26` | Provider qualification |
| `scripts/collect-support-bundle.sh:18` | Managed diagnostics |

Identify future changes without implementing them during this review.

## 7. Reproducible evidence

Use `/private/tmp/rp1-third-final.5KQ2vR/`. This is temporary evidence. Verify the inventory before executing helpers. If it expires, rebuild from the exact commit using the repository’s offline tests, Debian rules and release scripts. Reconstruct the challenges in section 3. Missing evidence cannot establish a pass.

| Evidence | Relative paths |
|---|---|
| Identity | `commit`, `source.sha256`, `fix.patch`, `cumulative.patch` |
| Accounting | `incremental.tsv`, `cumulative.tsv` |
| Reviewed parent and correction | `extra_checks.py`, `before`, `extra_checks.log` |
| Extra board and state challenges | `more.py`, `more.before`, `more.log` |
| Full rollback and cleanup challenge | `whole.py`, `whole.log` |
| DKMS formatter | `native-format` |
| Previous adversaries | `repro.py`, `challenge.py`, `adversary.py`, `sequence.py` and matching logs |
| Focused checks | `local.sh`, `local.log` |
| Documentation | `docs.log`, `handbook/` |
| Full Linux suite | `validated.log` |
| Direct package builds | `debs.log`, `debs/a/`, `debs/b/` |
| Extracted package and expanded scripts | `debs/unpack/`, `debs/unpack/DEBIAN/` |
| Receipt and ELF checks | `inspect_payload.py`, `payload.log` |
| Built modules | `debs/6.18.50+rpt-rpi-*/`, `module-sha256.txt` |
| Release reconstructions | `validated/assets/`, `replay/assets/` and each parent’s `validation.json` |
| Reconstruction | `prepare.sh`, `run.sh`, `compare.sh`, `verify.py` |
| Draft notes | `release-notes.md` |

### Verify identity before review

Run only the three shell blocks in section 7 in the same Bash session. Stop on any mismatch. All 67 listed evidence entries passed verification.

```sh
set -eo pipefail
cd /Users/lbussy/GitHub/RP1-GPCLK-DKMS
E=/private/tmp/rp1-third-final.5KQ2vR
B=71ea451fcae9047b3bd14296b907166232f0e37d
H=14841f08b0441ffff5423502c76478fdb1afc329
git status --short --branch
git remote -v
git log -5 --oneline
test "$(git branch --show-current)" = codex/rp1-independent-runtime
test "$(git rev-parse HEAD)" = "$H"
test "$(git show -s --format=%P HEAD)" = 1c4dcd5ca431b4a248d97641dff96bd7b8c66edd
test "$(git rev-parse HEAD^{tree})" = 30a5fecdb1efb3c71f9ecc390307b9e54c8e4510
git diff --quiet HEAD --
git diff --cached --exit-code
git diff HEAD^ HEAD --check
git diff "$B" HEAD --check
test "$(shasum -a 256 "$E/evidence.sha256" | cut -d' ' -f1)" = 6c89f8de916c817eebf03e1bc1c80fc4674559e40c346e9865247ccc7d795ceb
(cd "$E" && shasum -a 256 -c evidence.sha256)
test "$(cat "$E/commit")" = "$H"
git diff HEAD^ HEAD --binary --full-index | cmp - "$E/fix.patch"
git diff "$B" HEAD --binary --full-index | cmp - "$E/cumulative.patch"
git diff HEAD^ HEAD --numstat | cmp - "$E/incremental.tsv"
git diff "$B" HEAD --numstat | cmp - "$E/cumulative.tsv"
git apply --reverse --check "$E/fix.patch"
shasum -a 256 -c "$E/source.sha256"
```

### Reproduce the findings

Inspect the fixtures and commands first. `sequence.py` executes the predecessor function with temporary paths and command doubles. `whole.py` exercises attribution without running package transactions. Do not execute either native lifecycle runner.

```sh
cat "$E"/{extra_checks,more,whole,repro,challenge,adversary,sequence}.py
T=$(mktemp -d /private/tmp/rp1-third-review.XXXXXX)
mkdir "$T/base"
git archive HEAD^ | tar -xf - -C "$T/base"
(cd "$T/base" && python3 -B "$E/extra_checks.py") | cmp - "$E/before"
(cd "$T/base" && python3 -B "$E/more.py") | cmp - "$E/more.before"
for t in extra_checks more whole repro challenge adversary sequence; do
  PYTHONPATH=tests python3 -B "$E/$t.py" | cmp - "$E/$t.log"
done
for t in check_debian_packaging check_independent check_runtime_controller check_package_lifecycle arm_compat check_spdx check_doc_links; do
  python3 -B "tests/$t.py"
done
```

### Independently reconstruct the committed source

Inspect the dispatcher, release fixtures, package rules, builders, validators and supplied helpers. The existing image must match the inspected digest. Use nonroot disposable containers with `--pull never`, `--network none`, `--cap-drop ALL`, fresh work directories and no host system or device mounts. The documentation build uses the existing sibling Python environment read-only.

```sh
test "$(docker image inspect rp1-package-lifecycle:current --format '{{.Id}}')" = sha256:533758c21afa2bb719702416d6d7ad601cde3a2a17e7e460dcdf482b87598ab3
cat "$E"/{prepare,run,compare}.sh "$E"/{verify,inspect_payload}.py
cat "$E/validated/test.sh" "$E/replay/check.sh" "$E/debs/build.sh"
R=$(mktemp -d /private/tmp/rp1-third-replay.XXXXXX)
bash "$E/prepare.sh" "$R"
bash "$R/run.sh" validated
bash "$R/run.sh" replay
bash "$R/run.sh" debs
bash "$R/compare.sh"
diff -qr "$E/replay/assets" "$R/replay/assets"
cmp "$E/replay/validation.json" "$R/replay/validation.json"
cmp "$E/module-sha256.txt" "$R/module-sha256.txt"
(
  cd "$R/validated/src"
  PYTHONDONTWRITEBYTECODE=1 make docs-check DOCS_PYTHON=/Users/lbussy/GitHub/WsprryPi-Docs/docs/.venv/bin/python DOCS_BUILDDIR="$R/handbook"
)
```

## 8. Final validation results

| Check | Result |
|---|---|
| Malformed provider decisions | 8 accepted on parent, 8 refused on corrected source, 4 valid controls accepted |
| Case 17 false attributions | 3 credited on parent, 3 refused on corrected source |
| Additional malformed board and invalid state cases | 2 and 7 refused |
| Complete predecessor attribution | 8 expected cases, 39 snapshot and 12 cleanup corruptions refused |
| Debian packaging tests | 14 passed |
| Corrected orphan-node reproduction | All 30 refused |
| Additional route challenges | 3 alias/status cases and 12 provider checks refused |
| Independent interface tests | 20 passed |
| Compiled controller and overlay tests | 3 passed |
| Package lifecycle offline tests | 37 passed |
| Offline predecessor sequencing challenges | All seven expected outcomes |
| ARM64 and armhf layouts, ioctl encodings and compat tables | Passed |
| Linux `make check` | Passed |
| Standalone offline check registry | All 25 completed |
| ShellCheck | Passed |
| Documentation discovery | 10 passed |
| Strict documentation builders | All six passed |
| Documentation links | Passed |
| SPDX policy | Passed |
| Corrected source comparison | All 242 tracked files and executable modes matched |
| Direct unsigned Debian builds | Two identical |
| Provisional release-profile builds | Two identical |
| Debian outputs across both methods | All four identical |
| Package receipt | All 52 members verified |
| Expanded maintainer scripts | Passed inspection |
| Extracted guard and archive receipt | Matched |
| Representative module builds | Four passed |
| Release-profile checksum entries | All six passed |
| Validation reports | Identical |
| Corrective and cumulative whitespace | Passed |
| Reverse patch applicability | Passed |

The final executed Linux suite reported no skipped checks.

The direct Debian builds used

```sh
python3 scripts/version_identity.py prepare-debian
SOURCE_DATE_EPOCH=1798233654 dpkg-buildpackage --no-sign -b
```

Debian ordering passed.

```sh
dpkg --compare-versions 3.0.0-1 gt 2.0.6-1
```

The expanded outgoing script checks admission before its generated DKMS removal fragment. The incoming configure path retains the generated DKMS build/install behavior. Neither expanded script introduced station orchestration or live module-loading commands.

The boot unit remains the owner of boot-time loading.

These observations do not establish native transaction behavior or resident-pair activation.

### Representative kernel builds

| Input | Value |
|---|---|
| Architecture | ARM64 |
| Compiler | GCC 14.2.0 |
| DKMS and dh-dkms | `3.2.2-1~deb13u1` |
| DTC | 1.7.2 |
| dpkg | 1.22.22 |
| Module version | `3.0.0` |
| Configuration | `CONFIG_COMPAT=y`, `CONFIG_MODVERSIONS=y`, `CONFIG_OF_OVERLAY=y` |

The packaged source was built with

```sh
make -j4 ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
  RP1_RUNTIME_CONTROLLER=1 KERNEL_BUILD="$k/build"
```

Both modules passed the exact-kernel `check_built_module.py` inspection. The clock module depends on `rp1_route_controller`. Production fault injection was absent.

Configuration SHA-256

```text
6.18.50+rpt-rpi-2712
8282cb6fae3921b32278eb4ce0bfc10bc306e2e5e36111a54dcef79ba3be566c

6.18.50+rpt-rpi-v8
a990ef94542fac5ff489753fef98157d0840474f0c88cc4617c8371c90c51b5d
```

Module SHA-256

```text
36a01138a4eda0658be2bcab6fe872fe14f8fdb4240a6c1edc99bccb60d2cbbd  2712/rp1_gpclk_dkms.ko
0d1640cefdfeb863167bbdc7fea7f994eeee8137037054472786e84f32645e0f  2712/rp1_route_controller.ko
73617b66d008fbff5f14e7237e5b55684eedbc91529cd5d671d11e420f76dcbe  v8/rp1_gpclk_dkms.ko
792d6747fe957834ee4a4b9659d00f080fe6c720ad9b9827eef2d20f8895e587  v8/rp1_route_controller.ko
```

Canonical clock UAPI SHA-256

```text
4af14cdf60471ac4b318b10d7d70824a63c74029c2934e86bbdcd1b7f06cf633
```

Administration UAPI SHA-256

```text
52f34e567f06350eb3231049c1a456b30b92cc7d37bbb13ff948d1471aee926e
```

Kernel and UAPI source remained unchanged during the third correction. The freshly rebuilt module bytes reproduce the earlier module identities.

These builds establish at most **Compatible-unqualified**.

## 9. Provisional release-profile reconstruction

Retain the proposed independent release identities.

| Component | Identity |
|---|---|
| Product and modules | `3.0.0` |
| Proposed tag | `v3.0.0` |
| Debian package | `3.0.0-1` |

The major version remains justified by removal of externally consumed managed interfaces despite unchanged ioctl layouts.

The local draft is `/private/tmp/rp1-third-final.5KQ2vR/release-notes.md`.

The draft covers standalone operation, incompatible managed clients, station-first retirement, external admission, reboot behavior, shutdown and qualification limitations.

### Corrected unsigned package and provisional assets

The direct package is `/private/tmp/rp1-third-final.5KQ2vR/debs/a/rp1-gpclk-dkms_3.0.0-1_all.deb`. Its digest matches the package in both release profiles. The six checksums below come from `/private/tmp/rp1-third-final.5KQ2vR/replay/assets/SHA256SUMS`. That inventory has SHA-256 `588d277d652d5c0c0683a7034a5a6d31af5f420c3988a2ddbdbb65ea18ae766c`.

```text
0237862981e1d3a8cf883d8fe3435cf3bbbd0f73a4bc52b9d5ec974580560ae0  candidate-validation.json
05deaf3345c40122cb57e5403322b62bc8d29b986a6302376a522b0b47eeff2a  release-metadata.json
ee78855b941cfb0d9adcbd52f529c7ccc140df370bcd3844956f30f9be9cc858  rp1-gpclk-compatibility-manifest.json
7ac41c233d2f3355712cf5e87ed0525172f6487e4d3132cfe3527208e3bd25ae  rp1-gpclk-dkms-3.0.0.tar.gz
1300c6e62cc324b69c4edeb8dbec1929901f61506c1ff145952b05803aec9a9d  rp1-gpclk-dkms-installation-manifest-v1.json
59dae02e7eeef626ba8844f85af8f3cab6f86e4affe63f7ec42612139df2f65a  rp1-gpclk-dkms_3.0.0-1_all.deb
```

Both independent validation reports agree on these fields.

```json
{
  "classification": "release",
  "independentlyRebuilt": true,
  "published": false,
  "sourceCommit": "14841f08b0441ffff5423502c76478fdb1afc329",
  "sourceTree": "30a5fecdb1efb3c71f9ecc390307b9e54c8e4510",
  "status": "PASS"
}
```

These results identify the actual local RP1 project commit. Two clean clones ran the release builder and validator with `--release`. The source archives match all 242 project files and executable modes. Both reports agree.

The assets remain provisional and unpublished. Integration, final clean-source reconstruction and renewed validation require separate authorization. No rehearsal grants native or publication authority.

No signing, tagging, hosted draft, GitHub release, APT upload or publication occurred.

Preserve ordinary editable GitHub releases.

For the initial managed-to-independent transition only, publish the independently approved driver first, compatible WsprryPi packages second, then the installer and redirects. Allow compatible releases independently afterward.

Publication belongs to Phase 8 and requires separate explicit approval for the exact candidate.

## 10. Documentation and licensing

The third correction updates `engineering/contracts/route-manager.md` for GPIO provider framing and `engineering/operations/package-lifecycle.md` for registration, source, module, rollback and cleanup evidence. Operator commands remain unchanged. The WsprryPi change is this handoff alone.

The kernel implementation and canonical headers retain their original licensing.

- Kernel sources remain `GPL-2.0-only OR MIT`.
- Module metadata remains `Dual MIT/GPL`.
- UAPI headers retain `(GPL-2.0-only WITH Linux-syscall-note) OR MIT`.
- Independent modified tooling, tests and documentation retain MIT licensing.

No third-party implementation or new licensing obligation was introduced. SPDX validation passed.

Future WsprryPi operator documentation and release notes still need to explain optional RP1 use, managed retirement, direct conversion, ordinary upgrades, reboot verification, safe shutdown, and explicit transmission re-enablement.

Do not edit the WsprryPi handbook as part of this review.

## 11. Outstanding validation and exact subsequent authorization

### Gate A — Independent offline reassessment

Perform this review first.

Reproduce the corrected source identity, route refusal behavior, controller protections, admission sequencing, lifecycle attribution, package results and release-profile reconstruction.

Challenge incomplete and contradictory state, duplicate ownership, unnecessary complexity, hidden application dependencies, loaded-pair replacement, failure before outgoing mutation, and accidental cross-project release coupling.

Return any remaining implementation deficiency to RP1.

### Gate B — Confirm committed identity

Confirm the recorded commit, parent and tree against section 2. Verify the new artifacts using section 7. Stop on any mismatch. No further source commit is requested in this review.

### Gate C — Native disposable Linux lifecycle

After independent acceptance and exact source identification, obtain separate explicit authorization substantially equivalent to the following.

> Authorize the inspected native RP1 package lifecycle and upgrade runners against independently accepted RP1 commit `14841f08b0441ffff5423502c76478fdb1afc329` and its verified candidate `59dae02e7eeef626ba8844f85af8f3cab6f86e4affe63f7ec42612139df2f65a` and synthetic predecessor. Use the verified disposable ARM64 lifecycle image with networking disabled, no host system or device mounts, and only the package filesystem and user-switch capabilities required by the existing harness. Permit package installation, DKMS registration, compilation, disk installation, controlled fault injection, removal, purge and retry exclusively inside disposable containers. Preserve all host and target systems. Prohibit physical target access, service operation, module loading, overlay application, GPIO, clock generation, DMA and RF. Execute the complete maintained matrix and supported upgrade runner, verify attribution and cleanup, and stop on unexpected effects or unresolved ownership.

The native campaign must cover the following.

- Clean installation and exact repeat.
- Supported version-changing upgrades with external incoming admission.
- Foreign-state refusal before outgoing mutation.
- Sequential upgrades and packaging revision changes.
- Explicitly reviewed same-version replacement.
- Missing headers and failed builds.
- Signing, compression and module indices.
- Interrupted unpack, configuration and recovery.
- Native ownership, removal, purge, rollback and retry.
- Deferred and inactive target behavior.

The corrected predecessor runner has received offline validation only. Confirm native DKMS and dpkg query output, one-kernel transitions, exact source trees, added and built failure prefixes, packaging-revision removal and purge, and continuous rollback snapshots. Preserve unexpected results and reassess the contract before changing the validator.

### Gate D — Physical test A, resident-pair upgrade

Obtain separate authorization identifying the exact disposable boot medium, host, kernel, headers, firmware, package identities, recovery access, permitted operations and bounded reboot count.

Protect the original wspr5 station and its NVMe from writes.

Require physical disconnection from transmitting equipment, isolation of the attached Pico, verified disabled transmission and immutable `output_inhibit=1` on every relevant boot.

Use a distinguishable earlier compatible independent build followed by the accepted candidate.

For GPIO4 and GPIO20 separately, capture all of the following before upgrade, after disk staging before reboot, and after reboot.

| Evidence | Required |
|---|---|
| Boot ID and running kernel | Yes |
| Effective boot configuration | Yes |
| Both loaded GNU build identities | Yes |
| Internal module pair IDs | Yes |
| On-disk DKMS state, source trees and module hashes | Yes |
| Effective DT endpoints, provider properties and pinctrl children | Yes |
| Route ownership and controller session | Yes |
| Generation and overlay state | Yes |
| Interface, capabilities and passive snapshot | Yes |
| Output inhibition and safe idle state | Yes |
| Boot unit and relevant journal | Yes |

Prove that disk staging preserves the old loaded pair and selected route, that the pending indication is correct, and that the intended pair, kernel and boot configuration become effective together after reboot.

Require neutral startup before explicit reselection.

Exercise separately authorized administration, competing access, close, release through neutral and cleanup under inhibition.

Verify native ARM64 and native armhf userspace behavior on stock 64-bit kernels where required by the release checklist.

Stop on any unexpected identity, activation, ownership, inhibition or cleanup state.

No clock generation, execution submission, DMA, keying, transmission or RF is included.

### Gate E — Physical test B, managed disposable copy

Obtain independent authorization for an attributable disposable copy of the managed installation.

Verify the actual installed enrollment helper, provider facade, matching requirements, retained provider client, dependencies and outgoing scripts before effects.

Record initial services, journal cursor, failed units, transmission settings, route, output safety and authenticated recovery inputs.

Require the separately approved station-first retirement and provider-only removal procedure.

Preserve the original station and exercise recovery only on the disposable copy.

Stop on unexpected collateral removal, daemon restart, unknown ownership, unsupported installed tooling, failed retirement, lost inhibition, unsafe output or incomplete cleanup.

Managed retirement followed by fresh installation supplies separate evidence from an ordinary resident-pair upgrade.

### Gate F — Final integration and publication

Project integration, release preparation from final source, tagging and publication retain separate authorization boundaries.

No authorization is implied by this handoff.

## 12. Required independent return decision

Reassess the original assignment, all three corrective assignments, mandatory instructions, existing contracts and cumulative implementation.

Report the following.

1. Phase 1 acceptance and supporting evidence.
2. Phase 2 offline acceptance or concrete remaining deficiencies.
3. Independent reproduction of both third corrective findings and all earlier corrections.
4. Independent evaluation of board framing, one-kernel evidence, failure prefixes, rollback, purge and revision changes.
5. Exact reviewed project HEAD, parent-to-commit patch and corrected tree.
6. Incremental and cumulative accounting.
7. Native lifecycle, physical and release-validation gates.
8. Documentation and licensing impact.
9. Git state and unpublished release status.
10. Exact next authorization.

Preserve the overall TODO as open. If the review independently supports the existing status rows, leave them unchanged. Limit any separately authorized status correction to the Phase 1 and Phase 2 rows in the live orchestration plan.

Expected disposition

| Status | Phase |
|---|---|
| ✅ | 1. Make RP1 independent |
| ⏳ | 2. Activate driver upgrades at reboot |
| ▧ | 3. Reduce WsprryPi to an optional RP1 client |

**Stop after independent reassessment. Do not begin Phase 3.**
