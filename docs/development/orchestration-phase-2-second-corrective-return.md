# RP1 Phase 2 second corrective return and independent reassessment

> **Mandatory Codex instructions for both repositories. Copy this entire block into every implementation plan, phase handoff, and Codex prompt for this work.**
>
> **Ruthlessly simplify. Remove complexity. Do not move it around. Apply deterministic behavior by force, not finesse.** Set the required state directly. Give each operation one owner and one path. Delete superseded code in the same change. Do not hide it in another script, module, package, service, or repository. Name what disappears and count the net change across both repositories. A smaller wrapper around the same machinery fails this requirement.
>
> **Keep releases independent in every phase.** Apply TODO item 2 wherever this work touches a dependency. Allow Insights, RP1-GPCLK-DKMS, WsprryPico, picotool, and other components to release and upgrade without a WsprryPi release while interfaces remain compatible. Remove redundant version pins, release manifests, and coordinated release requirements as encountered. Keep or add a constraint only to prevent a demonstrable incompatibility or ensure artifact integrity. State the specific reason for each. Do not build a replacement dependency management system. The publication order in section 8 applies only to the initial transition.

Work in `/Users/lbussy/GitHub/WsprryPi`.

Independently reassess the complete cumulative RP1 implementation, the original four corrections, and the second corrective implementation described below.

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
- `/Users/lbussy/GitHub/RP1-GPCLK-DKMS/engineering/development/orchestration-phases-1-2-handoff.md`

Read the current RP1 module, lifecycle, route, runtime update, output, versioning, packaging and release contracts alongside the operator guidance.

Verify physical paths, remotes, branches, history, nested instructions, staged changes and working trees before relying on any result.

The review is offline. Inspect all commands before execution.

Do not access targets, install packages, run native DKMS transactions, operate services, change configuration, load modules, apply overlays, operate GPIO, generate clocks, submit DMA, key transmitters or produce RF.

Do not modify RP1 or another sibling repository. Return implementation deficiencies to RP1 with concrete reproduction steps. Do not compensate for them in WsprryPi.

Do not stage, commit, merge, push, tag, create pull requests, create hosted drafts or publish anything.

## 2. Exact review identity

| Input | Value |
|---|---|
| WsprryPi checkout | `/Users/lbussy/GitHub/WsprryPi` |
| WsprryPi branch | `devel` |
| WsprryPi product baseline | `ef6552330549f28c92a588c4e5068bbeda2a3aee` |
| WsprryPi product baseline tree | `877fc621dff7eaff80084dc3b493bd58fd70f333` |
| RP1 checkout | `/Users/lbussy/GitHub/RP1-GPCLK-DKMS` |
| RP1 branch | `codex/rp1-independent-runtime` |
| Original baseline | `71ea451fcae9047b3bd14296b907166232f0e37d` |
| Original implementation | `58c987a4512611288191558fb47fbb37683883e2` |
| First correction | `a70b5a878133daa6e52dfee1ee7850aa06bd4749` |
| First correction tree | `7c7f9f14ae2620c1865cc9d133e6eff680166150` |
| Second correction commit | `1c4dcd5ca431b4a248d97641dff96bd7b8c66edd` |
| Second corrected source tree | `9fdc1dc076aaf16c280339d6d2c5f98efc1b06d0` |

Both remotes were confirmed as their canonical WsprryPi organization HTTPS repositories.

Review the local RP1 commit directly against its sole parent `a70b5a8`. The project tracks ten corrected paths. The original untracked RP1 assignment remains excluded. No patch application is needed.

WsprryPi has a separate documentation-only commit for this return. Verify its parent against the product baseline above. Preserve the pre-existing plan edits and four other untracked handoff documents. Neither project was pushed.

### Corrective patch identity

```sh
cd /Users/lbussy/GitHub/RP1-GPCLK-DKMS
git diff HEAD^ HEAD --binary --full-index | shasum -a 256
```

Expected SHA-256

