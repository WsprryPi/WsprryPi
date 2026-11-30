# Fix the protected Insights routes and verify delivery from Setup

Work in WsprryPi, starting from `devel`. The failure was reproduced at `eb3357c0e979e295be03162c0d7bf0725237601f`. Deliver the route-policy fix, a regression in the normal test suite, and evidence that an operator can move a paired station’s backlog from the shipped Setup page through durable acceptance at the replacement collector.

## Reproduction

On a radio-free controller with an already-paired simulated Pi, Setup listed the station and read its target context. The next request, `GET /api/control/v1/targets/<pi-id>/insights`, returned HTTP 403 with `unauthorized`. Setup displayed “Station unavailable.” The station adapter received no invocation. A compiled probe of the production classifier returned `reject` for both Insights methods and `protected_operation` for the neighboring settings GET and PUT. The existing browser regression supplies its own HTTP responses for Insights, which explains why it passed. [Route classifier](../../../src/privileged_network_policy.cpp) · [Existing browser fixture](../../../WsprryPi-UI/tests/insights_setup_browser_test.js)

The same pinned station, exercised separately through WsprryPi’s Linux adapter, preserved two queued payloads and both lane checkpoints. After protected provisioning and explicit enable, the replacement committed both IDs, dropped a reply, and retained one row per ID after retry. The station removed both IDs and reported a fresh acceptance at the replacement. The missing evidence is this outcome reached from Setup.

## WsprryPi fix and regression

1. In `classify_privileged_http_operation`, classify exactly GET and PUT on `/api/control/v1/targets/<32 lowercase hex device ID>/insights` as `protected_operation`. Reuse the existing target-ID and exact resource checks. Keep the production request guard, session and CSRF checks, paired-target authorization, and station identity and revision checks on the path. [Production request guard](../../../src/web_server_request_guard.cpp) · [Mutation authorization](../../../src/wtp_integration/management_browser_session.cpp)
2. Add a regression that fails on the baseline 403. Drive Read and a confirmed destination change from the shipped Setup page through the production HTTP guard, the real browser management session, and authenticated paired dispatch. An already-paired hardware-free fixture is sufficient. Use the existing real pairing fixture where practical. Assert that the GET returns the selected Pi’s state and that the authorized PUT reaches that Pi once. Assert that preview and refresh send no mutation. [Real pairing fixture](../../../src/tests/pi_pair_browser_fixture.cpp) · [Setup client](../../../WsprryPi-UI/data/insights-setup.js)
3. Verify both methods are classified as protected. Exercise a PUT with missing or invalid CSRF authorization and check that the station state stays unchanged. Cover rejection of a malformed device ID, a sibling path such as `insights/extra`, and an unsupported method. Keep these cases in the normal regression command so a future omission fails CI.

## Archive to install on the station

| Item | Pin |
| --- | --- |
| Archive | `wsprry-history-station-0.1.0.pyz` |
| Insights source revision | `b960d959cf0e74889f3386e115f7c133cdc29cd4` |
| Archive SHA-256 | `0b4591842c3c4e29e8c308302a330d0d160ba063cb4f732db91cdf3005a57352` |
| Compatible producer revision | `195c138e57d239e1fab612511197f973b94d6be2` |

