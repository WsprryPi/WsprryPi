# Observation producer validation and handoff

This manifest records the selected source pair, the software validation through slice 4, the operator documentation review, and the remaining physical qualification.

## Inspected source pair and dependencies

This table records the original implementation baseline. See the [adversarial reassessment](#adversarial-reassessment) for the subsequent local candidate based on the delivered producer commit.

| Source | Local ref and revision | Candidate status |
| --- | --- | --- |
| WsprryPi | `devel`, `33755200527c7f272b288f26a40353f16a6f6d25`, tree `0e576fdff7c0654a91a2cebfb1dc6485fc5c4997` | Clean before work. The uncommitted candidate includes the approved contract and fixtures, parent-owned capture and replay, Linux transport and opt-in, and focused tests. |
| WsprryPico | `devel`, `8dfb4c6e804a67f04255e1dbce31b826df8184c0`, tree `9355a884bc035961fc47bb82b151990cbaa0c2f4` | Clean. This is the explicit candidate for paired validation. The vendored contract provenance pin `0ea040bcf90b28f74aa2fb9381e37613fc2d484c` is a separate earlier source revision. Select the inspected candidate explicitly when validating the implementation and rerun exact contract parity. |
| Wsprry Insights | `main`, `c19e63385407445c67f5717ea749a2f0b20abc59`, tree `d7fe776ae2fb5225757a077be430fdaf5bd09d38` | Clean. |
| Network test TLS | Mbed TLS `0bebf8b8c7f07abe3571ded48a11aa907a1ffb20`, recursive submodules at that tree's gitlinks | Apply the workflow's pinned source selection. The host Pico test uses this dependency with Pi OpenSSL. |
| USB host driver | Ubuntu 24.04 with workflow-provided CMake, C++, Node, OpenSSL, SQLite, and Python | Configure the selected Pico source with `WSPRRY_PICO_BUILD_FIRMWARE=OFF` and `WSPRRY_PICO_BUILD_TESTS=ON`. SDK, ARM firmware toolchain, real USB, and network TLS are outside this driver build. |
| Network browser fixtures | Node `24.8.0` at the checked-in setup action pin, lockfile dependencies using `npm ci --ignore-scripts`, and runner Chrome | Preserve both network workflow matrix recipes. Browser fixtures exercise existing code paths. |

Both platform recipes and setup steps come from [Debian Non-Hardware CI](../../../.github/workflows/debian-non-hardware.yml). For each executable candidate, record the Pi and Pico commit/tree hashes and hash the actual source bytes before and after the complete suite. An uncommitted Pi test export must include its candidate diff and new file manifest. Explicitly select the same intended Pico SHA for the network and USB suites and check the bundled control contract against it. Never use a generated manifest, checkout substitution, or firmware build from a different source pair as proof.

## Required paired validation

Run the complete checked-in `pico-network-management-pair`, `linux-pi-network-contracts`, and `pico-usb-management-pair` recipes with `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1`. These commands anchor the minimum carrier and standalone Pi network coverage.

**Network**

```sh
python3 -B scripts/ci/selected_source.py verify "$PICO_SHA" src/build/network-reference/pico
python3 -B scripts/generate_control_contract.py --source src/build/network-reference/pico --check
make -C src -j2 management-network-unit-build management-tls-probe-build SUDO=
make -C src pico-https-management-interop-test SUDO= PICO_SOURCE=build/network-reference/pico MBEDTLS_SOURCE=build/network-reference/mbedtls
make -C src pico-control-interop-test SUDO= PICO_SOURCE=build/network-reference/pico MBEDTLS_SOURCE=build/network-reference/mbedtls
```

The separate Pi-only network recipe builds its own native runtime fixtures.

```sh
make -C src pi-network-runtime-regression-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
```

The Pi-only job also runs retained Fleet records, production browser load, and TLS observer and catalog checks. Run the production INI/browser fixture in a disposable private network namespace. The paired jobs own the paired fixture prebuild, actual Pico browser/HTTP drivers, and paired Shared Setup and Fleet validation. Run browser tests that consume production readbacks in the interop checkout that generated them.

**USB**

```sh
python3 -B scripts/ci/selected_source.py verify "$PICO_SHA" src/build/usb-reference/pico
python3 -B scripts/generate_control_contract.py --source src/build/usb-reference/pico --check
cmake -S src/build/usb-reference/pico -B src/build/usb-reference/pico-host -DWSPRRY_PICO_BUILD_FIRMWARE=OFF -DWSPRRY_PICO_BUILD_TESTS=ON -DCMAKE_BUILD_TYPE=Debug
cmake --build src/build/usb-reference/pico-host --target usb_management_driver -j2
make -C src pico-usb-control-client-build pico-usb-management-contract-test fleet-operations-driver-build build/bin/pico_management_usb_pair_client BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
WSPRRYPI_GPIO_DRIVE_REQUIRED=1 node WsprryPi-UI/tests/pico_usb_control_pair_test.js src/build/management-network/pico_usb_control_client src/build/usb-reference/pico-host/usb_management_driver
```

Keep the other actual management USB and Fleet paired tests from the workflow. Both carrier runs must end with successful production-path evidence on the intended pair, including unchanged shared contract validation.

## Focused validation matrix

| Area | Required check and safe evidence |
| --- | --- |
| Native admission and terminal | Exercise the actual parent runtime routing with explicit `--backend simulated`. Use typed simulator faults through the existing seams for success, execution failure, cleanup failure, stop during execution, cancellation before start, and launch refusal. Exercise skip, finite CW, Test Tone/indefinite refusal, settings reload, stale callback/late deassertion, duplicate and contradictory terminals, and first-frame success when a later frame fails. Assert unchanged scheduling and saved settings. Test presence/absence of each accepted-context source before and after frame advance. |
| Managed evidence | Exercise the production managed Pi status and Pico USB/network owners in the actual pair. Verify any approved exclusions with independent executor/boot/profile identities, reused job numbers, disconnect, reassignment, and incompatible scopes. A management ack, unbound journal state, or paired test green result is insufficient to change source eligibility. |
| Closed schema and replay | Use [the request/response and wire fixtures](fixtures.json) with the production parser and serializer. Cover exact descriptor and unit changes, integer boundary and precision, encoded byte ceiling/escaping, depth, shape, position mismatch, stale/boot/policy/epoch refusal, expired and future positions, retry, and `more` and sequence relationships. Exercise empty reads, multi-page byte/item limits, eviction with dependent context retained, loss with full handoff/store, counter exhaustion, and nonadvancement on every refusal. |
| Snapshot and conflicts | Race admission/start/terminal, publication, reconnect, and loss. A ready snapshot equals the committed prefix at its watermark. Pending/lost state returns the accepted retry form. Test conflicting terminal evidence after successful publication and after retirement from the deduplication window. |
| Credentials and filesystem | Use real Linux subprocesses in a disposable container or VM with fixture UIDs and a private mounted runtime area. Start the server with root credentials and use actual distinct helper, web, forwarder, unrelated, and observer-group-only UIDs. Verify both directions of peer binding, unsafe memberships, startup prerequisite failures, symlink/type/inode substitutions, and active/stale/ambiguous socket cases. Exercise same-UID refusal from root as a peer, malicious/stalled framed reads, extra connections, restart/removal, and deterministic shutdown. No host account or service change is needed. |
| Resource and isolation | Compare disabled and enabled hardware-free runs. Instrument a fixed-size handoff, saturated queues, copy/encoding byte counts, publisher and requester timing, maximum FDs, effective socket-buffer and stack sizes, process RSS, and control/USB latency. Report the sustained/burst rates, page frequency, p99, and maximum cost, and measured coverage outcome against the [trial targets](README.md#ordering-and-resource-envelope). Confirm unaffected normal RF-admission decisions in software fixtures. |
| Platform and packaging | Test disabled POSIX/native/portable controller builds, Linux missing-prerequisite failure, a disposable enabled Linux fixture, and packaged unit behavior via fixture generation. Run `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 make -C src semantics-test SUDO=` on Linux with libgpiod C++ headers, or `make -C src semantics-test-portable SUDO=` on macOS/portable hosts as the explicit simulated-only subset. Select applicable local control, event feed, scheduling, managed-owner, and installer-fixture regressions. |
| Engineering and operator docs | Confirm the final shipped flag, witness commands, schema, limits, endpoint ownership, sources, replay coverage, and unavailable conditions in the producer guide and [application-control README](../../../src/application_control/README.md). Test links and isolation claims against the actual implementation. |

Read [the simulator contract](../../simulated-backend.md) and the Makefile targets before running them. Preserve parent/component test boundaries. Physical RF, actual USB attachment, GPIO/I²C/timing, and installed service behavior need separate evidence and authorization. Wsprry Insights ingestion requires separate deployment qualification.

## Documentation impact

The producer guide and application-control README describe the Linux startup switch, socket ownership, reader identity, wire contract, replay limits, and troubleshooting. The installed service template continues to start with the producer disabled. Operator screenshots remain current.

The [WsprryPi-Docs update](https://github.com/WsprryPi/WsprryPi-Docs/commit/65a0b4f77f6d320f3f4c9a49500b75a9be19226b) documents the opt-in, prerequisites, service drop-in, and disable procedure in the installation and command-line guides. It covers local-output scope in the controller guide, Pico diagnostic logging and replay limits in the Logs guide, and identity, socket, and restart checks in troubleshooting. The five pages passed a Sphinx HTML build with warnings treated as errors and Chromium checks at 1440, 390, and 360 px. Internal links, images, and mobile navigation passed. The drop-in matches the engineering example, and shell snippets passed syntax checks. Existing theme advisories were outside the content changes. Installed-service operation and physical qualification remain separate.

## Slice 2 validation

Run the focused native producer tests with the simulated-only profile. The target uses the real application scheduler and transmitter bridge through the existing typed simulated backend, including execution and cleanup failures. It also exercises the in-process replay and publication boundaries without a listener.

```sh
make -C src history-observation-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
make -C src semantics-test-portable SUDO=
```

The macOS simulated-only portable semantics suite passed, including native recurrence, actual-main scheduling, the focused slice 2 target, and existing scheduling, IPC, recovery, and source regressions. The controller debug build and transmitter-boundary test also passed. The portable suite used a fresh build of the pinned local pairing dependency and needed permission to bind temporary software-fixture sockets. Schema validation accepted 27 valid documents and checked 25 invalid documents and 14 framed requests.

A macOS arm64 typed-store probe published 124 transitions without loss at 20 transitions per second for three seconds followed by a 64-transition burst. The burst drained in two pages. Observed capture wall latency was 10.7 μs at p99 and 43.4 μs maximum in that run. The store occupied 199,592 bytes before reader buffers and the separate 256 KiB publisher stack reservation. This measured the typed store in isolation. It did not measure serialized transport, process RSS growth, or control and USB timing.

## Slice 3 validation

Use the existing Makefile targets for the closed dispatcher and actual Linux socket. The socket target requires root in a disposable Linux environment for its distinct process credentials. It creates only private test paths and fixture account-file copies. The runtime script accepts an actual application binary and checks the flag and packaging. Its Linux fixture modes require a disposable Docker container with a clean `/run` and separately provided fixture identities.

```sh
make -C src history-observation-wire-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
make -C src history-observation-socket-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
make -C src -j6 debug history-observation-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
python3 -B src/tests/history_observation_runtime_test.py src/build/bin/wsprrypi_debug
python3 -B src/tests/history_observation_runtime_test.py src/build/bin/wsprrypi_debug --linux-fixture unprovisioned
python3 -B src/tests/history_observation_runtime_test.py src/build/bin/wsprrypi_debug --linux-fixture provisioned
make -C src -j6 semantics-test-portable SUDO=
make -C src -j6 debug controller-transmitter-boundary-test BUILD_PROFILE=controller SUDO=
```

The isolated ARM64 Debian 13 container (`wsprrypi-479-recovery-trixie:local`) passed the simulated-profile application build and store tests, plus seven separate-UID socket tests. The helper and producer verified one another's kernel identities. The suite exercised root, web, forwarder, group-only, and wrong-backend refusal, active and stale paths, protected teardown, replay, and the five-second deadline. The actual Linux simulated backend completed execution with observation disabled or unavailable, exported a confirmed simulated frame when enabled, continued execution with the reader stalled, and removed the socket on shutdown. All 14 live framed fixtures produced their expected acceptance or refusal. Six responses from the Linux dispatcher passed the approved JSON Schema. The isolated socket-only build reported that Git metadata was unavailable in its source copy. The production binary build used the parent checkout's Git metadata and a local cache of the pinned pairing dependency.

The macOS portable semantics suite, standalone controller debug build and transmitter-boundary test, packaged opt-in override fixture, and actual CLI help and argument-refusal checks passed. A current production-main fixture on macOS reported `unsupported_platform` for the enabled flag and completed the explicit simulated transmission. The macOS builds selected the local pinned pairing provider with `PAIRING_PROVIDER_ROOT`. The selected Pico revision and generated shared-control contract parity checks passed.

The initial runs used the simulated-only profile. Slice 4 results below add full Linux semantics, both production carrier suites, resource measurements, and the [consumer handoff](consumer-contract.md). Physical RF, installed services, and Wsprry Insights ingestion require separate qualification. The [producer closeout](#slice-4-producer-closeout) records the subsequent bench and software checks for Pico completion delivery.

## Slice 4 integrated evidence

The paired recipes selected the revisions above, with the working Pi diff plus every nonignored untracked candidate file included in the before/after source manifest. The frozen Pi manifest SHA-256 is `0ba6b9729feaaea5c4900993d06e395727a54c2d99d09b3638e5ced2b8856567`. The selected Pico manifest SHA-256 is `e6ec8f3dff963109012cb95ee50f012bb0c8c2b816ce25b06ce2f5d4d62f42f5`. The current Pi production code, C++ build recipe, schema, and fixtures match that export. The subsequent changes are documentation and the focused replay tests for a terminal that arrives after retention expiry and a snapshot taken during publication.

The local runner extracted the shell commands from the checked-in workflow. The Ubuntu 24.04 ARM64 containers used private loopback with `--network none` for the existing network namespace assertion, Node `24.8.0`, offline `npm ci --ignore-scripts` against the checked-in lockfiles, and installed dependencies from the existing runner image. The Mbed TLS and framework revisions were `0bebf8b8c7f07abe3571ded48a11aa907a1ffb20` and `dff9da04438d712f7647fd995bc90fadd0c0e2ce`. The browser lane passed unmodified on Chromium 141 after an initial timeout in the Logs dialog focus assertion on Chromium 159. No assertion, timing budget, or source selection was relaxed. Receipt, owner/profile/boot changes, and Pico terminal checks exercised existing management contracts. No companion change or new Pico completion source was introduced.

| Validation | Result |
| --- | --- |
| `pico-network-management-pair` from the checked-in workflow | Both `interop` and `browser` recipes passed. This includes `pi-network-runtime-regression-test`, `pico-https-management-interop-test`, `pico-control-interop-test`, actual shared Setup and Fleet routing, and both browser and source-selection checks. Before/after manifests matched in both lanes. |
| `pico-usb-management-pair` from the checked-in workflow | Passed the actual Pico `usb_management_driver` build, Pi USB clients, and strict negative contract tests, and `pico_usb_control_pair_test.js`, `pico_management_usb_pair_test.js`, and Fleet tests through the production pair. Before/after manifests matched. |
| `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 make -C src -j4 semantics-test SUDO=` | Passed on Debian 13 ARM64 with libgpiod C++ 2.2.1. Initial attempts hit runner link-memory pressure and an absent fixture machine ID. Both were corrected in the disposable runner. The realtime native fixture observed a missed launch window and passed its explicit fail-safe refusal check. The simulated launch fixtures also exercised successful launches. |
| `make -C src -j4 semantics-test-portable SUDO=` | Passed on macOS with the pinned local pairing provider. This is the simulated-only subset. |
| `make -C src -j2 history-observation-test history-observation-socket-test pi-managed-host-runtime-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=` | Passed on Debian 13 ARM64 with hardware access disabled and the latest focused replay tests. All seven separate-UID tests passed, including stalls, endpoint substitution, and deterministic shutdown. Both actual Linux runtime modes documented above passed. |
| `make -C src -j3 history-observation-test history-observation-wire-test application-state-installer-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=` | Passed on macOS with the pinned local pairing provider. Installer validation used generated fixtures. |
| Contract and handoff | The approved schema matched 27 valid and 25 invalid fixture expectations, 14 live framed request cases, and six emitted Linux dispatcher response documents. The linkage and whitespace checks passed. |

All runs were local. The exact recipe scripts, before/after manifests, and logs are retained in the local validation directory `/private/tmp/wsprrypi-history-slice4`. Whole-repository manifests include the accumulated pre-slice-4 producer work. The Linux and macOS focused tests include the additional slice-4 replay assertions. No hosted CI run was created for the uncommitted candidate.

### Measured resources

The local ARM64 Linux probe used the production typed store, socket, and wire dispatcher. The callback sample covered 120 accepted transitions at 20/s for six seconds and a 64-transition burst with publication paused, followed by complete drain. CPU-time samples included the timing probe overhead. Unfiltered wall-clock samples include preemption. The allocation witness counted C++ allocations on the callback thread. The full-store loss and replay tests separately forced overflow. The actual simulated scheduler independently exercised a paired WSPR run, a first-frame completion followed by a failed second frame, and shutdown while a reader was stalled.

| Measure | Result |
| --- | --- |
| Handoff | 184 captured transitions and zero C++ allocations or losses in the measured workload. CPU p99 29.50 μs, max 34.96 μs. Wall p99 33.21 μs, max 37.13 μs. |
| Fixed state | Store 199,560 bytes, including 64 handoff slots with 568-byte inputs. A full page copies 19,712 bytes of typed records within the replay limits. |
| Encoding and drain | A full 32-record page with deliberately rich typed context used 58,273 wire bytes, including framing. Measured C++ heap high water for dispatch, including the typed copy and output allocation, was 183,296 bytes. A ceiling-sized 8,192-byte request peaked at 31,384 C++ heap bytes. The separate reader drained 255 rich records in eight pages in 11.42–11.96 ms. The trial cadence is at least one drain per second and four pages/s with backlog. A stopped reader can still lose coverage. |
| Workers and sockets | The actual enabled backend added two workers and five peak sampled FDs, from 22 to 24 threads and 19 to 24 FDs. Each worker had a 262,144-byte usable stack and a 4,096-byte guard. Effective Linux `SO_RCVBUF` was 16,384 bytes and `SO_SNDBUF` was 65,536 bytes. A transient refused connection can use one additional FD. |
| Process memory | The actual backend peaked at 25,644 KiB RSS with repeated authorized reconnects, compared with 25,072–25,340 KiB in the two disabled samples. The actual USB management fixture with the observation workers added 588–592 KiB peak RSS. Largest observed addition was 592 KiB against the 8 MiB target. |
| Local control | Actual Pi `settings.read` IPC p99 was 2.34–2.64 ms disabled and 2.61–2.80 ms under a stalled reader and authorized reconnects. Worst comparison was +0.46 ms. The saved settings document stayed identical. |
| USB status | Actual Pi USB client and Pico endpoint production handlers reported p99 3.41–3.54 ms disabled and 3.15 ms under a stalled reader and authorized reconnects. All 2,115 reads preserved the idle target and execution state. The test loaded the producer in the Pi USB fixture process and used its existing host carrier. |

The read-rate sample covers retained typed evidence, with real separate reader credentials and Linux socket framing. The local control sample kept recovery-held saved state fixed, and the USB sample kept the existing management connection idle with respect to RF. An enabled transmitter's normal execution and cleanup were exercised separately through explicit simulation. The workload qualifies software resource budgets in the fixture environment. The observations give no physical USB, RF, installed-service, hard real-time scheduling, or deployment evidence.

## Hosted CI follow-up

The [first hosted run for `4d30fb34`](https://github.com/WsprryPi/WsprryPi/actions/runs/46185070635) passed both network lanes and the USB production pair. The table records the failures on the current CI profiles.

| Failed job | Cause and repair |
| --- | --- |
| [Linux non-hardware validation](https://github.com/WsprryPi/WsprryPi/actions/runs/46185070635/job/141103125545) | The RP1 source-wiring test expected the old scheduler calls. The new observation context changed a call signature and reformatted the native block. The test now checks the two commit paths between route admission and plan publication, including the native launch guard and acceptance. It ignores whitespace and the trailing observation context in that section. The failed RP1 step prevented later trace-producing steps from running, and the final hardware-access audit rejected those missing traces. |
| [macOS controller recovery on Xcode 27](https://github.com/WsprryPi/WsprryPi/actions/runs/46185070635/job/141103125503) | The new `wsprrypi::history` namespace collided with the machine-service test helper `history` under the fixture's namespace import. The fixture now uses `provision_pair_history` at each call site. |

Review of the RP1 job also found an existing fixture gap. The diagnostics test omitted the extracted `diagnostic_value` reader and still passed. It now runs the production reader against both a saved-route record and missing backend diagnostics, and checks for stderr. All repairs affect test fixtures. The published producer, hardware access audit, and Pi/Pico contracts retain their tested behavior.

The [non-hardware validation recipe](../../../.github/workflows/debian-non-hardware.yml) passed in a network-isolated Debian 13 ARM64 container as an unprivileged test user. This included full Linux semantics, the RP1 regression targets, simulated QRSS and WSPR, and the final audit of all six syscall traces. Before/after source manifests matched for the test candidate. The local runner used the pinned dependency cache and an `origin` URL matching the hosted checkout for executable naming.

The macOS controller-recovery recipe passed on an ARM64 macOS 27.0.1 host with the pinned local pairing provider selected explicitly. This included the controller binary audit, recovery matrix, nine pairing targets, and support tests. A separate Clang check reproduced the original name collision and accepted the corrected fixture with deployment target 27.0.

Adversarial source fixtures verified that harmless whitespace and observation-argument renaming pass, while removing either commit path or bypassing route admission, the launch guard, or native acceptance fails. Moving a commit ahead of admission, into a denial block, or after plan publication also fails. Diagnostics fixtures rejected a missing reader, a discarded saved route, and an invented fallback route. The local recipe commands and evidence are in `/private/tmp/wsprrypi-ci-46185070635-fixes`. The corrected candidate has no hosted result yet.

## Adversarial reassessment

The follow-up candidate is based on WsprryPi `4d30fb342bf85dcb9167a50c35f3b4ca2392ddf4` plus local producer and CI fixture repairs. The candidate uses WsprryPico `8dfb4c6e804a67f04255e1dbce31b826df8184c0` without edits and the same pinned TLS and browser tools. The closed major-1 schema and the approved source eligibility matrix still apply.

| Finding | Correction and regression surface |
| --- | --- |
| The opt-in pre-scan could mistake QRSS message content for the runtime switch. | The native option parser distinguishes the switch from an option value. The actual simulated binary exercises both literal message forms, valid enablement, abbreviated switches, assignments, and duplicate switches. Controller parsing accepts the full bare switch and reports the unsupported role during startup. |
| The forwarder could pass startup checks with direct journal group access. | Provisioning rejects both primary and supplementary `systemd-journal` membership for the forwarder. The separate-UID tests exercise both forms and accept journal membership for the helper alone. |
| A replay encoding rejection could appear on one page while discovery reported continuous coverage. | The producer records the rejection at its original sequence and keeps the loss episode visible in discovery, snapshots, and later pages. A repeated read of the same rejection preserves its sequence and coverage. The new wire assertion reproduces the original discovery discrepancy. |
| A late transmitter result could leave a contradicted completion in place. | Direct and native recurrence callback paths preserve a different transmitter outcome for a retained generation. A stale native callback bypasses scheduler cleanup and cannot invalidate a later execution. Tests cover duplicate evidence, late cleanup differences, a bound contradictory result, and a newer active generation. |

The engineering guide, Wsprry Insights handoff, and operator service setup instructions record the verified account and replay behavior. Subsequent [Pico replay checks](#slice-4-producer-closeout) verified that acknowledged completions and the overflow gap survived a receipt-owner restart.

The schema and semantic checks matched 27 valid and 25 invalid documents, plus 14 framed requests. Six responses from the final Linux dispatcher validated against the closed major-1 schema. The seven separate-UID Linux socket tests and simulated actual-main tests passed, including missing prerequisites, literal option-shaped messages, authorized replay, progress during a stalled request, and owned-socket removal at shutdown.

The final typed-store probe published 120 transitions at 20/s and a 64-transition burst with zero observed allocations or loss on capture. CPU p99 was 33.04 μs and the observed maximum was 35.79 μs. Dispatcher heap high water was 183,296 bytes for a rich 32-record page and 31,384 bytes for an 8,192-byte request. A complete page stayed within the wire cap at 58,325 bytes. The process probe saw two added threads and at most 536 KiB of peak RSS over the lower disabled sample. Under 1,225 refused connections during a stalled request and 1,663 authorized reconnects, control IPC p99 was 2.30–2.36 ms, compared with 2.34–2.40 ms disabled. Saved settings stayed identical across the sampling workload.

WsprryPi-Docs built with Sphinx from its local virtual environment. The updated service section was rendered in Chrome at 1,440, 390, and 360 pixels using the repository's existing design. The Impeccable review checked the prerequisite list, literal group names, navigation, link targets, and mobile wrapping. The page had no horizontal overflow, and existing long command examples retained their own scroll regions.

The full [Debian non-hardware recipe](../../../.github/workflows/debian-non-hardware.yml) passed with hardware access disabled, including Linux semantics, the repaired RP1 fixtures, deterministic QRSS and WSPR simulation, and the audit of all six syscall traces. The initial local attempt exhausted Docker memory during a concurrent link. The successful rerun used reduced concurrency. The appended root-only socket check passed and emitted a Git ownership warning for the disposable checkout. A separate root-only socket replay set the intended checkout as safe explicitly and passed without that warning.

| Final gate | Result |
| --- | --- |
| Network interoperability and browser lane | Both `pico-network-management-pair` recipes passed. Coverage included `pi-network-runtime-regression-test`, `pico-https-management-interop-test`, `pico-control-interop-test`, the actual Fleet and shared Setup surfaces, and Pico production HTTP and crypto in Chrome. |
| USB production pair | `pico-usb-management-pair` passed, including the actual Pico `usb_management_driver`, Pi `pico-usb-control-client-build` and `pico-usb-management-contract-test`, and `WsprryPi-UI/tests/pico_usb_control_pair_test.js` through production framing and handlers. |
| macOS | `make -C src -j4 semantics-test-portable SUDO=`, focused observation tests, simulated actual-main startup, and the macOS 27.0.1 controller recovery recipe passed. The pairing fixture passed the Clang syntax check with deployment target 27.0. |
| USB fixture resources | 1,888 readbacks preserved status and execution state. Observer load shifted p99 from 4.91–4.95 ms disabled to 4.81–5.03 ms enabled, within the trial budget. Peak RSS rose by at most 596 KiB. The reader drained 255 records in eight pages in 9.53–10.14 ms. |

The three carrier lane manifests match the frozen source pair before and after the recipes. The final source diff, exact local wrapper commands, manifests, and logs are in `/private/tmp/wsprrypi-history-adversarial-pass3`. Sphinx and Chrome evidence is in `/private/tmp/wsprrypi-history-adversarial-final`. The final reassessment found no further actionable findings in the four producer slices. All evidence is hardware-free. Hosted macOS verification uses macOS 27 on Apple silicon. Hosted CI verification and physical USB, RF, and installed service qualification remain separate.

## Item 9 Slice 4 Pico completion source proof

This section records the superseded polling investigation. The [Pico UDP contract](pico-udp/README.md) specifies acknowledged Station UDP with AP-only buffering. The earlier plan required periodic reads through the existing management owner while preserving normal session expiry. On Consumer Station and Consumer AP, both required authenticated reads refresh the Pico's rolling 30-minute idle timer. The Pi client also renews its idle timer after an authenticated reply. An observer that sends those reads would keep an otherwise idle session usable until its eight-hour absolute expiry. A Pi-only observer cutoff cannot undo the idle-time renewal applied by Pico to the shared session. [Pico session expiry](https://github.com/WsprryPi/WsprryPico/blob/8dfb4c6e804a67f04255e1dbce31b826df8184c0/src/network/consumer_radio.cpp#L367-L380), [Pico request dispatch](https://github.com/WsprryPi/WsprryPico/blob/8dfb4c6e804a67f04255e1dbce31b826df8184c0/src/network/consumer_radio.cpp#L709-L717), [Pi consumer client](../../../src/device_management/consumer_radio.cpp#L627).

| Source or gate | Verified behavior and open work |
| --- | --- |
| Same-response accepted context | The Pico foreground loop serializes management handling and job mutations. Operations builds the current job and current presentation from the same service in one foreground request. The accepted projection contains mode, duration, nullable planned UTC start, event count, a bounded frequency list, its truncation flag, and optional message context. A null planned start excludes LOAD-only presentation. [Operations handler](https://github.com/WsprryPi/WsprryPico/blob/8dfb4c6e804a67f04255e1dbce31b826df8184c0/src/network/api.cpp#L1119-L1141), [presentation](https://github.com/WsprryPi/WsprryPico/blob/8dfb4c6e804a67f04255e1dbce31b826df8184c0/src/rf/job_service.cpp#L1001-L1030). |
| Job ID and retention | The scheduler uses disjoint ID prefixes for WSPR and QRSS/FSKCW/DFCW, with the full planned UTC start in the suffix. Its shared strictly increasing durable cursor consumes message slots and reserves through the second slot before admitting either WSPR frame in a pair. JobService blocks a new load or arm for an ID while its terminal replay entry remains retained. Its default history capacity is eight and its default TTL is one hour. Replay entries disappear with terminal eviction or expiry. The generic JobService guard alone supplies no boot-wide uniqueness guarantee. An accepted proof still needs to delimit the scheduler-owned namespace, cursor reset, and boot fences, and the physical-occurrence deduplication rule. [Scheduler reservation](https://github.com/WsprryPi/WsprryPico/blob/8dfb4c6e804a67f04255e1dbce31b826df8184c0/src/standalone/scheduler.cpp#L324-L354), [cursor](https://github.com/WsprryPi/WsprryPico/blob/8dfb4c6e804a67f04255e1dbce31b826df8184c0/src/standalone/storage.cpp#L428-L454), [terminal eviction](https://github.com/WsprryPi/WsprryPico/blob/8dfb4c6e804a67f04255e1dbce31b826df8184c0/src/rf/job_service.cpp#L953-L976). |
| Terminal and granularity | Pico records `complete` after engine completion, successful disable, and an inactive output check. Success omits the `error` field. The terminal end time belongs to the Pico monotonic clock. A candidate joined record can describe a finite job. A frame, pair membership, encoded payload, RF measurement, or UTC end needs its own evidence. [Completion path](https://github.com/WsprryPi/WsprryPico/blob/8dfb4c6e804a67f04255e1dbce31b826df8184c0/src/rf/job_service.cpp#L732-L739), [terminal serialization](https://github.com/WsprryPi/WsprryPico/blob/8dfb4c6e804a67f04255e1dbce31b826df8184c0/src/rf/observation.cpp#L53-L70). |
| USB Management ownership | The existing Pi USB request path can reopen the Management CDC when disconnected and waits on USB admission using its ordinary management deadline. Any future observer path needs nonblocking admission within that owner, a no-open check, and measured cancellation. The completion design consumes management evidence only. [Pi target owner](../../../src/device_management/pico_management_target.cpp#L232-L250), [shared USB channel](../../../src/device_management/pico_usb_management_channel.cpp#L47-L77). |
| Consumer and contract | Wsprry Insights was the selected initial consumer. No implemented external major-1 reader was found in that checkout. Establish deployed consumer inventory before a major-1 rollout. The [current major-1 schema](contract-1.schema.json) and [fixtures](fixtures.json) still describe the producer. Major-1 schema, fixtures, join/cache implementation, and adoption are pending the source decision. |
| Resource and isolation gates | At the trial maximum, 128 entries at 1 KiB reserve 128 KiB for accepted payloads. Indexes, tombstones, handoffs, and metadata must also fit the 256 KiB join-state cap. Maximum replies, transport scratch, total producer growth, eight-profile fairness, ninth-profile refusal, and the 100 ms sweep budget still require measurements. The actual Pi/Pico carrier suites, feature assertions, macOS portable semantics, Linux full semantics, and separate-UID isolation remain pending for a feature candidate. |

The polling evidence ruled out background Consumer Station/AP reads under the existing session policy. The [current UDP proof](pico-udp/README.md) and [USB enrollment, boot generation, and receipt contract](pico-udp/enrollment-and-receipt.md) record the reviewed replacement, its checks, and the remaining approval and qualification gates.

The logging change removes the pending-launch message and its three USB-only job acceptance diagnostics. History uses device-owned finite completion and confirmed cleanup. The logging change leaves Consumer Station and Consumer AP session expiry behavior in place, so background polling remains blocked.

A Pico-originated completion delivery design is another pending transport decision. It would publish device-owned completion evidence to the enrolled Pi using independent device authentication, a bounded queue, and explicit replay and gap semantics. AP-only operation needs a reachable enrolled Pi or an independently reviewed carrier.

### Source-proof candidate and checks

WsprryPi was inspected at `531a1e6660f1903ad7bc3de25bebf0aa67bf9de3` on `devel`. The only pre-existing untracked path was `docs/development/ci-interop-critical-path-implementation-prompt.md`. WsprryPico was inspected and host-tested at clean `8dfb4c6e804a67f04255e1dbce31b826df8184c0` on `devel`. The workflow default from Pi's checked-in control provenance is `0ea040bcf90b28f74aa2fb9381e37613fc2d484c`. The only path difference between that pin and the inspected Pico checkout is `docs/configure.md`. The clean Wsprry Insights checkout was at `4970463a49bc207d3244e3aecd5e9076138477ae`. The host checks require no external TLS dependency. The workflow's network pair pins Mbed TLS at `0bebf8b8c7f07abe3571ded48a11aa907a1ffb20`, which was not used for these checks.

| Command | Result |
| --- | --- |
| `python3 -B scripts/generate_control_contract.py --source ../WsprryPico --check` | Passed for the inspected Pico checkout. |
| `make -C src history-observation-wire-test history-observation-packaging-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=` | Existing major-1 wire and service packaging fixtures passed on macOS. |
| `cmake -S ../WsprryPico -B /private/tmp/wsprry-item9-pico-source-proof-8dfb4c6e -G Ninja -DWSPRRY_PICO_BUILD_FIRMWARE=OFF -DWSPRRY_PICO_BUILD_TESTS=ON -DCMAKE_BUILD_TYPE=Debug` | Configured the Pico host-only fixture. |
| `cmake --build /private/tmp/wsprry-item9-pico-source-proof-8dfb4c6e --target consumer_radio_tests wsprrypico_core_tests -j 6` | Passed with a linker warning for a duplicate core library entry. |
| `ctest --test-dir /private/tmp/wsprry-item9-pico-source-proof-8dfb4c6e --output-on-failure -R '^(consumer_radio_tests\|wsprrypico_core_tests)$'` | Both passed. The existing Consumer Radio test proves the 30-minute expiry without traffic and shows authenticated status reads keep the session active past its original idle deadline, until the eight-hour absolute limit. Core coverage includes terminal retention and completion cleanup. These are host tests using simulated RF and a test crypto provider. [Idle and absolute expiry assertions](https://github.com/WsprryPi/WsprryPico/blob/8dfb4c6e804a67f04255e1dbce31b826df8184c0/tests/consumer_radio_tests.cpp#L791-L811). |

### Operator documentation reviewed

The WsprryPi-Docs checkout was clean at `051cf4656c82dc2d1b9e98982b2f3cd76bf97bd3`. On delivery, review the observation setup section (`docs/Command_Line_Operations/service_test_controls.md`) for carrier and session prerequisites, **Collect a Pico's USB logs** and **Journal history and retention** (`docs/User_Interface/Logs/index.md`) for provenance versus terminal coverage, the missing-observations section (`docs/Advanced_Operations/configuration_troubleshooting.md`) for gaps and expiry, and **Add the Pico in Fleet** (`docs/Install/pico.md`) for enrollment. The **Install or update Pico firmware over USB** section (`docs/User_Interface/Setup/Transmitter/index.md`) describes existing exclusive access and should be checked against the observer's cancellation/maintenance evidence once available. Operator edits and their build/render review require separate cross-repository authorization. No operator changes are needed for this source-proof result.

### Pending-launch diagnostic removal

The hardware-free logging candidate uses WsprryPi `b34b463e8571e495ddd56bbb59f2f951d8a38e7c` and WsprryPico `8dfb4c6e804a67f04255e1dbce31b826df8184c0` with their uncommitted diagnostic removal and documentation/test updates. The paired USB and network checks use the edited Pico producer. The network fixtures use Mbed TLS `0bebf8b8c7f07abe3571ded48a11aa907a1ffb20` with framework `dff9da04438d712f7647fd995bc90fadd0c0e2ce`. The removed USB diagnostics contributed no completion evidence. Both products' Pico-event forwarding policy refuses the pending-launch diagnostic, including both historical spellings. Existing journal records remain available under ordinary retention.

| Check | Result |
| --- | --- |
| `python3 -B scripts/generate_control_contract.py --source ../WsprryPico --check` | Passed against the edited Pico source. |
| `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 make -C src -j4 udp-logging-test usb-logging-test history-observation-wire-test pico-usb-control-client-build pico-usb-management-contract-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=` | Passed, including Pi relay refusal of both pending-launch spellings and native observation wire behavior. |
| `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 make -C src -j4 history-observation-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO= PAIRING_PROVIDER_ROOT=/private/tmp/wsprry-history-parity-provider.BhQvcJ` | Native Pi observation store and simulator paths passed, including confirmed completion, paired frames, and simulated failure and cleanup outcomes. |
| `ctest --test-dir /private/tmp/wsprry-item9-pico-source-proof-8dfb4c6e --output-on-failure -R '^(wsprrypico_core_tests\|standalone_tests\|clock_logging_tests\|udp_logging_tests\|usb_control_logging_tests\|consumer_radio_tests)$'` | Six passed on rebuilt Pico sources, including native scheduling, GPS-selected paired frame payloads, sender refusal, and the Consumer Radio idle-expiry behavior. |
| `WSPRRYPI_GPIO_DRIVE_REQUIRED=1 WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 node WsprryPi-UI/tests/pico_usb_control_pair_test.js src/build/management-network/pico_usb_control_client /private/tmp/wsprry-item9-pico-source-proof-8dfb4c6e/usb_management_driver` | Passed through production Pi framing and the rebuilt Pico USB driver. |
| `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 make -C src pi-network-runtime-regression-test pico-https-management-interop-test pico-control-interop-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO= PICO_SOURCE=/Users/lbussy/GitHub/WsprryPico MBEDTLS_SOURCE=/private/tmp/wsprrypi-478-validation/mbedtls MANAGEMENT_NETWORK_BUILD_DIR=build/item9-no-arm-log-network PAIRING_PROVIDER_ROOT=/private/tmp/wsprry-history-parity-provider.BhQvcJ` | Exited successfully with localhost access, including actual Consumer Station and Consumer AP paths. The actual second-IPv4 address rebind case skipped because this macOS loopback configuration lacks that address. The injected-address contract ran. The first run was blocked by sandbox loopback restrictions. |
| `cmake --build /private/tmp/wsprry-item9-no-arm-log-firmware-clean --target WsprryPico WsprryPico-Inhibited -j 8` | Both Pico 2 W firmware images linked and packaged using GCC 15.3.1, Pico SDK `079c6f39023649b154152db30f1d781e884879bc`, and local pinned picotool `6f6458d792b93685a11423b244a585eaa99eafcf`. The writable source copy had an identical base and patch. Both UF2 files retained the generic job-state diagnostic and excluded all three retired record codes. The earlier direct checkout build hit the SDK's source-touch check, which the writable copy resolved. |
| `docs/.venv/bin/python -B scripts/check_documentation.py` from WsprryPico | 88 Markdown sources, 22 HTML pages, and 1,875 local targets passed. |

## Item 9 Slice 4 implementation candidate

The user approved the Pico 8 KiB reservation and coordinated linker, installer, and rollback changes. The [implementation contract](pico-udp/enrollment-and-receipt.md) and [major-1 producer contract](contract-1.schema.json) describe the candidate. The code adds physical USB commissioning, verified boot-generation storage, a Station-only Pico retry sender, the separate Pi logging-worker ingress, durable SQLite receipt and publication, and the durable Pico cursor. The native Pi stream retains its record semantics within the current major-1 envelope.

The uncommitted source bases were WsprryPi `b34b463e8571e495ddd56bbb59f2f951d8a38e7c` and WsprryPico `8dfb4c6e804a67f04255e1dbce31b826df8184c0`, both on `devel`. The local Wsprry Insights checkout inspected for the handoff was `4970463a49bc207d3244e3aecd5e9076138477ae`. The paired TLS dependency was Mbed TLS `0bebf8b8c7f07abe3571ded48a11aa907a1ffb20` with framework `dff9da04438d712f7647fd995bc90fadd0c0e2ce`. Local carrier recipes copied the dirty source candidates and recorded tracked and untracked file digests. The checked-in CI clean-commit selection rule is separate from the local paired execution.

| Check | Evidence |
| --- | --- |
| Pico host `ctest` | Boot journal power-cut model and sender replay passed, including exact Completion and ACK bytes, no send while the Station route is unavailable, and volatile eviction. USB vectors passed through the production UMP1 endpoint with physical enrollment handler and fixture media. Native scheduler, Consumer Radio, field access, clock logging, and UDP logging host tests passed. |
| Pico firmware | `cmake --build pico-firmware --target WsprryPico WsprryPico-Inhibited -j 6` linked both variants and passed the linked-image and UF2 guard at the exclusive `0x103ea000` boundary. No device was programmed. |
| Pico installer and bundle | `python3 -B tests/usb_installer_tests.py` passed 186 tests. The Pico documentation environment ran `python -B tests/ci_bundle_tests.py` and passed 84 tests. These checks cover synthetic migration, rollback, readback redaction, frozen-source layout binding, and packaging. |
| Trial memory | The ARM object layout reports 12,640 bytes for the resident Pico sender object, including the 128 slots and sender metadata. The Completion value is 72 bytes and aligned to eight bytes. Packet buffers, stack peaks, minimum live heap, RF latency, and flash endurance remain target measurements. |
| Contract artifacts | All 35 UDP datagram vectors and 29 valid major-1 producer document fixtures passed. The Linux producer socket fixture exercises another 14 framed input cases, including limits and rejection before dispatch. |

The adversarial implementation review added durable write fences to repeat commissioning, activation, retirement, and receipt ACK paths after ambiguous storage outcomes. It also caught detached test-link inputs, previous-major frame fixtures, a USB parser that accepted only object roots, and a historical installer preflight that could retain secret bytes. The fixes were checked through the actual protocol owners and package fixtures.

The later [physical pass](#slice-4-first-physical-pass) verified physical USB commissioning, AP-only/Station rejoin, ordinary restart recovery, and installed service operation on the bench. The [physical qualification plan](pico-udp/physical-qualification.md#follow-on-execution-and-pass-criteria) retains extended cases. Measure the retry drain and multi-peer fairness, packet and stack/heap headroom, flash write latency and endurance, and Pi commit-to-ACK and WAL growth on the intended hardware and storage. Retain the trial's no-eviction policy until durable upstream handoff or authorized loss and compaction are approved. The deployed external reader inventory and migration remain rollout gates.

The sibling operator documentation checkout `051cf4656c82dc2d1b9e98982b2f3cd76bf97bd3` was reviewed without edits. On qualified delivery, update the observation setup section in `docs/Command_Line_Operations/service_test_controls.md`, **Add the Pico in Fleet** in `docs/Install/pico.md`, **Journal history and retention** in `docs/User_Interface/Logs/index.md`, and the missing-observations section in `docs/Advanced_Operations/configuration_troubleshooting.md` for commissioning, the AP-only buffer, and local-ACK versus downstream delivery.

The final software snapshot contains the uncommitted edits and the pre-existing diagnostic changes. Its sorted path/content aggregates are `563d354075978e3bbd5c7c32eb48ad0455224796cb189fead25a4adcb766f50a` for Pi and `a3418663f6a398ff984080f04ace09e159d41fae9f7d8ed67cf74f6491181b56` for Pico. These hashes identify the archived implementation snapshots. The current planning and validation records track qualification separately.

The Ubuntu hardware-free USB pair passed the production Pico `usb_management_driver`, `pico-usb-control-client-build`, `pico-usb-management-contract-test`, `pico_usb_control_pair_test.js`, `pico_management_usb_pair_test.js`, and the Fleet USB pair. Before/after source manifests matched. The Debian 13 full semantics run passed `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 make -C src -j4 semantics-test SUDO=` with libgpiod C++ 2.2.1. Its follow-up `make -C src -j4 history-observation-socket-test SUDO=` passed seven Linux socket tests. WsprryPico's `docs/.venv/bin/python -B scripts/check_documentation.py` passed 88 Markdown sources, 22 HTML pages, and 1,875 local targets.

The final hardware-free Ubuntu network pair passed `pi-network-runtime-regression-test`, `pico-https-management-interop-test`, `pico-control-interop-test`, the network Fleet pair, the real-browser shared Setup and recovery checks, and the separate browser matrix for Consumer Station/AP, logging, USB, and Fleet. The edited-source selection probe executed the selected Pico code and rejected missing and deliberately broken source. `history-udp-test`, `history-observation-wire-test`, `history-observation-socket-test`, `udp-logging-worker`, and `udp-logging-test` passed on the same snapshot. Both network lane manifests matched before and after execution. Local command scripts and test output are retained under `/private/tmp/wsprry-slice4-implementation.t9TUaN/`.

## Compact major-1 frame completion

The November 29, 2026 candidate uses WsprryPi `b34b463e8571e495ddd56bbb59f2f951d8a38e7c` and WsprryPico `8dfb4c6e804a67f04255e1dbce31b826df8184c0`, including the uncommitted History changes in both working trees. Both the authenticated UDP family and the framed observation socket use their single current major 1. The Wsprry Insights checkout was at `4970463` with local changes.

| Software check | Evidence |
| --- | --- |
| `make -C src history-udp-test history-observation-wire-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=` | The Pi decoder and HMAC checks covered 94 signed and malformed vectors. The receipt fixture checked duplicate and conflicting evidence, failed transaction without ACK, reopen, typed replay, and a retained timing-only receipt. Its original cursor remains readable as `incomplete_frame`. |
| `make -C src history-observation-socket-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=` on disposable Linux and `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 make -C src history-observation-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=` | Seven separate-UID socket tests passed, including 14 framed requests. The native observation store and simulated Pi scheduler tests passed. |
| Draft 2020-12 validation | All four schemas compiled. Thirty valid producer documents, twenty schema-negative documents, six serialized native responses, and the five-frame page returned after restart matched their expected results. The remaining negative fixtures describe semantic checks beyond JSON Schema. |
| `cmake --build <pico-host> --target standalone_tests history_boot_journal_tests` and `ctest --test-dir <pico-host> -R '^(standalone_tests\|history_boot_journal_tests)$' --output-on-failure` | Both Pico host tests passed. The native scheduler, encoder, and JobService supplied each integration frame. The fixture uses a software clock and RF engine. |
| RP2350 `cmake --build <firmware> --target WsprryPico` and maximum-width retry test | The production Pico 2 W firmware linked with the 96-byte completion and 120-byte entry assertions. The signed WSPR maximum was 464 of 480 bytes. The fixed-tone maximum was 450. All 128 maximum-width pending records drained through exact 374-byte ACKs, using 15,360 bytes for the retry array. The build produced ELF and UF2 artifacts. |
| [Isolated Linux UDP pair](../../../src/tests/history_udp_pair.compose.yaml) | The production unprivileged UDP worker received actual datagrams on an internal bridge and used its peer-credential-checked IPC to reach the Pi receipt owner. The Pico sender accepted ACKs from that path. The authorized reader used the production framed Unix socket. The first ACK was deliberately dropped. An identical retry after owner restart returned the same ACK and preserved one record. A second restart yielded the same page and an empty tail. |
| Per-frame assertions | Five independently checked frame records covered paired Type 2/3 with slots 120 s apart, standalone Type 1 with a four-character on-air grid, standalone Type 2 `AA0NT/Q` with alternate `AA0NT/00`, and explicit Type 3 `<AA0NT>` with hash 19169. In the single-frame cases the station settings changed after scheduler admission and before terminal cleanup. |

Both management suites passed locally in network-isolated Linux containers using the working candidate sources and the [network and USB workflow recipes](../../../.github/workflows/debian-non-hardware.yml). Network used Mbed TLS `0bebf8b8c7f07abe3571ded48a11aa907a1ffb20` with framework `dff9da04438d712f7647fd995bc90fadd0c0e2ce`. Pi and Pico source manifests matched before and after each lane. Subsequent edits were confined to tests, schema fixtures, and documentation. The final fixture sources and schemas were checked separately, including the five-frame exchange. No remote CI run was started.

| Carrier | Commands and results |
| --- | --- |
| Network | From the Pi `src` directory, `make pi-network-runtime-regression-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO= PICO_SOURCE=build/network-reference/pico MBEDTLS_SOURCE=build/network-reference/mbedtls`, `make pico-https-management-interop-test SUDO= PICO_SOURCE=build/network-reference/pico MBEDTLS_SOURCE=build/network-reference/mbedtls`, and `make pico-control-interop-test SUDO= PICO_SOURCE=build/network-reference/pico MBEDTLS_SOURCE=build/network-reference/mbedtls` passed. Fleet, controller HTTP, station and AP management, and the companion browser and source selection checks passed. |
| USB | Built the selected Pico `usb_management_driver`, ran its USB management vectors, and ran `make -C src pico-usb-control-client-build pico-usb-management-contract-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=`. `WSPRRYPI_GPIO_DRIVE_REQUIRED=1 node WsprryPi-UI/tests/pico_usb_control_pair_test.js src/build/management-network/pico_usb_control_client src/build/usb-reference/pico-host/usb_management_driver`, the independent USB management pair, and Fleet USB tests passed. |

The cross-build reported two host-picotool warnings about a message-free static assertion and duplicate static libraries. The disposable receiver's account setup reported its chosen test UID above the distribution's regular-user range. Both builds and the distinct-UID socket checks completed successfully.

To repeat the UDP pair, build `build/bin/history_udp_pair_host` and `udp-logging-worker` under the Pi simulated profile, and build Pico `standalone_tests` on the same Linux architecture. Set `HISTORY_PAIR_PI`, `HISTORY_PAIR_WORKER`, and `HISTORY_PAIR_PICO` to their absolute executable paths. Set `HISTORY_PAIR_IMAGE` to a matching Debian-family image providing the linked libraries, Python 3, and the user and group management commands. Use a fresh Compose project so its named volumes start empty. Both the receiver and Pico containers must exit successfully. The receiver writes the original five-frame replay page to `/sync/replay.json` and all final `read_pico` pages, including the overflow Gap and empty tail, to `/sync/overflow-pages.json`.

```sh
docker compose -p "$project" -f src/tests/history_udp_pair.compose.yaml up -d --pull never
docker compose -p "$project" -f src/tests/history_udp_pair.compose.yaml wait receiver pico
docker compose -p "$project" -f src/tests/history_udp_pair.compose.yaml ps -a
docker compose -p "$project" -f src/tests/history_udp_pair.compose.yaml down --volumes
```

The integrated path uses a synthetic pre-enrolled assignment. Physical USB commissioning, Station/AP transitions on hardware, installed services, RF accuracy, and downstream matching to actual receiver spots require their own evidence.

### Native WSPR frame evidence on major 1

The hardware-free native recurrence test completed a scheduled Type 2/3 pair through the production scheduler, transmitter, and History dispatcher. Both terminal records had the same run, frame indices 1 and 2, and their respective reserved UTC starts exactly 120,000,000,000 ns apart. The ordinary scheduler test also checked frame-local launch targets for immediate transmissions. It exercised both directions of the Type 2 overlap: `AA0NT/Q` and `AA0NT/00` gave `115d9ff353d67` at 37 dBm, with each record naming the other spelling. Their Type 3 follow-ups carried different payloads and hashes.

The native History and recurrence targets passed on macOS and Debian ARM64 with the simulated backend. Five native `read` pages containing six completed frames validated against the current schema. Five corresponding Pico frames matched the native station call, exact payload, alternate call, and hash through durable receipt, a lost ACK, receiver restart, and `read_pico` replay. All 30 positive and 30 negative fixture expectations passed. Both management carrier suites passed locally on Pi `b34b463e8571e495ddd56bbb59f2f951d8a38e7c` and Pico `8dfb4c6e804a67f04255e1dbce31b826df8184c0` with their working-tree changes. The network, browser, and USB fixture source manifests matched before and after execution.

## Slice 4 first physical pass

On 2026-11-29, the bench used ordinary Pico 2 W firmware from dirty `devel` at `8dfb4c6e804a67f04255e1dbce31b826df8184c0` (UF2 SHA-256 `05b61cf4b0a7f2cc1c30f07d4b01013778dbadf135415e58d74c6f7d5510bf9e`) and the ARM64 Trixie Pi executable from dirty `devel` at `b34b463e8571e495ddd56bbb59f2f951d8a38e7c` (SHA-256 `bfacfe2387a7c6bf74eed4d269468d136bb83cb38f8ca4341f5b553cc625dd2e`). The normal Pico installer preserved the contract-3 storage and recovered the postboot verification after USB re-enumeration. The Pi application-only install retained the RP1 package. The bench installer included the previously staged SQLite and AArch64 loader dependency mappings. The simulated Pi backend reached `ready` with its saved local transmission disabled after the startup planner fix. The enrolled USB serial was `1545B6EFBF78028C`, device `c2a3a2a314c948b50a8562a1aeb69669`, on port `1-1.3`. The collector admitted the Pico's Station IP `192.168.1.73` on wired `192.168.1.54:5514`.

Each bench job used one Type 1 WSPR frame, a 14,095,600 Hz dial, a nominal 14,097,100 Hz center, a duration of 110.592 s, and a device-side schedule expiry. Firmware drove Si5351 CLK0 through the existing attenuated combiner. SDRplay RSPduo `24051EC934` observed the signal on Tuner 1, 50 Ω. Each receipt can be checked against the USB terminal job, Pico boot, terminal monotonic timestamp, planned UTC, frame payload, and receiver on/off record. The separate-UID reader uses the production major-1 socket.

| Observation | Result |
| --- | --- |
| Station at 20:06:01 UTC | One device-confirmed completion, boot `af70c73d12b4040227ea40d070137975`, sequence 1, receipt position suffix `.2`. The frame encoded `AA0NT EM18 20`, payload `115d9ff30c454`, selector `none`. Median receiver peaks before, during, and after the frame were −90.7, −36.5, and −91.1 dBFS. |
| AP-only at 20:12:01 UTC | The Pico lost its Station address and automatically advertised `WsprryPico-0a59dd` on channel 3. Independent Wi-Fi scan and USB setup-AP readiness agreed. USB confirmed the second job completed on the same boot in holdover and the output returned inactive. The separate-UID reader still returned exactly the first completion with its original fields and position. The corresponding RSPduo medians were −90.8, −36.5, and −91.0 dBFS. |
| Replay after AP restoration | The test AP returned at 20:14:07 UTC. By 20:17:24 UTC the Pico had rejoined with its original Station IP and the reader had returned exactly two completions. The first record was identical. The second had the offline job's original boot, terminal timestamp, occurrence 2, sequence 2, and durable position suffix `.3`. The Pico setup AP was still reporting ready at Station rejoin. |
| Ordinary Pico restart and 20:20:01 UTC frame | The idle device acknowledged normal restart over USB. Boot `0f91ae2c1f854a62fb8005e99a1b12c6` rejoined its enrolled IP and synchronized UTC. The reader returned the third completion once, generation 2, sequence 1, position suffix `.6`, with the earlier two records identical. The receiver medians were −90.7, −36.7, and −91.3 dBFS. The restored schedule was disabled and the Si5351 reported `register_disabled`. |
| Physical UDP acknowledgment | On the test AP's `wlan1`, the third frame's 414-byte Completion and the 346-byte reverse ACK carried the same boot, generation, and sequence. The ACK referenced the exact SHA-256 of the unsigned Completion. The two packets were observed 75.657 ms apart. This is one exchange observed at the AP. |
| Pi persistence with Pico unplugged | With the idle Pico physically unplugged throughout, wspr5 restarted normally. Its Linux boot ID changed from `11cf5abf-dda7-489a-a581-74cb70f46ed6` to `793e85a7-24d6-4643-9e0a-1c8710f28e17`. Both services were active, readiness and the UDP listener returned to ready, and the reader returned the identical Pico page with all three completions and their original positions. |

After reconnection, the Pico rejoined its original `Bohica-IoT` network at `192.168.1.73` with its original time server. All saved configuration outside the Wi-Fi block matched the pretest snapshot. Scheduling was disabled, the Si5351 register was off, and the receiver returned a median of −90.7 dBFS over 11 one-second windows. A final read returned the same three completions. The refreshed firmware and executable remain installed.

The network and USB management pair suites passed on the frozen candidates. Source manifests matched before and after both runs. The isolated UDP pair verified a lost ACK, a duplicate after receipt-owner restart, and five durable frame records. All 59 History matching and metadata cases passed. The focused Pi startup and History UDP tests passed. The full dial semantics executable stopped in the skip-window fixture on both bench snapshots. The fixture bypassed station configuration acceptance and passed the default grid `ZZ99` to the planner. The corrected hardware-free suite verifies that the next frame uses the accepted identity `AA0NT` and grid `EM18` after the skip callback. It also verifies that malformed Type 3 callsigns are rejected before paired-plan selection. The [extended physical qualification cases](pico-udp/physical-qualification.md#follow-on-execution-and-pass-criteria) remain open.

### ACK-triggered abrupt reset on the external boot clone

**Passed.** Acknowledged completion durability across an abrupt kernel reset is qualified for this bench. Physical power removal is outside Slice 4.

On 2026-11-29, `wspr5` booted from the RTL9210 USB enclosure containing a WD_BLACK SN770 1 TB. Firmware reported USB boot, the FAT boot partition and ext4 root had clone PARTUUIDs `f5019893-01` and `f5019893-02`, and the History database was on the clone root. The internal Crucial NVMe remained unmounted for both trials. The Pi executable and Pico firmware were the candidates identified above. A capture on `wspr5a` matched both peer addresses, ports, assignment, Pico boot, sequence, expected slot, and the ACK's digest of the unsigned completion before releasing the preconnected SysRq trigger. The Mac retained the packet capture independently of the Pi.

| Trial | Observation |
| --- | --- |
| First frame, 21:16:01 UTC | The Pico completed the frame, and the receipt appeared at position suffix `.9`. The AP saw four completion datagrams during the original capture and no matching ACK before the deadline. The trigger did not fire. Subsequent captures showed further retries. |
| Isolating the ACK delay | The original worker repeatedly sought the journal tail in the collector loop while log export was disabled. With the cloned journal history present, the worker incurred major page faults, repeatedly reached its 32 MiB memory limit, and accumulated over 12 GB of disk reads. Temporarily matching the original disk's read-ahead did not restore timely ACKs. With 56 archived system journals temporarily moved outside the reader's search path and the default USB read-ahead restored, the next observed retry received a matching ACK in 72.894 ms. The worker's memory limit and current journal remained in place. The subsequent full-archive run below verifies the sender-journal fix. |
| Second frame, 21:24:01 UTC | The AP saw one completion and its matching reverse ACK 63.299 ms later. The Pico boot was `4a230d20b3d59c5eaadaf87ec5b75c5b`, generation 6, sequence 2. It sent Type 1 `AA0NT EM18 20`, payload `115d9ff30c454`, nominal center 14,097,100 Hz, selector `none`. Before/after AP-to-Mac clock samples put dispatch of the SysRq command about 36–40 ms after the observed ACK, assuming clock offsets stayed within the sampled bounds. The kernel's reset instant was not independently timestamped. |
| Fenced readback | The clone's Linux boot ID changed from `23212d1b-7158-4418-a306-d9caff54c28b` to `d62fbeaa-36b8-4eb5-a9dd-5f4e44dfcc0c`. An input rule blocked the Pico's History UDP before the collector worker started. Two major-1 `read_pico` reads each returned the exact ACKed frame once at `01.da35bb291683cd77cf4ad3966cf5a07a.10`, along with all four previous completions unchanged. Readback after removing the rule and again after restoring the archived journals gave the same five completions. |

The Pico returned to its original Station network and time server with its pretest non-Wi-Fi configuration, disabled scheduling, and CLK0 disabled. The RSPduo Tuner 1 median returned to −90.7 dBFS at handback, compared with −36.5 dBFS during the frame. The reset left zero-filled tails in the two ordinary on-clone instrumentation logs. Receiver statistics use their intact samples. The independent AP capture and the durable History row are complete. The unchanged EEPROM boot order remains in effect for future boots. The running Pi remained on the disposable clone. The local evidence and checksums are in `build/slice4-abrupt-20261129/`.

### Full-archive ACK verification on wspr5

On 2026-11-29, the full archive remained in its normal location throughout the repair verification. The inventory of 56 archived system journals matched by inode, name, size, and modification time before installation, immediately before scheduling, and after handback. Both worker builds ran with the same disabled log-export policy, enabled History collector, 32 MiB memory limit, two-task limit, Ethernet listener, and external SN770 boot. The installed ARM64 Trixie application SHA-256 was `35f141843623d788a40e6fae740d565585276f5a798f97bc5218b4be0e1bfbb3`. Its embedded worker and installed worker matched SHA-256 `1a0835c09928efa01087fcc10937f8af4ac84fff419a9cd29b6618287b9617d8`. The Pico ran the ordinary firmware identified in the first physical pass.

| Observation | Result |
| --- | --- |
| Disabled export, full archive | The previous worker held 109 journal mappings and read 349,491,200 bytes from storage in a ten-second sample. The fixed worker held zero journal mappings and its disk-read counter stayed at zero in ten-second samples before and after the RF run. |
| First-attempt ACK | For the 21:40:01 UTC frame, the AP recorded one 414-byte major-1 Completion and one reverse 346-byte ACK 75.919 ms later. The ACK named the SHA-256 of that exact completion. The capture contained no retry for this frame. This measures one completion-to-ACK interval at the AP. |
| Durable record | Two independent major-1 reads found the same six completions. The five baseline completions kept their original content and positions. The fresh frame appeared once at position suffix `.13`, Pico boot `5d7fccefc22bae487f51146cd08b493a`, generation 8, sequence 1, with payload `115d9ff30c454`. Its encoded fields, timing, RF center, and selector matched the wire. |
| Handback | The Pico returned to `Bohica-IoT` with its original time server and non-Wi-Fi configuration, schedule disabled and CLK0 off. RSPduo Tuner 1 measured median peaks of −90.6 dBFS before, −36.5 dBFS during, and −90.6 dBFS at handback. The fixed application and worker remain installed on the running clone. |

The [installed journal lifecycle regression](../../../src/tests/udp_logging_journal_lifecycle_test.py) runs a separate unprivileged worker with a private network and status directory. On the clone, `sudo python3 -B src/tests/udp_logging_journal_lifecycle_test.py /usr/local/bin/wsprrypi-log` verified disabled startup, enable, disable, and re-enable. The old worker failed the disabled-start assertion on the same archive. The ARM64 release, `udp-logging-test`, `history-udp-test`, all 12 logging-control tests, and the isolated UDP pair with a lost ACK, receipt owner restart, and five records passed. The local verification packet in `build/slice4-full-archive-ack-20261129/` includes the AP capture, reader pages, archive inventory, worker measurements, source and binary digests, test logs, and final device state.

### Slice 4 producer closeout

On 2026-11-29, the hardware-free [isolated History pair](../../../src/tests/history_udp_pair_test.py) ran the production Pico scheduler and sender with an inhibited RF engine, the unprivileged Pi UDP worker, the durable receipt owner, and the separate-UID major-1 socket reader. The original five frame cases passed. On a fifth Pico boot, 130 single-frame WSPR jobs completed with the Station route unavailable. The sender retained 128 and issued one signed overflow Gap covering completion sequences 1–2 when the route returned.

The fixture withheld the first Gap ACK from the Pico, read the committed Gap, restarted the receipt owner, and read the identical record before allowing a retry. The production sender retransmitted the same Gap bytes, received the identical ACK, and drained its queue. The reader found each retained completion from 3 through 130 exactly once with its expected job, occurrence, UTC slot, and payload. The original five frames remained intact. After a further owner restart, all five nonempty pages and the empty tail replayed identically. Across the five boots, History returned 133 completions, one Gap, and nine boot-boundary records.

| Final-source check | Result |
| --- | --- |
| Network management, interop, and browser lanes | Passed the production Pi network runtime, Pico HTTPS and control interop, Fleet and shared Setup, shipped browser handlers, source-selection checks, and logging and recovery browser tests. |
| USB management | Passed the actual Pico USB driver and vectors, Pi USB client and management contract, control pair, independent management pair, and Fleet USB pair. |
| History UDP | Passed in an isolated Docker Compose project with a fresh receipt store, the final worker, and both pair drivers. Both endpoints exited successfully. |

Both `devel` source snapshots included tracked and untracked candidate changes. The Pi base was `b34b463e8571e495ddd56bbb59f2f951d8a38e7c` and the Pico base was `8dfb4c6e804a67f04255e1dbce31b826df8184c0`. The before/after source manifests matched in all three management lanes and matched the working sources before this documentation closeout. Their SHA-256 digests were `e0fc1c29d961c1596bf2f5df266dbceb24c048094ce4f25ed6f041f0e7ef43cf` (Pi) and `6dd3eb0d1ce921388bc362da7d3d0a2625af7b54a1e9389cdcc3a9b63aae0426` (Pico). Network tests used Mbed TLS `0bebf8b8c7f07abe3571ded48a11aa907a1ffb20` and framework `dff9da04438d712f7647fd995bc90fadd0c0e2ce`. The first browser setup lacked a locked npm dependency in the offline cache. The complete browser lane passed after populating the cache from the lockfile.

The local evidence packet in `build/slice4-closeout-20261129/` contains the exact lane commands, source manifests, test logs, binary hashes, and socket replay pages. The [three-frame bench pass](#slice-4-first-physical-pass), [abrupt reset](#ack-triggered-abrupt-reset-on-the-external-boot-clone), and [full-archive ACK run](#full-archive-ack-verification-on-wspr5) supply the physical evidence. The [extended bench cases and measurements](pico-udp/physical-qualification.md#extended-qualification-bench) are deferred. Physical power removal is outside Slice 4.

#### Final adversarial assessment

The original replay fixture accepted five deliberately altered readbacks: a one-slot UTC shift across all jobs, a wrong Pico identity, a wrong filter selector, a boot closure attributed to another boot, and a reused publication cursor. The corrected [pair fixture](../../../src/tests/history_udp_pair_test.py) anchors each UTC slot to the input clock and schedule, checks the full WSPR frame and producer binding, checks boot closures and cursor uniqueness, and independently verifies the acknowledged message kind, identity, sequence, and digest. It rejected all five altered readbacks, plus a duplicated completion, a wrong missing range, and a missing Gap. The production Pico sender accepted the matching signed Gap ACK and rejected signed ACKs with a different boot, message kind, or digest.

The isolated History pair and both complete management suites passed on the corrected fixture. The Linux network interop, network browser, and USB lanes each verified the same before/after manifests. The tested source-manifest SHA-256 digests were `239f2d9fbd413e4eddd3560f05abea0495470ddf744f74d7559efb07c2c9ed88` for Pi and `6dd3eb0d1ce921388bc362da7d3d0a2625af7b54a1e9389cdcc3a9b63aae0426` for Pico, on the revisions recorded above. Both replay artifacts were byte-identical to the original closeout. All seven saved pages passed the major-1 schema. The final replay contained 143 distinct positions, including one overflow Gap for sequences 1–2 and all 128 retained completions from that boot.

Offline checks of the physical evidence reproduced the three-frame post-reboot readback, the acknowledged frame at position suffix `.10` after the abrupt reset, and the 75.919 ms full-archive ACK. The local evidence packet in `build/slice4-closeout-assessment-20261129/` contains the commands, manifests, mutation results, and replay pages. Slice 4 remains closed.

## Item 2 candidate qualification

The Pi candidate starts at `e2057f0b0dacdc82807ac5c83cde2ce794477b09` with coordinated Insights work based on `7837eb1aa249c838a4c7c8bcd1b98011946c2e52`. The isolated History UDP pair used the production sender from `9b228c1a3511f4c2fa17389d47094adc212bc8dc`. Results below cover development snapshots on these bases. The gated producer at `3a8b6d175db74b5a38efd54a3aed7f0c64922c42` passed the fourteen-day two- and eight-Pico workloads, forced pressure, separate-UID restart, migration, and crash matrix, isolated UDP pair, and full local network and USB management suites before production activation. All three management legs verified identical source manifests on entry and exit. The Pi manifest SHA-256 was `96678fd84f4a47e0632bbd3084374892fb719827c4c07e277ed16635fa0bee32` and the Pico manifest was `91cc20c68e01103c9b29f94529f2db06869e49114ddb7e1e4ea0a9288f13af4e`. [Pi candidate checks](https://github.com/WsprryPi/WsprryPi/actions/runs/46503264694) · [Packaged reader and PostgreSQL checks](https://github.com/WsprryPi/Wsprry-Insights/actions/runs/46503324058)

| Disposable fixture | Observed result |
| --- | --- |
| `make history-retention-migration-test HISTORY_TRIAL_SOURCE=/trial SUDO=` | The actual trial owner seeded empty, full (2,048 completions), sparse, pending, and retired stores. The candidate preserved read projections and assignments, rejected a corrupt migration, and resolved expired issued positions 1 and 3 to ordinals 1 and 2. Separate processes exited on each side of migration, publication, floor advancement, duplicate ACK fence, and clean-stop commits. Reopening distinguished each committed result from its rollback. |
| `make history-retention-load-test SUDO=` | Fourteen fixture days at two-minute intervals with one Pi and two Picos returned all 10,080 native and 20,160 Pico frames, with a sampled peak of 42,017,184 bytes. Eight Picos returned all 80,640 Pico and 10,080 native frames, with a sampled peak of 77,095,568 bytes. Callback CPU p99/max were 16.750/108.458 μs and 22.375/98.375 μs respectively. Neither workload observed early expiry. With an 8 MiB ordinary-page threshold, the independently checkpointed reader first observed early expiry at slot 510 in both lanes and still recovered all 12,960 frames over 1,440 slots with a 17,019,824-byte peak. At the end of each ordinary run the oldest surviving frame in each lane had a commit age of 604,680 seconds, one slot before the seven-day cutoff. The two- and eight-Pico wall-clock commit-to-ACK p99/max were 5.259/22.624 ms and 5.028/32.874 ms. Peak file measurements include both sides of commits and checkpoints. |
| Insights reader and collector | The candidate PostgreSQL 17 suite ran 95 tests. The Pi/Pico reference encoders passed all 59 matching cases. A separate cutover against the actual predecessor accepted 20 original delivery IDs with identical content and preserved seven central frame evidence rows through an offline interval, a process restart, and a lost acknowledgment. |
| Pinned WAL, capacity failure, and clock trust | A pinned reader held its original snapshot while an 8,729,376-byte store refused new intake and still durably fenced an exact retry, retired the authority, and zeroed its key. A dedicated 24 MiB tmpfs filled to capacity prevented migration and a subsequent ACK fence. Releasing the filler allowed the old evidence to reopen and the exact retry to succeed. Forward and backward jumps, unsynchronized reboot, and trust recovery left logical age unchanged through uncertain intervals. |
| Simulated scheduler and service entry points | A Linux simulated-only debug build completed the actual-main `--linux-fixture unprovisioned` and `provisioned` cases. Explicit initialization on the root-only command socket activated native-only observation. A separate-UID reader observed confirmed simulated completion, a stalled reader left the scheduler responsive, and orderly shutdown removed the socket. |
| Legacy assignment ambiguity | After 128 lifecycle and conflict positions have been consumed, the trial owner can retire a pending assignment without a public row and later overwrite its authority record. The migration regression constructs two valid histories differing in that retired assignment ID. Their complete SQL dumps are identical. No in-place migration can reconstruct that ID from either store. Migration fences every provable assignment and allows fresh commissioning with a new random ID and key. The upgrader verifies the old activated ID is refused even on a different Pico and a fresh commission succeeds. |

The separate reader resumed both original checkpoints after a producer process restart and reconciled 64 native and 128 Pico completions, including native run numbers reused by the second process. With the native SQLite writer deliberately stalled before commit and signed Pico intake waiting on the same writer, the scheduler callbacks exhausted the 64-entry handoff, recorded unknown coverage, and completed in 0.334 μs p99 and 0.708 μs maximum thread CPU time. The Pico intake committed after the stall cleared. The [protected storage measurements](pico-udp/enrollment-and-receipt.md#protected-storage-budget) include the indexes for eight Picos.

The production producer is `4f88caa8c97b33c9f28ddd70dda6255ac09dbc4a`, paired with Insights `cf56537761297ee85cfe3f013b620323730342cf` and Pico `9b228c1a3511f4c2fa17389d47094adc212bc8dc`. The unmodified production constructor migrated a full trial store and durably accepted completion 2,049. Rebuilding the [pinned station archive](../../../config/history-station.json) produced SHA-256 `d914fed28a414c587c654576f9c88905a82b5f57bbbfaa2712aa6d331ac36741`. The archive reports the reviewed Insights revision and contains the identical observation schema. The retained legacy archive pin serves explicit opt-out on older stations.

The activated producer repeated the fourteen-day ledger runs on disposable Linux. Both ordinary runs retained the seven-day window. The oldest surviving publication in each lane was 604,680 seconds old. Under forced pressure, both lanes first expired younger publications at slot 510. Peak sizes include SQLite, WAL, and SHM. The measured station used fixture time for age and the real monotonic clock for timing.

| Workload | Native / Pico frames reconciled | Peak bytes | Callback CPU p99 / maximum (μs) | Callback wall p99 / maximum (μs) | Commit-to-ACK wall p99 / maximum (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| Two Picos, 10,080 slots | 10,080 / 20,160 | 42,013,064 | 7.709 / 56.875 | 9.209 / 59.583 | 5.312 / 126.803 |
| Eight Picos, 10,080 slots | 10,080 / 80,640 | 77,148,888 | 8.417 / 54.250 | 9.458 / 57.916 | 2.942 / 52.902 |
| Eight Picos, 1,440 slots, 8 MiB ordinary allocation | 1,440 / 11,520 | 16,990,984 | 11.000 / 40.833 | 13.084 / 43.084 | 2.373 / 9.345 |

With a stalled SQLite writer and concurrent signed Pico intake, the activated producer's callback CPU was 0.750 μs p99 and 0.875 μs maximum. Wall time was 1.333 μs p99 and 1.875 μs maximum. A pinned reader reached 8,733,496 bytes under the reduced test allocation. New admissions stopped, and exact retry and retirement still committed. The separate reader recovered both prior checkpoints after a producer process restart. These measurements describe the disposable host. Target-media latency, power interruption, and physical RF qualification remain separate.

The Insights assessment checked sparse cursor and publication ordinal pairs against prior descriptors, returned records, and the head saved in the station spool. A contradictory count at a previously observed position was refused without changing the queued evidence or checkpoint. Both native consumers enforce the durable store's signed 64-bit head limit. The 95-test PostgreSQL suite, the 59 encoder cases, and the interrupted predecessor-queue drain all passed after these checks were added.

### Integrated sources and final checks

| Repository | Integrated source | CI |
| --- | --- | --- |
| WsprryPi `devel` | `8a07af7525d79ade58e3ad4f8bdeaba5c941708f` | [Feature](https://github.com/WsprryPi/WsprryPi/actions/runs/46508265451) · [Integration push](https://github.com/WsprryPi/WsprryPi/actions/runs/46518670522) · [Integration with selected Pico](https://github.com/WsprryPi/WsprryPi/actions/runs/46518755030) |
| WsprryPico `devel` | `9b228c1a3511f4c2fa17389d47094adc212bc8dc` | Selected production sender and management peer in the paired Pi runs |
| Wsprry Insights `main` | `4a7a648fc84e6b465ab0a686935291b719155b88` | [Feature](https://github.com/WsprryPi/Wsprry-Insights/actions/runs/46508284782) · [Integrated collector and station](https://github.com/WsprryPi/Wsprry-Insights/actions/runs/46518614500) · [Integrated handbook](https://github.com/WsprryPi/Wsprry-Insights/actions/runs/46518614664) |
| WsprryPi-Docs `devel` | `f9b03f2e21db774e1f937b6a737de40fe300403e` | [Feature](https://github.com/WsprryPi/WsprryPi-Docs/actions/runs/46502053591) · [Integrated handbook](https://github.com/WsprryPi/WsprryPi-Docs/actions/runs/46518697819) |

The Pi feature and integration checks used the committed sources. The local network interop, network browser, and USB runs independently hashed the actual files before and after each run. All three reported Pi SHA-256 `d8a5eb5fdf0153a751806f7bc186edfdb877fcc793dcc827baec228a9b19d523` and Pico SHA-256 `91cc20c68e01103c9b29f94529f2db06869e49114ddb7e1e4ea0a9288f13af4e`. The network suite selected Mbed TLS `0bebf8b8c7f07abe3571ded48a11aa907a1ffb20` and framework `dff9da04438d712f7647fd995bc90fadd0c0e2ce`. The [paired validation recipes](#required-paired-validation) exercised the production clients, Pico handlers, crypto, USB framing and acknowledgments, and journals. The separate Pi network fixture passed all 35 TLS cases. The additional History UDP fixture used the production standalone Pico sender, Pi receiver, and logging worker in an isolated Docker Compose network.

The integrated Insights source includes concurrent Phase 2 documentation. Packages rebuilt with `python3 packaging/build.py --revision 4a7a648fc84e6b465ab0a686935291b719155b88 --output /tmp/insights-packages` contained the same 44 station entries and 49 collector entries as the qualified feature packages. The only byte difference was the commit identifier in each archive's manifest. The station archive selected by Pi pins `cf56537761297ee85cfe3f013b620323730342cf`.

Linux runtime and database checks used disposable hardware-free fixtures. The reference encoder, installer policy, diagram, and operator handbook checks also ran on the development host. The migration fixture mounted the original trial sources at `/trial` and a dedicated empty 24 MiB tmpfs at `/pressure`. The Insights suite used a disposable PostgreSQL 17 instance. All 95 tests executed, the two reference encoders passed all 59 matching cases, and the interrupted upgrade retained 20 original deliveries and seven central frame records.

```sh
# WsprryPi, from src
make -j4 history-observation-test history-observation-wire-test history-observation-socket-test history-observation-packaging-test history-udp-test history-retention-admission-test history-retention-migration-test HISTORY_TRIAL_SOURCE=/trial SUDO=
python3 -B tests/history_retention_migration.py build/bin/history_trial_migration_fixture build/bin/history_retention_migration --empty-tmpfs /pressure
make history-retention-load-test SUDO=
make -j4 build/bin/history_udp_pair_host udp-logging-worker SUDO=
make -j4 debug BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
python3 -B tests/history_observation_runtime_test.py build/bin/wsprrypi_debug --linux-fixture unprovisioned
python3 -B tests/history_observation_runtime_test.py build/bin/wsprrypi_debug --linux-fixture provisioned

# WsprryPi, from the repository root
python3 -B scripts/tests/history_install_test.py
python3 scripts/generate_sqlite_data_model.py --check

# Wsprry Insights, from the repository root
HISTORY_PI_SOURCE=/pi HISTORY_TEST_ADMIN_DSN=dbname=postgres python -B -m unittest discover -s tests -p 'test_*.py' -v
python -B tests/station_cutover.py /legacy
python3 -B tests/spot_matching/verify.py --pi "$PI_SOURCE" --pico "$PICO_SOURCE"

# Operator handbook, using the repository virtual environment
python -m unittest discover -s tests -p 'test_*.py' -v
python -m sphinx -E -a -b html -n -W --keep-going docs docs/_build/html
```

The final review covered migration rollback, sparse cursor identity, conflicts after expiry, retirement under pressure, process-boot frame identity, atomic gap and checkpoint persistence, offline upgrade drain, and the packaged reader. All required software checks passed. The operator installation, forwarding controls, and troubleshooting sections were rendered and reviewed at 390 and 1,280 pixels. Target-media latency, physical power loss, and commissioned-device reassignment remain separate qualification work.

## Collector reassignment from Setup

Setup selects the Pi, previews the change, and dispatches the confirmed request over the authenticated paired connection. The selected station owns its destination, credentials, queue, and native and assigned-Pico checkpoints. Its installed commands are `destination` for readback, `request-destination` to record the pending change, and `enable-destination` to enable forwarding against the reviewed Pi, destination, and enrollment revision. Reassignment preserves the saved forwarding preference. Credential and trust transfer take place on the station. After a timeout, Setup must read the station state before attempting another change. The [station manifest](../../../config/history-station.json) selects the current archive. The [Insights interface](https://github.com/WsprryPi/Wsprry-Insights/blob/e49b9b2301398617f7f3f9c793b5bc0ab3f8cf2a/docs/transmission.md#change-a-stations-collector) and [station qualification record](https://github.com/WsprryPi/Wsprry-Insights/blob/e49b9b2301398617f7f3f9c793b5bc0ab3f8cf2a/engineering/development/station-destination.md) cover station-side admission, interruptions, reboot, and replay.

On November 30, 2026, the shipped Setup page at WsprryPi `e5460afe78d9b586ea3e58a556b257d7aad85dfa` exercised the production HTTP guard and paired management channel from a radio-free controller to a disposable Bookworm arm64 station. The earlier controller at `eb3357c0e979e295be03162c0d7bf0725237601f` returned HTTP 403 on the protected status read before the station adapter was called. The tested station archive was `wsprry-history-station-0.1.0.pyz` from Insights `b960d959cf0e74889f3386e115f7c133cdc29cd4`, SHA-256 `0b4591842c3c4e29e8c308302a330d0d160ba063cb4f732db91cdf3005a57352`, with compatible producer revision `195c138e57d239e1fab612511197f973b94d6be2`.

| Check | Observed result |
| --- | --- |
| Reassignment | Forwarding began off, with six native and assigned-Pico records in the queue and zero matching rows in either collector. Setup read the original destination with HTTP 200. Confirmation returned HTTP 200 after 11.0 seconds. The new destination was pending, uploads were held, and the six IDs, payload digests, and both source checkpoints were preserved. |
| Enrollment and enable | After protected enrollment, Setup showed the station ready with forwarding still off. Explicit enable returned HTTP 200 after 15.2 seconds within the 24-second exchange limit. Requests with missing or invalid CSRF tokens received HTTP 403. |
| Lost acknowledgment | The replacement collector committed the batch and dropped its first acknowledgment. After retry, its database contained exactly one row per original ID with all six payload digests intact. The former collector stayed offline with zero matching rows. The Pi queue contained zero of the tracked IDs. |
| Readback | Setup reported forwarding on, workers running, uploads permitted, and delivery accepted. The acknowledgment for `https://collector.fixture:8444` advanced from 16:32:46 to 17:56:33 UTC. Checking both origin and time distinguished fresh acceptance from an older receipt for the same address. The enabled transmitter startup option was reported as awaiting restart. |

The [paired browser regression](../../../WsprryPi-UI/tests/pairing_actual_browser_test.js) exercises protected status, accepted and refused mutations, and a delayed station response in the Debian browser job. The database and queue counts above came from a separate disposable-collector exercise with an already-paired station. Fresh pairing, live station restart, and RF operation were outside that exercise.

```sh
make -C src privileged-network-policy-test paired-insights-browser-test pi-pair-machine-service-test pi-pair-tls-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
(cd WsprryPi-UI && npm test && node tests/insights_setup_browser_test.js)
python3 -B scripts/tests/ci_execution_graph_test.py
```