```text
254fb108f19241dd5f25b91137547e83a117b0620512a9495d4ca7eedc46edac
```

### Complete cumulative patch identity

```sh
git diff 71ea451fcae9047b3bd14296b907166232f0e37d HEAD \
  --binary --full-index | shasum -a 256
```

Expected SHA-256

```text
7df0abf984f5d8ba98bd2f874a0405eae02a87ecaef37ff501a9d23b790078ec
```

Reconcile any differences before transferring validation claims.

### Committed RP1 inventory

| File | Added | Deleted |
|---|---:|---:|
| `docs/status.md` | 2 | 1 |
| `engineering/contracts/route-manager.md` | 4 | 1 |
| `engineering/operations/package-lifecycle.md` | 6 | 1 |
| `release/package-lifecycle-matrix-v1.json` | 2 | 2 |
| `scripts/package_preflight.py` | 24 | 7 |
| `tests/check_independent.py` | 85 | 0 |
| `tests/check_package_lifecycle.py` | 57 | 0 |
| `tests/fixtures/runtime_controller_harness.c` | 5 | 1 |
| `tests/package_lifecycle_linux.py` | 25 | 11 |
| `tools/lifecycle_coverage.py` | 54 | 3 |
| **Total** | **264** | **27** |

No kernel implementation, UAPI, overlay source, station implementation or release version changed during this correction.

## 3. Second corrective findings

### Finding 1 — Foreign pinctrl-node detection

**Confirmed and corrected.**

The reviewed candidate accepted every reserved pinctrl name independently in all three challenged contexts.

| Context | Before | Corrected |
|---|---:|---:|
| Loaded neutral status | 10 accepted | 10 refused |
| Loaded neutral upgrade | 10 accepted | 10 refused |
| Unloaded configure | 10 accepted | 10 refused |

The original independent controller challenge also reproduced initialization refusal with `-EOPNOTSUPP` and an independent APPLY result of `-EEXIST`, with the controller faulted and pinned and no overlay applied.

The corrected shared `verify_route()` in `scripts/package_preflight.py` now requires the following.

- Neutral and unloaded states contain no reserved endpoint or pinctrl nodes.
- Selected states contain exactly the five pinctrl children for the selected GPIO.
- Those children belong to the unique enabled RP1 GPIO provider on the endpoint bus and identify the expected GPIO.
- Missing, duplicated, contradictory, disabled and foreign children cause refusal.
- Reserved names carrying unit addresses cannot evade detection.
- Case variants are conservatively rejected. Compatible-string matching also recognizes case variants within a compatible list.
- Existing endpoint name, compatible, route, pin, enabled-state and device-identity checks remain in force.

Both overlays supply the expected five children. Regression tests obtain their names from the actual overlay sources and compare them with the controller’s reserved names.

The existing shared verifier remains the single userspace admission path. No new administrative command, daemon, witness or compatibility framework was added.

`rp1-route` already uses that verifier before APPLY and during status and selection. REMOVE retains its independent trusted-administration path, allowing shutdown despite inconsistent route evidence.

The expanded compiled controller harness exercises initialization refusal and faulted, pinned APPLY against all ten reserved pinctrl names.

Additional adversarial tests found that the first corrective iteration accepted a mixed-case compatible alias, an uppercase reserved name and a disabled selected child. All three are now refused.

A further assessment moved the entire five-child set to another bus, disabled the provider and substituted an unrelated compatible string. Status and package admission had accepted all twelve combinations across GPIO4 and GPIO20. The shared verifier now rejects them and duplicate enabled providers. The kernel still validates phandle references and actual hardware resources.

Userspace validates observable route consistency. The kernel retains responsibility for resource identity, pinctrl references, provider ancestry and hardware behavior. Successful status does not establish physical output safety.

### Finding 2 — Supported version-changing lifecycle coverage

**Confirmed and corrected.**

The reviewed predecessor scenario executed the version-changing `dpkg -i` directly after `neutral()`. The separate upgrade runner exercised external preflight, but that did not supply the missing evidence for the maintained predecessor scenario.