Build from the Insights checkout and verify the artifact before installing it on a disposable Raspberry Pi OS Bookworm arm64 guest. The earlier station archive also carries version `0.1.0`. [WsprryPi station manifest](../../../config/history-station.json) · [Installed command and readback contract](https://github.com/WsprryPi/Wsprry-Insights/blob/e49b9b2301398617f7f3f9c793b5bc0ab3f8cf2a/docs/transmission.md#change-a-stations-collector) · [Archive qualification](https://github.com/WsprryPi/Wsprry-Insights/blob/e49b9b2301398617f7f3f9c793b5bc0ab3f8cf2a/engineering/development/station-destination.md)

```sh
python3 packaging/build.py --revision b960d959cf0e74889f3386e115f7c133cdc29cd4 --output /tmp/insights-packages
cd /tmp/insights-packages
printf '%s  %s\n' 0b4591842c3c4e29e8c308302a330d0d160ba063cb4f732db91cdf3005a57352 wsprry-history-station-0.1.0.pyz | sha256sum -c -
```

## Browser-to-collector acceptance

1. Use a radio-free controller, a paired simulated Pi with the installed Linux adapter and pinned archive, and two disposable HTTPS collectors with distinct station credentials and independently queryable databases. Start with forwarding saved off, a known backlog from the native and assigned-Pico lanes, and the former collector offline. Record the queue IDs and payload digests, both checkpoints, the Pi identity, and the last acceptance time and origin. Confirm the tracked IDs are absent from both databases.
2. In Setup, select the Pi, enter the replacement HTTPS origin, and review the original and replacement destinations. Confirm reassignment. Read back pending enrollment, saved forwarding off, and uploads held. Compare the retained records and checkpoints. Supply the replacement credential and any required trust through the existing protected transfer procedure. Refresh Setup and verify the replacement is active, enrollment is ready, and forwarding is still off. Keep credential material out of the browser and test output.
3. In Setup, explicitly enable forwarding for the reviewed Pi and origin. Have the replacement fixture discard the first successful acknowledgment **after** its database commits. Let the station retry. Keep the former collector offline throughout. Use the installed command for independent observations and protected provisioning. Drive reassignment and enable through Setup.
4. Query by Pi and original delivery ID. Require exactly one durable replacement row per tracked ID with its original payload digest, zero matching former-collector rows, and removal of every tracked ID from the station queue. Capture the dropped-reply evidence. Refresh the same Pi in Setup and verify that its displayed acceptance time advanced from baseline and its acknowledgment origin matches the replacement. This also covers a fixture with a historical receipt for that same address.

Report the WsprryPi revision and diff tested, archive digest, exact test commands, pre-fix and post-fix HTTP outcomes, and database and queue counts. Include the final Setup readback and distinguish any failed or unexecuted step. Keep implementation in WsprryPi and exercise the existing station package and collector protocol on disposable fixtures. Fresh pairing, live stations, and RF operation are outside this repair.

## Verification on the repaired controller

The shipped Setup page reproduced HTTP 403 on the baseline. On WsprryPi `e5460afe78d9b586ea3e58a556b257d7aad85dfa`, an actual browser reached the production HTTP guard and authenticated paired channel. The target was a disposable Bookworm arm64 station using the archive and digest above. The newly added paired browser regression runs in the production Debian browser job. It checks protected status, valid and refused mutations, and a station response delayed beyond eight seconds. The original 24-second exchange limit still applies.

The independent delivery exercise began with forwarding off, six tracked native and assigned-Pico records, both source checkpoints, and zero matching rows in either collector database. Setup read the original destination with HTTP 200. The confirmed reassignment returned HTTP 200 after 11.0 seconds. Readback showed the replacement pending, forwarding off, and uploads held. The original IDs, payload digests, and both checkpoints matched before protected enrollment. The next Setup read showed enrollment ready and forwarding still off. Explicit enable returned HTTP 200 after 15.2 seconds.

The replacement discarded the first acknowledgment after committing the batch. After retry, its database contained one row per original ID and all six original payload digests matched. The former collector remained offline, its database contained zero matching rows, and the Pi queue contained zero of the six tracked IDs. Setup reported forwarding on, workers running, uploads permitted, and delivery accepted. Its acknowledgment from `https://collector.fixture:8444` advanced from 16:32:46 to 17:56:33 UTC on November 30, 2026. The existing historical receipt named the same address, so the time advance was checked independently. The transmitter startup option was on and Setup correctly showed the running process awaiting restart.

The hardware-free regression commands from the WsprryPi root are:

```sh
make -C src privileged-network-policy-test paired-insights-browser-test pi-pair-machine-service-test pi-pair-tls-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
(cd WsprryPi-UI && npm test && node tests/insights_setup_browser_test.js)
python3 -B scripts/tests/ci_execution_graph_test.py
```
