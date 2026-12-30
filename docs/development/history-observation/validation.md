# Observation producer validation

Use the [producer contract](README.md), the accepted Pi and Pico source revisions, and the matching workflow dependencies. Record the selected commits, dependency pins, commands, and results for each run. The [original qualification record](https://github.com/WsprryPi/WsprryPi/blob/b1e8f71b3848df6255e12973c9de4995ecc172b3/docs/development/history-observation/validation.md) identifies the tested builds and bench limits.

## Required paired validation

Run the complete checked-in `pico-network-management-pair`, `linux-pi-network-contracts`, and `pico-usb-management-pair` recipes with `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1`. Use the checkout instructions in the [workflow](../../../.github/workflows/debian-non-hardware.yml) to populate `src/build/network-reference/pico` and `src/build/usb-reference/pico` at the selected `PICO_SHA` before running the commands below. The build targets regenerate the host drivers and clients.

**Network**

```sh
python3 -B scripts/ci/selected_source.py verify "$PICO_SHA" src/build/network-reference/pico
python3 -B scripts/generate_control_contract.py --source src/build/network-reference/pico --check
make -C src -j2 management-network-unit-build management-tls-probe-build SUDO=
make -C src pico-https-management-interop-test SUDO= PICO_SOURCE=build/network-reference/pico MBEDTLS_SOURCE=build/network-reference/mbedtls
make -C src pico-control-interop-test PICO_CONTROL_BROWSER=1 SUDO= PICO_SOURCE=build/network-reference/pico MBEDTLS_SOURCE=build/network-reference/mbedtls
```

Set `CHROME_BIN` to the local Chrome executable if needed. With `PICO_CONTROL_BROWSER=1`, the controller HTTP test runs the target editor and shared Setup browser scenarios in the same session. Omit the flag for standalone HTTP checks without Chrome.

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


## Producer and receipt checks

Run the [isolated History pair](../../../src/tests/history_udp_pair_test.py) with RF inhibited. Exercise completion, explicit gaps, replay after a dropped acknowledgement, and receipt-owner restart. Acknowledge only after durable commit. Compare the retransmitted bytes and the stored receipt. Count a duplicate only once. Preserve the separate limits for replay storage and full-archive handling.

## Physical evidence

The [bench procedure](pico-udp/physical-qualification.md) requires separate authorization. The tested pair demonstrated receipt durability across an ACK-triggered abrupt kernel reset on an external boot clone. That observation covers the tested configuration only. It does not establish power-loss durability or RF performance.

## Collector reassignment from Setup

Setup selects the Pi, previews the change, and dispatches the confirmed request over the authenticated paired connection. The selected station owns its destination, credentials, queue, and native and assigned-Pico checkpoints. Its installed commands are `destination` for readback, `request-destination` to record the pending change, and `enable-destination` to enable forwarding against the reviewed Pi, destination, and enrollment revision. Reassignment preserves the saved forwarding preference. Credential and trust transfer take place on the station. After a timeout, Setup must read the station state before attempting another change. Insights owns station installation and upgrades. Forwarding requires the matching observation schema. The [Insights interface](https://github.com/WsprryPi/Wsprry-Insights/blob/e49b9b2301398617f7f3f9c793b5bc0ab3f8cf2a/docs/transmission.md#change-a-stations-collector) and [station qualification record](https://github.com/WsprryPi/Wsprry-Insights/blob/e49b9b2301398617f7f3f9c793b5bc0ab3f8cf2a/engineering/development/station-destination.md) cover station-side admission, interruptions, reboot, and replay.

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