The corrected predecessor scenario now performs the following sequence.

1. Install the synthetic passive predecessor and verify its expected installed state.
2. Copy the authenticated candidate into a private disposable directory and compare its digest against the original scenario input identity before extracting any helper.
3. Extract the candidate package privately.
4. Introduce a controlled foreign overlay into the predecessor’s private overlay directory.
5. Execute the extracted incoming guard with `unpack --package`.
6. Require the specific foreign-descendant refusal, exit 1, unchanged package state, DKMS state, module identities and disk hashes, and preserved foreign bytes.
7. Remove only the controlled fixture.
8. Execute the same extracted guard again.
9. Require exit 0, `permitted`, `transition=upgrade`, no route selection and no execution authority.
10. Recheck the admitted archive digest.
11. Invoke the existing upgrade operation on those same bytes.

The read-only source mount may belong to the host user. The private copy allows the actual incoming guard to enforce its normal root-owned archive requirements without weakening production validation.

Lifecycle case 17 now attributes extraction, refusal, successful admission and resulting upgrade as ordered stages.

Both kernels must have the expected controller and clock module paths with disk hashes. Supported compression suffixes are allowed. The runner and host attribution share the admission evidence validator. Regression coverage rejects missing, duplicated or reordered stages, incorrect commands, wrong exits, wrong transitions, changed predecessor evidence, absent disk hashes, contradictory reports and substituted installation paths.

A separate offline command-trace challenge executed the actual predecessor function with package operations replaced by test doubles.

| Challenge | Result |
|---|---|
| Valid admission | Reached simulated upgrade |
| Refused admission | Stopped before simulated upgrade |
| Incorrect `same` transition | Stopped before simulated upgrade |
| Changed predecessor snapshot | Stopped before simulated upgrade |
| Changed admitted archive | Stopped before simulated upgrade |
| Candidate substituted before the private copy | Stopped before extraction |
| Wrong module path | Stopped before simulated upgrade |

This establishes offline sequencing and evidence behavior. Native Debian and DKMS transaction evidence remains outstanding.

### Finding 3 — Obsolete boot-copy expectation

**Confirmed and corrected.**

The predecessor rollback matrix incorrectly described boot copies awaiting successful configuration.

The current package supplies inactive overlays under `/usr/lib/rp1-gpclk-dkms/overlays`. Runtime overlays are embedded in the resident controller.

The rollback expectation now describes the inactive predecessor payload under `/usr/lib`.

The maintained lifecycle neutrality check also rejects unexpected `rp1-gpclk*.dtbo` copies beneath the disposable `/boot` tree while retaining the existing checks for administrator configuration and unrelated overlays.

No boot-copy mechanism or migration path was introduced.

## 4. Reassessment of the original corrections

Independently recheck the following four previously accepted corrections against the cumulative source.

### Trusted endpoint identity

Require the named misc-device identity, major 10, correct minor, root ownership, mode 0600, distinct administration and clock devices, and descriptor verification after opening the administration endpoint.

Package inspection must remain read-only and must not open the devices.

Review malformed or missing sysfs identity, substituted descriptors, symlinks, foreign major/minor, wrong ownership and unsafe modes.

### Installation ordering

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

### Route status and activation

Cross-check controller response, active route parameter, effective endpoint, pinctrl children, named devices, running pair and repeated controller readback.

`rebootRequired=false` compares the running modules’ GNU build notes against staged modules for the running kernel.

It cannot establish boot activation, effective configuration, lease ownership, safety or permission to transmit.

### Managed transition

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
| Administrator device ownership | Prevent substituted administrative or clock endpoints |
| Package receipt, source attribution and checksums | Establish artifact integrity and attributable ownership |
| External incoming admission | Protect outgoing disk state before version-changing prerm |
| Kernel, header, signing and compression validation | Reject unsupported native build and loading conditions |
| Managed predecessor retirement | Respect already-installed outgoing behavior and client dependencies |
| Exact synthetic versions and header fixtures | Reproduce defined validation conditions |

