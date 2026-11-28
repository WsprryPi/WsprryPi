# Observation producer validation and handoff

This manifest records the selected source pair, the software validation through slice 4, the operator documentation review, and the remaining physical qualification.

## Inspected source pair and dependencies

| Source | Local ref and revision | Candidate status |
| --- | --- | --- |
| WsprryPi | `devel`, `33755200527c7f272b288f26a40353f16a6f6d25`, tree `0e576fdff7c0654a91a2cebfb1dc6485fc5c4997` | Clean before work. The uncommitted candidate includes the approved contract and fixtures, parent-owned capture and replay, Linux transport and opt-in, and focused tests. |
| WsprryPico | `devel`, `8dfb4c6e804a67f04255e1dbce31b826df8184c0`, tree `9355a884bc035961fc47bb82b151990cbaa0c2f4` | Clean. This is the explicit candidate for paired validation. The vendored contract provenance pin `0ea040bcf90b28f74aa2fb9381e37613fc2d484c` is a separate earlier source revision. Select the inspected candidate explicitly when validating the implementation and rerun exact contract parity. |
| Wsprry History | `main`, `c19e63385407445c67f5717ea749a2f0b20abc59`, tree `d7fe776ae2fb5225757a077be430fdaf5bd09d38` | Clean. Consumer authority is the [History plan at the inspected revision](https://github.com/WsprryPi/Wsprry-History/blob/c19e63385407445c67f5717ea749a2f0b20abc59/docs/development/transmission-history-grafana-plan.md). |
| Network test TLS | Mbed TLS `0bebf8b8c7f07abe3571ded48a11aa907a1ffb20`, recursive submodules at that tree's gitlinks | Apply the workflow's pinned source selection. The host Pico test uses this dependency with Pi OpenSSL. |
| USB host driver | Ubuntu 24.04 with workflow-provided CMake, C++, Node, OpenSSL, SQLite, and Python | Configure the selected Pico source with `WSPRRY_PICO_BUILD_FIRMWARE=OFF` and `WSPRRY_PICO_BUILD_TESTS=ON`. SDK, ARM firmware toolchain, real USB, and network TLS are outside this driver build. |
| Network browser fixtures | Node `24.8.0` at the checked-in setup action pin, lockfile dependencies using `npm ci --ignore-scripts`, and runner Chrome | Preserve both network workflow matrix recipes. Browser fixtures exercise existing code paths. |

Both platform recipes and setup steps come from [Debian Non-Hardware CI](../../../.github/workflows/debian-non-hardware.yml). For each executable candidate, record the Pi and Pico commit/tree hashes and hash the actual source bytes before and after the complete suite. An uncommitted Pi test export must include its candidate diff and new file manifest. Explicitly select the same intended Pico SHA for the network and USB suites and check the bundled control contract against it. Never use a generated manifest, checkout substitution, or firmware build from a different source pair as proof.

## Required paired validation

Run the complete checked-in `pico-network-management-pair` and `pico-usb-management-pair` recipes with `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1`. These commands anchor the minimum carrier coverage inside those recipes.

**Network**

```sh
python3 -B scripts/ci/selected_source.py verify "$PICO_SHA" src/build/network-reference/pico
python3 -B scripts/generate_control_contract.py --source src/build/network-reference/pico --check
make -C src -j2 wtp-network-tools-build BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
make -C src pi-network-runtime-regression-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
make -C src pico-https-management-interop-test SUDO= PICO_SOURCE=build/network-reference/pico MBEDTLS_SOURCE=build/network-reference/mbedtls
make -C src pico-control-interop-test SUDO= PICO_SOURCE=build/network-reference/pico MBEDTLS_SOURCE=build/network-reference/mbedtls
```

Keep the retained Fleet and production browser tests, TLS observer/catalog checks, actual Pico browser/HTTP drivers, and shared Setup/Fleet validation in the workflow. Use its disposable network namespace prerequisites for fixture networking.

**USB**

```sh
python3 -B scripts/ci/selected_source.py verify "$PICO_SHA" src/build/usb-reference/pico
python3 -B scripts/generate_control_contract.py --source src/build/usb-reference/pico --check
cmake -S src/build/usb-reference/pico -B src/build/usb-reference/pico-host -DWSPRRY_PICO_BUILD_FIRMWARE=OFF -DWSPRRY_PICO_BUILD_TESTS=ON -DCMAKE_BUILD_TYPE=Debug
cmake --build src/build/usb-reference/pico-host --target usb_management_driver -j2
make -C src pico-usb-control-client-build pico-usb-management-contract-test wtp-fleet-operations-driver-build build/bin/pico_management_usb_pair_client BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
WSPRRYPI_GPIO_DRIVE_REQUIRED=1 node WsprryPi-UI/tests/pico_usb_control_pair_test.js src/build/wtp-network/pico_usb_control_client src/build/usb-reference/pico-host/usb_management_driver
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
| Resource and isolation | Compare disabled and enabled hardware-free runs. Instrument a fixed-size handoff, saturated queues, copy/encoding byte counts, publisher and requester timing, maximum FDs, effective socket-buffer and stack sizes, process RSS, and control/USB latency. Report the sustained/burst rates, page frequency, p99 and maximum cost, and measured coverage outcome against the [trial targets](README.md#ordering-and-resource-envelope). Confirm unaffected normal RF-admission decisions in software fixtures. |
| Platform and packaging | Test disabled POSIX/native/portable controller builds, Linux missing-prerequisite failure, a disposable enabled Linux fixture, and packaged unit behavior via fixture generation. Run `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 make -C src semantics-test SUDO=` on Linux with libgpiod C++ headers, or `make -C src semantics-test-portable SUDO=` on macOS/portable hosts as the explicit simulated-only subset. Select applicable local control, event feed, scheduling, managed-owner, and installer-fixture regressions. |
| Engineering and operator docs | Confirm the final shipped flag, witness commands, schema, limits, endpoint ownership, sources, replay coverage, and unavailable conditions in the producer guide and [application-control README](../../../src/application_control/README.md). Test links and isolation claims against the actual implementation. |

Read [the simulator contract](../../simulated-backend.md) and the Makefile targets before running them. Preserve parent/component test boundaries. Physical RF, actual USB attachment, GPIO/I²C/timing, and installed service behavior need separate evidence and authorization. History ingestion remains a separate repository and deployment gate.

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

The initial runs used the simulated-only profile. Slice 4 results below add full Linux semantics, both production carrier suites, resource measurements, and the [consumer handoff](consumer-handoff.md). Physical RF, installed services, and Wsprry History ingestion require separate qualification. Pico completion coverage remains separate work within TODO item 9.

## Slice 4 integrated evidence

The paired recipes selected the revisions above, with the working Pi diff plus every nonignored untracked candidate file included in the before/after source manifest. The frozen Pi manifest SHA-256 is `0ba6b9729feaaea5c4900993d06e395727a54c2d99d09b3638e5ced2b8856567`. The selected Pico manifest SHA-256 is `e6ec8f3dff963109012cb95ee50f012bb0c8c2b816ce25b06ce2f5d4d62f42f5`. The current Pi production code, C++ build recipe, schema, and fixtures match that export. The subsequent changes are documentation and the focused replay tests for a terminal that arrives after retention expiry and a snapshot taken during publication.

The local runner extracted the shell commands from the checked-in workflow. The Ubuntu 24.04 ARM64 containers used private loopback with `--network none` for the existing network namespace assertion, Node `24.8.0`, offline `npm ci --ignore-scripts` against the checked-in lockfiles, and installed dependencies from the existing runner image. The Mbed TLS and framework revisions were `0bebf8b8c7f07abe3571ded48a11aa907a1ffb20` and `dff9da04438d712f7647fd995bc90fadd0c0e2ce`. The browser lane passed unmodified on Chromium 141 after an initial timeout in the Logs dialog focus assertion on Chromium 159. No assertion, timing budget, or source selection was relaxed. Receipt, owner/profile/boot changes, and Pico terminal checks exercised existing management contracts. No companion change or new Pico completion source was introduced.

| Validation | Result |
| --- | --- |
| `pico-network-management-pair` from the checked-in workflow | Both `interop` and `browser` recipes passed. This includes `pi-network-runtime-regression-test`, `pico-https-management-interop-test`, `pico-control-interop-test`, actual shared Setup and Fleet routing, and both browser and source-selection checks. Before/after manifests matched in both lanes. |
| `pico-usb-management-pair` from the checked-in workflow | Passed the actual Pico `usb_management_driver` build, Pi USB clients and strict negative contract tests, and `pico_usb_control_pair_test.js`, `pico_management_usb_pair_test.js`, and Fleet tests through the production pair. Before/after manifests matched. |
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
