# TODO

Status: ▧ not started · ⏳ in progress · ✅ complete.

Remaining feature items:

1. ▧ Implement I²C band selection for [issue #470](https://github.com/WsprryPi/WsprryPi/issues/470).

   - ▧ Implement Pi-local I²C band selection for [issue #470](https://github.com/WsprryPi/WsprryPi/issues/470). Follow [Prompt 1a for WsprryPi](release_tools/Issue%20470%20I2C%20Band%20Selection%20Implementation%20Prompt.md).
   - ▧ Implement Pico-local I²C band selection for [issue #470](https://github.com/WsprryPi/WsprryPi/issues/470). Follow [Prompt 1b for WsprryPico](release_tools/Issue%20470%20Prompt%201b%20Pico%20I2C%20Band%20Selection%20Implementation.md).

2. ✅ Implement shared device Setup controls and device-owned solar day/night and gray-line scheduling, including remote devices and concomitant Docs updates. Track [WsprryPi issue #473](https://github.com/WsprryPi/WsprryPi/issues/473) and follow the [implementation plan and prompt](docs/development/device-owned-solar-scheduling-plan.md).

3. ✅ Review WTP's remaining role alongside device-owned scheduling and management APIs. Decision: retire WTP while preserving device-owned recurring scheduling, management APIs, and shared execution/safety machinery. Follow item 4 for implementation.

4. ✅ Retire WTP while preserving device-owned recurring scheduling and management APIs.

5. ▧ Keep HTTP/80 as the Pi and Pico dashboard default. Add [optional HTTPS with a local shack CA and automatic LAN renewal](docs/development/browser-hop-security-plan.md). Track [WsprryPi issue #476](https://github.com/WsprryPi/WsprryPi/issues/476). [Implementation prompt](docs/development/browser-hop-security-implementation-prompt.md)

6. ✅ Implement the Fleet Operations device selector, per-device status and controls, required coordinated Pi/Pico changes, documentation, and validation. Follow the [implementation prompt](release_tools/Fleet%20Operations%20Implementation%20Prompt.md).

7. ✅ Deliver controller-only installation and qualified Linux, macOS, and Windows host support. Track [WsprryPi issue #475](https://github.com/WsprryPi/WsprryPi/issues/475), read the [implementation plan](docs/development/controller-only-linux-plan.md), and follow the [implementation prompt](docs/development/issue-475-implementation-prompt.md).

8. ✅ Implement SQLite persistence and the separate web service. Follow the [implementation prompt](docs/development/sqlite-web-service-implementation-prompt.md) and [storage/process contract](docs/development/sqlite-storage-contract.md). Local software validation is complete; operator-documentation follow-ups and live installation/Pi qualification remain recorded in the contract.

9. ⏳ Implement WsprryPi supply-side observations and Wsprry History collection for reception charts and confirmed-completion transmission history. Track [WsprryPi issue #477](https://github.com/WsprryPi/WsprryPi/issues/477). Each implementation slice requires its own authorization.

   - ⏳ WsprryPi producer. Follow the [implementation prompt](docs/development/history-observation-producer-implementation-prompt.md).
     - ✅ Slice 1. Contract and feasibility.
     - ✅ Slice 2. Native execution evidence and volatile store for transmissions each Pi executes locally.
     - ✅ Slice 3. Dedicated Linux transport and opt-in lifecycle.
     - ✅ Integrated validation, documentation, and handoff. The [validation manifest](docs/development/history-observation/validation.md) records the Linux, macOS, and production Pi/Pico checks, resource measurements, and operator documentation review. The [Wsprry History consumer handoff](docs/development/history-observation/consumer-handoff.md) is ready. The [hosted run on `a7c6923c`](https://github.com/WsprryPi/WsprryPi/actions/runs/46206061231) passed all 29 jobs with the workflow's pinned Pico source, including the History observation socket and separate-UID check.
     - ✅ Slice 4. Deliver device-confirmed Pico completions and coverage gaps to the enrolled Pi over acknowledged UDP, with a 128-entry trial retry buffer during AP-only operation and replay on Station LAN rejoin. See the [implementation plan](docs/development/history-observation-pico-completion-plan.md) and [implementation prompt](docs/development/history-observation-pico-completion-implementation-prompt.md). The [three-frame bench run](docs/development/history-observation/validation.md#slice-4-first-physical-pass) verified Station delivery, AP-only replay, and restart persistence. The [ACK-triggered abrupt-reset test](docs/development/history-observation/validation.md#ack-triggered-abrupt-reset-on-the-external-boot-clone) passed on the boot clone. A [full-archive verification](docs/development/history-observation/validation.md#full-archive-ack-verification-on-wspr5) confirmed a first-attempt ACK with log export disabled. The [final software run](docs/development/history-observation/validation.md#slice-4-producer-closeout) verified overflow Gap replay through durable receipt and ACK, and both Pi/Pico management suites passed. [Extended bench tests](docs/development/history-observation/pico-udp/physical-qualification.md#follow-on-execution-and-pass-criteria) are deferred.
   - Wsprry History consumer. Follow the [implementation plan](https://github.com/WsprryPi/Wsprry-History/blob/main/docs/development/transmission-history-grafana-plan.md). Wsprry History is the sole initial consumer of the station observation interface. Additional consumers require separate scope and access authorization.
     - ▧ Slice A. Data foundation and access verification.
     - ▧ Slice B. Spot collector and reception dashboard.
     - ▧ Slice C. Pi/Pico transmission collection and timeline.
     - ▧ Slice D. Combined transmission/reception view.
     - ▧ Slice E. Advisory frequency-consensus calibration.

10. ✅ Verify and correct nominal drive-current mappings across WsprryPi and WsprryPico, including direct GPIO, Si5351, RP1, backend validation, and operator documentation. Both production carrier suites passed hardware-free validation. See [WsprryPi issue #478](https://github.com/WsprryPi/WsprryPi/issues/478) and the [implementation plan](docs/development/legacy-gpio-drive-label-implementation-plan.md).

11. ✅ Allow an admitted 22 m direct CLI Test Tone without a band-selector GPIO. The existing frequency and backend policies still apply. See [WsprryPi issue #482](https://github.com/WsprryPi/WsprryPi/issues/482) and the [Test Tone frequency and selector rules](docs/band-and-wspr-presets.md).