No new WsprryPi, Insights, Pico or picotool release dependency was introduced.

Review remaining original ABI and device-tree `wsprrypi` names separately from actual station dependencies. Residue checks protect foreign ownership. They must not become adoption or orchestration paths.

### Incremental accounting

Relative to `a70b5a8`.

| Category | Added | Deleted | Net |
|---|---:|---:|---:|
| RP1 implementation | 24 | 7 | +17 |
| RP1 tests and fixtures | 228 | 17 | +211 |
| RP1 documentation | 12 | 3 | +9 |
| WsprryPi product changes | 0 | 0 | 0 |
| Combined | 264 | 27 | +237 |

### Complete cumulative accounting

Relative to `71ea451`.

| Category | Added | Deleted | Net |
|---|---:|---:|---:|
| RP1 implementation | 438 | 10,863 | −10,425 |
| RP1 tests and fixtures | 638 | 11,155 | −10,517 |
| RP1 documentation | 420 | 2,878 | −2,458 |
| WsprryPi product changes | 0 | 0 | 0 |
| Combined | 1,496 | 24,896 | −23,400 |

The prior cumulative reduction was 23,637 lines. This second correction adds 237 net lines, including 17 production lines. The WsprryPi documentation-only commit adds 853 handoff lines. Including this administrative file, the two repositories change by −22,547 lines cumulatively.

The cumulative comparison includes 126 paths.

Classification remains consistent with the previous review. Tests include the lifecycle matrix and lifecycle coverage helper. Markdown is documentation. Remaining tracked changes are implementation.

Existing WsprryPi administrative status edits and handoff documents remain excluded from product accounting.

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

Final evidence directory

```text
/private/tmp/rp1-reviewed.PL2Ipb/
```

Use only the committed-source results at this level. The `pre/` subdirectory contains a superseded rehearsal.

| Evidence | Relative path |
|---|---|
| Original reproduction | `repro.py`, `before` |
| Corrected reproduction | `after` |
| Additional route challenges | `challenge.py`, `adversary.py`, `aliases`, `providers` |
| Offline predecessor command trace | `sequence.py`, `sequence.log` |
| Corrective patch | `fix.patch` |
| Cumulative patch | `cumulative.patch` |
| Incremental accounting | `incremental.tsv` |
| Cumulative accounting | `cumulative.tsv` |
| Local checks | `local.sh`, `local.log` |
| Documentation checks | `docs.log`, `handbook/` |
| Linux full suite | `validated.log` |
| Direct package builds | `debs.log`, `debs/a/`, `debs/b/` |
| Extracted package | `debs/unpack/` |
| Expanded maintainer scripts | `debs/unpack/DEBIAN/` |
| Package inspection | `inspect_payload.py`, `payload.log` |
| Representative modules | `debs/6.18.50+rpt-rpi-*/` |
| Module checksums | `module-sha256.txt` |
| Release reconstructions | `validated/assets/`, `replay/assets/` |
| Independent validation reports | `validated/validation.json`, `replay/validation.json` |
| Source comparison | `verify.py` |
| Draft release notes | `release-notes.md` |
| Reproduction helpers | `rebuild.sh`, `run.sh`, `compare.sh` |
| Evidence digest inventory | `evidence.sha256` |

The evidence is temporary. Verify the inventory digest before running any helper. If the directory has expired, reconstruct from the exact project commit using the maintained offline tests, Debian rules and release builder. Do not infer a pass from missing evidence.

Evidence inventory SHA-256

```text
d5277b72cf527a74643017a9dd310f00a59bb2b4a1bc6b03a7d39920d2c62359
```

All 47 listed evidence entries passed checksum verification.

### Initial verification

```sh
set -eo pipefail

cd /Users/lbussy/GitHub/RP1-GPCLK-DKMS
E=/private/tmp/rp1-reviewed.PL2Ipb
B=71ea451fcae9047b3bd14296b907166232f0e37d

git status --short --branch
git rev-parse HEAD HEAD^{tree}
test "$(git rev-parse HEAD)" = "$(cat "$E/commit")"
git diff --quiet HEAD --
git remote -v
git log -4 --oneline

git diff --check
git diff --cached --check
git diff "$B" HEAD --check
git diff HEAD^ HEAD --binary --full-index | cmp - "$E/fix.patch"
git diff "$B" HEAD --binary --full-index | cmp - "$E/cumulative.patch"
git diff HEAD^ HEAD --numstat | cmp - "$E/incremental.tsv"
git diff "$B" HEAD --numstat | cmp - "$E/cumulative.tsv"
git apply --reverse --check "$E/fix.patch"

test "$(shasum -a 256 "$E/evidence.sha256" | cut -d' ' -f1)" = "d5277b72cf527a74643017a9dd310f00a59bb2b4a1bc6b03a7d39920d2c62359"
(cd "$E" && shasum -a 256 -c evidence.sha256)
```

### Original and corrected reproductions

Use a fresh temporary export of the parent commit.

```sh
T=$(mktemp -d /private/tmp/rp1-independent.XXXXXX)
mkdir "$T/base"

git archive HEAD^ | tar -xf - -C "$T/base"

(
  cd "$T/base"
  PYTHONPATH=tests python3 -B "$E/repro.py"
) | cmp - "$E/before"

PYTHONPATH=tests python3 -B "$E/repro.py" | cmp - "$E/after"
PYTHONPATH=tests python3 -B "$E/challenge.py" | cmp - "$E/aliases"
PYTHONPATH=tests python3 -B "$E/adversary.py" | cmp - "$E/providers"

python3 -B "$E/sequence.py"
```

Inspect `sequence.py` first. It executes the predecessor function with temporary paths and command doubles. It does not execute package-manager operations.

### Focused checks

```sh
python3 -B tests/check_independent.py
python3 -B tests/check_runtime_controller.py
python3 -B tests/check_package_lifecycle.py
python3 -B tests/arm_compat.py
```

### Full independent reconstruction

The existing local offline image was verified as

```text
rp1-package-lifecycle:current
sha256:533758c21afa2bb719702416d6d7ad601cde3a2a17e7e460dcdf482b87598ab3
```

Inspect the supplied reproduction scripts, the repository’s offline dispatcher, release test fixtures, native build commands and release validators before execution.

```sh
docker image inspect rp1-package-lifecycle:current \
  --format '{{.Id}}'

cat "$E/rebuild.sh" "$E/prepare.sh"
cat "$E"/{repro,challenge,adversary,sequence,verify,inspect_payload}.py
cat "$E/run.sh"
cat "$E/local.sh"
cat "$E/compare.sh"
cat "$E/validated/test.sh"
cat "$E/replay/check.sh"
cat "$E/debs/build.sh"
```

After inspection, reproduce in fresh temporary directories.

```sh
bash "$E/rebuild.sh"
```

The complete replay passed end to end in `/private/tmp/rp1-reassessment.0rUrF0/` using two additional clean clones of the project commit. It compares all source bytes and executable modes, the four Debian outputs, both validation reports, release assets and representative module checksums. Its containers run as nonroot with `--pull never`, `--network none`, `--cap-drop ALL` and no host system or device mounts.

It requires no changes to either project’s Git index or history.

The documentation build uses the existing WsprryPi-Docs Python environment read-only.

## 8. Final validation results

| Check | Result |
|---|---|
| Original orphan-node reproduction | All 30 invalid states accepted |
| Corrected orphan-node reproduction | All 30 refused |
| Additional route challenges | 3 alias/status cases and 12 provider checks refused |
| Independent interface tests | 19 passed |
| Compiled controller and overlay tests | 3 passed |
| Package lifecycle offline tests | 36 passed |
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
SOURCE_DATE_EPOCH=1798232181 dpkg-buildpackage --no-sign -b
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

Kernel and UAPI source remained unchanged during the second correction. The freshly rebuilt module bytes reproduce the earlier module identities.

These builds establish at most **Compatible-unqualified**.

## 9. Provisional release-profile reconstruction

Retain the proposed independent release identities.

| Component | Identity |
|---|---|
| Product and modules | `3.0.0` |
| Proposed tag | `v3.0.0` |
| Debian package | `3.0.0-1` |

The major version remains justified by removal of externally consumed managed interfaces despite unchanged ioctl layouts.

Draft local release notes

```text
/private/tmp/rp1-reviewed.PL2Ipb/release-notes.md
```

The notes include standalone use, incompatible managed clients, station-first retirement, external admission, reboot behavior, route consistency, shutdown and qualification limits.

### Corrected unsigned Debian package

```text
/private/tmp/rp1-reviewed.PL2Ipb/debs/a/rp1-gpclk-dkms_3.0.0-1_all.deb
```

SHA-256

```text
442b28d0aa15495eb691afd2686e04c170ee42631fce30cf3f58e7407c08a3c4
```

All four final Debian outputs matched this digest.

### Provisional release assets

```text
/private/tmp/rp1-reviewed.PL2Ipb/replay/assets/
```

```text
bd8c6043cf3f6489942b66b7c3cfaec5a8a854d0a77a5d032b6e37c9f6e90a06  candidate-validation.json
32e66716b09338673936826fafd74679a20c5d58aab62f03f450eb19ed8ea06a  release-metadata.json
23c8f6a3dbfecd6a78da80755ef37391df226940b7eadbf962065141d135fbc4  rp1-gpclk-compatibility-manifest.json
f5b906b0f24e19ba24d860ebfa7c485622179b107cdf6fcf7c7f8bdbd844351e  rp1-gpclk-dkms-3.0.0.tar.gz
ca4689f8cae3fb861003a81d5a0b221843870c1704af7aac6f0ad3bf2bffd417  rp1-gpclk-dkms-installation-manifest-v1.json
442b28d0aa15495eb691afd2686e04c170ee42631fce30cf3f58e7407c08a3c4  rp1-gpclk-dkms_3.0.0-1_all.deb
```

Both independent runs of the release validator returned these fields

```json
{
  "classification": "release",
  "independentlyRebuilt": true,
  "published": false,
  "sourceCommit": "1c4dcd5ca431b4a248d97641dff96bd7b8c66edd",
  "sourceTree": "9fdc1dc076aaf16c280339d6d2c5f98efc1b06d0",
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

The second correction updates

- Operator status guidance.
- The route administration contract.
- The package lifecycle contract.
- The maintained lifecycle matrix.
- Temporary draft release notes.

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

> Authorize the inspected native RP1 package lifecycle and upgrade runners against the independently accepted corrected RP1 project commit and its freshly reconstructed candidate and synthetic predecessor. Use the verified disposable ARM64 lifecycle image with networking disabled, no host system or device mounts, and only the package filesystem and user-switch capabilities required by the existing harness. Permit package installation, DKMS registration, compilation, disk installation, controlled fault injection, removal, purge and retry exclusively inside disposable containers. Preserve all host and target systems. Prohibit physical target access, service operation, module loading, overlay application, GPIO, clock generation, DMA and RF. Execute the complete maintained matrix and supported upgrade runner, verify attribution and cleanup, and stop on unexpected effects or unresolved ownership.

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

The corrected predecessor runner has received offline validation only.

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
| On-disk DKMS state and module hashes | Yes |
| Effective DT endpoints and pinctrl children | Yes |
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

Reassess the original assignment, both corrective assignments, mandatory instructions, existing contracts and cumulative implementation.

Report the following.

1. Phase 1 acceptance and supporting evidence.
2. Phase 2 offline acceptance or concrete remaining deficiencies.
3. Independent reproduction of all three second corrective findings.
4. Independent evaluation of the additional adversarial corrections.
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
