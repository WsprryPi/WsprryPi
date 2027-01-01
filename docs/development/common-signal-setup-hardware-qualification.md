# Common Signal Setup hardware qualification

**Procedure and results.** The [2027-01-01 hardware results](common-signal-setup-hardware-results.md) and [closeout matrix](#7-closeout-and-verdict) record the completed reduced scope. This procedure authorizes no further activity. The full procedure describes a bounded, conducted qualification of one identified Pico C running normal RF-capable firmware, its native interface, and WsprryPi managing that same device over network and USB. WsprryPi local configuration is a separate control. Pi-local RF requires its own identified transmitter, path, and authorization. A pass on one transmitter never qualifies the other.

Use the candidate WsprryPico engineering guides for the USB installer, Pico RF qualification, Si5351, and clock discipline. The [conducted RF procedure](common-signal-setup-pico-c-rf.md) supplements gates C and D. Record private identifiers and recovery locations in the restricted run record only.

## 1. Freeze the candidate and scope offline

| Item | Recorded baseline | Required before use |
|---|---|---|
| WsprryPi | devel a3c516d129f38a7ada1cc113a69ebe516581b281 plus local changes | Match the tested source, controller binary, UI asset manifest, installer, and configuration schema. Record OS, package, dependency, and build identities. |
| WsprryPico | devel b76cd0705c4b2d78c6001bf715733c52d894bd4c plus local changes | Record SDK, compiler, board target, normal build configuration, ELF, map, UF2, exact installer bundle, and SHA-256 of each. |
| Pico C | Pico 2 W / RP2350 test unit | Match the physical label, serial, authenticated identity, USB parent, and current boot independently against the private inventory. |
| WsprryPi | Host and local RF chain unconfirmed | Record host identity, role, current application and UI, enabled state, local backend, attached equipment, exclusive bench window, and restoration owner. Do not repurpose an active station. |

Record hashes of both working trees, including untracked build inputs. Commit IDs alone cannot identify these candidates. The historical Pi and Pico source manifest digests were a689b679560b54b6d4fac6744de07301e0cfa15c9f9fefe975545f51ea85029f and 74a7c4fa617a87d5db719085743a40e197a0d8055da099488894806e48e4649f, respectively. Revalidate changed executable inputs and both paired suites for each candidate pair.

**Accept only the normal RF-capable release path.** Inspect build flags, engine selection, linked implementation, bundle manifest, and postboot capability. Reject inhibited, diagnostic, simulated, or unidentified Pico images. Never substitute an image to get through a gate. A disabled schedule and an installer verification hold are runtime safeguards. Prove real RF capability later with a measured, authorized output. Confirm application end at or below 0x103DA000, compute sector-aligned headroom from the actual image, verify the 64 KiB region [0x3DA000, 0x3EA000) and all higher reservations, and retain map, stack budget, and validator reports.

### Software and release evidence

Record the exact source pair, local changes, pinned dependencies, commands, results, and unavailable fixtures. These checks remain separate from physical qualification. Repeat affected checks after changes.

- Run the applicable Pi semantics profile, component tests, Pico host tests, firmware builds, and browser suites. Verify reproducible assets and measure flash, RAM, stack, and maximum document sizes. Check RF worker guards, GPS/PPS, NTP-only calibration retention, Si5351 cold start, and reference counters.
- Run both complete [paired workflow jobs](../../.github/workflows/debian-non-hardware.yml) with the candidate sources. Include network runtime, HTTPS management, and Control/1 interop, plus the real Pico USB driver, Pi USB client, contract tests, and both USB pair suites. Exercise fragmentation, lost acknowledgments, duplicates, reordered requests, and stale device, boot, profile, and revision bindings. Reject unsupported versions, malformed fields, and inconsistent limits before mutation.
- Use synthetic flash fixtures for fresh, legacy, interrupted, converted, and damaged layouts. The first verified legacy Signal transition clears Signal authority, including legacy Solar schedules. Check unrelated protected state and reject stale caches, backups, and incompatible downgrades. A missing marker alone cannot establish first use. Verify that subsequent upgrades preserve profiles and that authorized factory reset covers the new region.
- Inject faults at each erase, program, and commit boundary in fixtures. Check stale generations, pointer validity, metadata wear, insufficient workspace, and retained watermarks. Repeated saves to one profile must leave unrelated profile banks byte-identical. Require disabled recovery on ambiguous authority and check logs for exposed credentials.
- Check Pi configuration round trips, scheduling, and recovery clients. Exercise native Pi, native Pico, and both managed paths on desktop and mobile in light and dark themes. Verify keyboard access, announcements, local feedback, and draft retention. Check that eligible edits stage once after 800 ms of inactivity, incomplete edits cannot activate, and Stop takes priority. Test concurrent saves, maintenance holds, preparation, armed jobs, faults, and uncertain Stop without simultaneous eligibility.
- Before release, verify companion availability on the intended refs, rollback instructions, and recorded field limits. Review both handbooks and screenshots for first setup, independent profiles, scheduling, activation, switching, migration, and recovery. Include managed Pico operation and the Pico configuration guide.

### Solar scheduling regression cases

Run the following acceptance cases with synthetic time and location on a hardware-free backend. Use a single-frame identity, one unambiguous recurrence, no competing message, authorized simulated output, and valid station identity unless the case changes them. Begin each independent case with known cursors and watermarks. Specify UTC starts, expected selected periods, resolved dial in Hz, cursor changes, hold or skip reasons, and exact simulated job counts before running. Sample every period with due occurrences, including full-plan starts inside each enabled window. Require a positive transmitting control on the same fixture so a disconnected or inhibited setup cannot pass silence checks. Verify applied readback and the actual simulated job trace.

| Solar | Basic | Period setup | Expected WSPR result |
|---|---|---|---|
| Off | blank saved as `0` | Any stored periods | Every due occurrence skips |
| Off | `20m 0 40m` | Stored periods all off | 20m, skip, 40m, repeat |
| On | `20m` | All four off | No jobs at any time |
| On | `20m` | Evening only, blank | Evening only on 20m |
| On | `0` | Night blank, Evening `20m`, others off | Night skips, only Evening transmits |
| On | blank saved as `0` | Day explicit `40m`, others off | Day only on 40m |
| On | `20m` | Day and Night allowed, Evening enabled with `0` | Evening skips, ordinary periods use 20m |
| On | `20m` | Day and Night allowed, both gray windows disabled | Ordinary eligibility continues through twilight |
| On | `20m 40m` | Day and Night inherit, Morning has its own mixed list | Ordinary cursor shared, Morning independent |
| On | Valid | Required time or position unavailable | Hold affected occurrences without fallback or replay |
| Either | Valid | Recurrence disabled, expired, or explicitly stopped | No jobs, including after save, reconnect, or reboot |

Check keyed messages separately under the same period rules. A blank message override inherits its normal frequency. A WSPR skip does not suppress an eligible keyed message. With Solar off, ordinary recurrence applies. An enabled qualifying gray window takes precedence over Day or Night. Check overlap, missing location, time loss, restored clocks, expiry, and exact window boundaries without catch-up bursts.

Exercise mixed input such as `14095600, 14.0956MHz, 20m`, preserving order, duplicates, and original text. Reject Pi GPIO syntax on Pico. Test all five lists at 512 characters and reject 513. Revisit nonzero cursors across periods. During operation, reset only a changed, applied list. On Pico reboot, restart all RAM indices at entry one and preserve consumed-slot watermarks. Equivalent edits, retries, and unapplied drafts must preserve progress. A disabled period consumes nothing. A skip advances once without reserving a second slot. A paired WSPR transmission advances once for both frames. Check single and paired identities, competing demands, frequency shifts, filters, calibration, and hardware limits.

## 2. Authorization and containment

Each gate requires separate authorization and evidence from the preceding applicable gates. A blank run card field blocks the operation. Exclude unattended tests, over-the-air operation, and other transmitters.

| Gate | Exact authority required | Exit evidence |
|---|---|---|
| A | Read-only inspection of the named host, Pico C and receiver, including physical USB if needed | Matched identities, confirmed RF isolation, baseline and recovery inventory |
| B | Specific Pi deployment and service interruption if needed, Pico upgrade, verification, restart, and disabled configuration work | Verified candidate pair, preserved unrelated state, disabled and idle outputs |
| C | Named finite conducted acquisitions on Pico C only | Signed run cards, bounded captures, post-run disable and no residual output |
| D | Individually identified disconnects, resets, supply interruptions, and same-version reflash | Known safe recovery, no replay, retained profiles, explicit handback |
| E | Optional separate Pi-local conducted qualification | Independent run cards, Pico C disabled and isolated, separate Pi evidence |

Before even read-only access, have the bench owner verify the physical routing and availability of an independent cutoff. Keep transmitter antennas disconnected. Terminate each possible output appropriately, including unused combiner inputs. Verify correct output matching, filter path, amplifier state, rated load, isolation, DC protection, attenuation, receiver limits, and receiver continuity. Record the worst-case source level including gain, minimum path loss, uncertainty and margin against both overload and damage limits. Use measured or documented bounds. WSPR advertised dBm and drive current are not measured output power. If unknown, stop. Never assume a receiver input is a load or that disconnecting USB removes power. Identify separate Si5351, amplifier, auxiliary and backfeed paths. Verify the cutoff removes excitation from all relevant sources while leaving the load attached.

**Abort immediately** on wrong identity, uncommanded RF, unexpected frequency, excess level, simultaneous outputs, loss of observation or control, unsafe temperatures, stuck carrier, guard trip, reboot loop, journal fault, or uncertain permission. Request Stop on the correct target if safe. Use the independent cutoff immediately for unexpected or continuing output, without waiting for an acknowledgement. Keep isolation in place, preserve evidence, reconcile on fresh readback under controlled power, and require a reviewed recovery before continuing. No repeated blind commands.

### Concurrent OHFD operation

Require uninterrupted OHFD reception and reporting throughout any shared-host or shared-receiver qualification. Verify the recorded topology under separate access authorization before relying on it. The RSPduo serves 40 and 30 m and the independently clocked RSP1B serves 20 m through a dedicated resampler. Leave production antenna routing, reference, gain, AGC, tuning, correction, services, multicast containment, decoders, and reporting unchanged. Defer the run if isolation, headroom, or continuity cannot be demonstrated.

1. Record a timed baseline, monitor continuously during setup, acquisition, and teardown, and repeat the baseline afterward. Capture service PIDs, guard state, channel frequencies, RTP sequence gaps and socket drops for each production SSRC, raw and corrected 20 m continuity, queue depth, heartbeats, overload and gain changes, decoder health, and OHFD and PSKReporter delivery where traffic exists. Record missed observation intervals. Silence alone cannot establish continuity.
2. Use a separate receiver if needed. Sharing radiod requires the test frequency to fit the existing passband without changing the front end. The narrow 14.085 MHz OHFD audio channel cannot capture 20 m WSPR. For an approved in-band acquisition, use a separate supervised, time-limited IQ channel with a unique SSRC and multicast group on loopback, TTL zero, and no advertisement or reporting. Use the station channel supervisor and guard, never a standalone channel request. Calibrate IQ independently and avoid applying the 20 m correction twice.
3. Keep Pico C terminated in the rated dummy load. Require separate approval and verified attenuation, reverse isolation from the antenna, and overload margin for any conducted sample. Prevent test spots and interference with existing observations. Abort on degradation, missing monitoring, unexpected reporting, or guard failure. Cut test excitation, remove only test resources, verify the original streams and reporting, and retain failed intervals in the run record. Never restart or retune production to accommodate a test.

### Run card for every acquisition

- [ ] Case ID, operator, observer, UTC window, authorization, station and target IDs, boot ID, firmware and controller hashes, transport, and independent observer.
- [ ] Exact mode and payload, permitted callsign and locator, advertised power, engine, connector, drive, correction, clock, reference, complete absolute RF frequencies including offsets and shifts, filters, amplifier, measured path budget, receiver serial and calibration.
- [ ] Exact duration, start and expiry, copies, repeat interval, maximum launches and cumulative RF seconds, pre-trigger and post-trigger capture, next possible start, manual Stop deadline, independent cutoff deadline, and person controlling cutoff.
- [ ] Freeze numerical timing, frequency, noise, output, Stop latency and measurement uncertainty limits from the applicable engine qualification record before enabling. Record detector bandwidth, threshold and time resolution. Missing limits give an unqualified result. Do not invent thresholds from observed captures.
- [ ] Confirm every other transmitter disabled, inactive and unowned. Confirm current target and revision immediately before the action. Start independent recording first. Disable future starts as soon as the planned sample allows. A recurring schedule is never a one-shot timer.
- [ ] Record requested, accepted, first and last observed RF, acknowledged, durably disabled, and verified silent times on a common timebase. Preserve raw IQ or detector trace, UTC uncertainty, device logs, status, configuration revisions, journal health, and next-slot observation. Count every failed acquisition and retry separately.

## 3. Baseline, installation, and migration

1. **A1 — Identify and preserve.** With gate A granted, match physical and authenticated identities across both carriers. Inventory all power and control connections. Read Pi-local and Pico-native state, pending operations, output ownership, permission, schedules, current RF engine, pin assignment and polarity, calibration, GPS/PPS, NTP, Si5351, filters, amplifier, credentials and pairing continuity, logging, provisioning, History, and installer recovery records. Redact secrets. Preserve access-controlled backups and exact installed bundles separately from the report. Verify recoverability before writes. If enabled, active, uncertain, or mismatched, stop for a separately authorized safe transition.
2. **B1 — Establish disabled baseline.** Verify persisted disable, idle, no armed or pending output, and measured silence on each target. Preserve compatible Pi settings and service state. If a Pi update is required, use the approved station procedure only within its service window. Verify the served UI and running binary together. Avoid an automatic launch on restart.
3. **B2 — Decide whether migration is observable.** Determine the actual installed layout. If already converted, qualify preservation and mark first transition unobserved. Never downgrade, fabricate legacy state, or reset Pico C to create coverage. For legacy state, obtain explicit acceptance of one-time Signal loss. Confirm the supported installer transition, exact old bundle, same-board reference, ownership of newly reserved space, protected History and recovery transaction. Refuse unknown bytes or active authority. Do not use raw programming.
4. **B3 — Upgrade under observation.** Follow the shared installer preflight, backup, write, readback, FLASH_UPDATE verification, acknowledged release and ordinary boot sequence. Monitor output throughout. Capture hold and transaction state. During a naturally occurring hold, verify an already-open editor cannot publish a benign pending edit. Do not race a real power command, interrupt flash, or force an installer failure. If the hold cannot be observed, retain software coverage and mark the physical case unobserved.
5. **B4 — Verify before entry.** Compare protected bytes where invariant and compare allowed changing records semantically, including boot generation. Verify network and USB authentication, pairings, peripheral settings, History, unrelated logs, and hardware initialization. On a genuine transition require Signal setup required, empty old Signal authority, no inherited drafts, disabled permission and silence after reboot. Reconnect a stale editor and verify it cannot restore legacy state. On an already converted device require complete profile retention. Verify Pi-compatible settings independently.

## 4. Disabled functional matrix

Use distinct valid, short, operator-approved fixtures for WSPR, QRSS, FSKCW, and DFCW. Save a canonical field-by-field expected record for each, including original frequency text. Record selected mode, last CW, draft, applied revision, permission, runtime and receiver state separately. Run the following through Pico native, Pi-managed network, and Pi-managed USB. Use the other carrier for independent readback, serialized where ownership requires it. Confirm the actual carrier with transport evidence and disallow fallback. Repeat applicable cases on Pi local with Pico C idle. Do not impose Pico limits on Pi.

| ID | Procedure | Pass criteria |
|---|---|---|
| F1 | Enter identity first. Type several edits less than 800 ms apart, pause past debounce, reload, explicitly apply, and reconnect. Compare the saved draft and active configuration before and after each step. | Pico coalesces the draft after the quiet interval. No autosave, Apply, reload or reconnect enables transmission. Pi local retains its own persistence semantics. |
| F2 | For each starting mode choose each of the other three in turn. Return to the start between trials. Test inactive edits, partial saves, cancel, reload, and WSPR to CW after each CW choice. | Record all 12 directed transitions per surface. Exactly one mode selected, last CW restored, all four records intact, inactive edits do not select, and no launch. |
| F3 | Combine the maximum valid hardware record with all four maximum profiles and five distinct 32-entry WSPR lists. Use the tested legal fixture and mixed text, reject entry 33, then reboot and compare. | No truncation, normalization, profile bleed, unexpected writes, or loss of unrelated settings. Never apply a maximum pin plan incompatible with the actual board. Keep that combination software-only if incompatible and report the physical limit exercised. Restore the bounded RF fixture before gate C. |
| F4 | Compare planner and preview at minute and second 0 and 59, reject 60, test 7-minute and over-hour recurrence, midnight, UTC/local basis and too-long messages. | For start 00:05 within each hour and repeat 7 minutes, 10:59:59 yields 11:03:05, recalculation there yields 11:07:05. Exact 10:00:05 yields 10:07:05. Preserve independent CW settings. Use fixtures for unavailable dates and DST. Never move a live station clock. |
| F5 | Test Solar off, explicit versus inherited Basic, zero and empty cases, gray-line overlap and disabled-window fallback. Compare predictions to recorded UTC, location and window. | CW remains exclusive with Solar on or off. Predictions agree across clients. Predictions alone do not prove rotation or actual transmission. |
| F6 | Open a stale edit, change another profile through the other client, and retry the stale save. Change selected target in the UI without sending a command to another device. | Revision conflict leaves the newer record unchanged. No stale enable, target leakage, automatic retries of uncertain mutations, or abandoned authority. |

## 5. Conducted execution

Begin with one approved output path, drive, supported frequency point and clock configuration. Scope results to that combination. Keep the Pi-local transmitter disabled throughout Pico testing. A second engine, drive, band or correction policy needs its own card. Never transmit the maximum-capacity fixture.

| ID | Bounded observation | Required result |
|---|---|---|
| C1 | Record disabled noise floor, then one separately authorized finite Test Tone using Review, Start, identified Status, and exact-job Stop. | Correct absolute carrier, level and endpoint. Verify silence and no ownership after Stop. Do not use a tone as a substitute for a decoded frame. |
| C2 | Acquire three independent complete jobs per mode at the selected point and drive. Assign one each to native, managed network and managed USB. Minimum 12 complete jobs. Record additional trials separately. | WSPR produces the exact expected external wsprd decode and passes the independent carrier check. QRSS, FSKCW and DFCW meet the maintained mode criteria for every mark, gap, shift, copy, and duration. Copies within a job count once. Interrupted jobs never count. |
| C3 | On each Pico control path, disable during an active WSPR frame and separately Stop during an active frame. Repeat the contrast during keyed CW. Include paired WSPR and copy-gap boundaries with explicit budgets. | Disable permits current transmission to finish and prevents subsequent starts. Respect the validated paired-plan boundary. Stop immediately requests cancellation, terminates output within the predeclared bound and disables future starts. Measure RF fall independently. Require durable readback and observe the next eligible opportunity without RF. |
| C4 | Exercise enabled-idle and active mode changes. Cancel first, then confirm in a separate trial. Observe preparation, armed state and next eligible slot. | Cancel preserves the original selection and intent. Confirmation blocks new launches, stops safely, verifies idle and unowned, then commits only the new selection disabled. No interleaving, unexpected later copy, replay or stale enable. |
| C5 | Use short, bounded lists with distinct safe frequencies. Observe Basic A/B, an inherited window sharing that cursor, and two explicit lists revisited independently. Observe an actual gray-line and disabled-window fallback if available. | Compare each emitted frequency and authoritative event to the precomputed sequence. A reboot restarts RAM rotation at entry one without replaying a consumed slot. Mark any window without a physical observation pending. |
| C6 | Observe the installed clock and RF chain during profile writes, idle, transmit, and recovery. Capture PPS, UTC age, correction source, reference counter gaps, flash service times, stack margins, and diagnostic cadence where exposed. | Existing timing and stack limits hold, no lost service or unexpected reset. Check RAM-only GPS correction and NTP-only persistence in applicable configurations. For an installed Si5351 include a separately authorized shared-power cold start. Mark unavailable telemetry unmeasured. Never substitute diagnostic firmware. |

For a full C3 comparison the minimum is 12 additional trials before paired, gap, or retry cases. Calculate total planned airtime from the individual cards and agree a hard session cap before enabling. Split long Solar observations into staffed sessions. A limited session may earn a partial result only.

## 6. Controlled interruption and recovery

Gate D requires a separate permit for each physical interruption, verified isolation and an observer who can independently remove all RF power. USB disconnect is a power cut on a bus-powered board. Do not treat it as a transport-only test. Do not interrupt installation, force flash corruption, defeat a guard, or remove the load. Retain software-only evidence for unsafe fault cases.

| ID | Action | Required outcome |
|---|---|---|
| D1 | Disconnect a managed client after an authorized save or Stop has been submitted, without disturbing power. Reconnect against the exact target, boot and operation receipt. | Treat missing acknowledgement as unknown. Independently contain RF, verify saved and live state, resolve the original operation before any retry. No duplicated action or automatic enable. |
| D2 | Interrupt Pico C supply during an ordinary WSPR frame with verified enabled intent and no pending disable. Budget the interrupted frame and exactly one later eligible frame. Keep isolation and recording through restart. | No replay or completion of the interrupted slot. Once time, boot and safety checks permit, the next valid opportunity runs from retained intent without operator recovery or re-enabling. Disable during that observed frame, verify durable disable and subsequent silence. Failure to resume solely because power failed is a defect. |
| D3 | Following confirmed durable Disable and separately confirmed Stop, cold restart and observe through the next eligible slot. | Both remain disabled and silent. A loss before durable disable may restore the last committed permission. That accepted window must be indicated as pending and never reported as confirmed. Use software fault injection for precise precommit timing. |
| D4 | Restart after profile entry and, if separately approved, reinstall the identical normal bundle through a supported preservation path. | Profiles, last CW, Solar, identity, protection records, and hardware settings survive. No repeated fresh start or legacy fallback. Distinguish a no-op installer from an actual rewrite. |

For a failed install retain the transaction, backups, original bundle and exact host/port association. Follow the installer's supported recovery for the recorded phase. Before commit never assume old scheduling is safe. After commit prohibit downgrade and legacy restore. If authority is uncertain, leave safely isolated and escalate. Never factory reset, erase recovery evidence, or restore enabled intent as cleanup.

## 7. Closeout and verdict

For optional gate E, repeat applicable F and C cases with a separate Pi-local run card and the verified physical Pi backend. Keep Pico C disabled and isolated. Do not power-cycle the Pi host or exercise machine reboot or shutdown as a proxy for Pico recovery.

End every session with verified disabled permission on both targets, idle and unowned hardware, independent silence through the next relevant slot, and no pending mutations. Restore authorized unrelated settings and receiver routing against the baseline. Preserve the new layout and agreed disabled profiles. Never reconnect an antenna or restore automatic operation without explicit approval. Record any divergence, outstanding recovery, and the exact state handed back.

Use one row per attempt, including failures. Store evidence privately outside both repositories. Hash raw files and redact copies used for reporting.

### Qualification matrix at handback

**Reduced scope passed. Full coverage remains open.** See the [attempt ledger](common-signal-setup-hardware-results.md#conducted-attempt-ledger) for individual failures, retests, and final state. [Capture checksums](common-signal-setup-captures.tsv) identify the private IQ files. The procedures above remain the full acceptance criteria.

“Pass” is limited to the stated observation. “Reported” identifies prior session results without a complete independent record in the snapshot. “Partial” means some required observations remain open. “Not run” identifies work outside the reduced campaign. No software-only result substitutes for hardware evidence.

| Case | Status | Evidence and remaining coverage |
|---|---|---|
| A1 | Partial | Host, Pico C USB identity, device, boot chain, and conducted path identified. Complete signed baseline inventory across carriers unavailable. |
| B1 | Partial | Persisted disable and runtime idle observed. Independent Pi transmitter RF silence was not instrumented. |
| B2 | Pass | Legacy transition identified and completed through recovery. Subsequent upgrades recorded no repeat conversion. |
| B3 | Partial | Failed verification and successor retained. Installer completion verified. No complete trace of a live editor across the hold. |
| B4 | Partial | Preservation and disabled handback reported. Full protected-record and authentication comparisons before first entry are not reproduced in the snapshot. |
| F1 | Reported | Native station Apply retested after stack repair. Missing timed debounce and draft evidence by surface. |
| F2 | Reported | Native Pico, managed network, managed USB, and native Pi transition exercises, including distinct Pi CW profiles. Retain or reconstruct the per-direction record from original logs before full sign-off. |
| F3 | Partial | Pico capacity and reboot campaign included DRF4 recovery. The simultaneous maximum hardware fixture belongs to software coverage. Exact physical boundary results by carrier remain unverified here. |
| F4 | Reported | CW preview and timing retested. Missing full edge, recurrence, and time-basis ledger by surface. |
| F5 | Reported | Solar restoration retested. No inference of transmitted list rotation from previews. |
| F6 | Reported | Stale-write conflict behavior retested. Missing per-carrier stale-target and negative-write receipts. |
| C1 | Pass for Stop | Corrected identified tone stopped with inactive readback and observed silence. Absolute calibrated output level remains unmeasured. |
| C2 | Pass for reduced scope | USB harness WSPR decode and all three CW waveforms. Repeats on one path do not establish the full 12-job native and managed carrier matrix. |
| C3 | Partial | Active WSPR and CW Disable, tone Stop, and aborted DFCW captured. Matched active Stop trials across carriers, paired WSPR, and copy gaps remain open. |
| C4 | Not run | Enabled and active mode change cancellation and confirmation under RF. |
| C5 | Not run | Conducted Basic, inherited and independent explicit rotation, gray-line, and fallback observations. |
| C6 | Partial | Clock and holdover, sampled recovery, and cold starts observed. Full per-job stack, counter, PPS, and flash timing evidence remains open. |
| D1 | Not run | No controlled transport-only loss with a bound save or Stop receipt. Earlier disconnects do not substitute. |
| D2 | Pass | Third capture demonstrated retained permission, no replay, automatic next frame, and durable Disable. Two incomplete attempts retained. |
| D3 | Pass | Separate Disable and Stop cold restarts after durable idle acknowledgment. Each was silent through its next slot. |
| D4 | Partial | Settings survived cold starts. Full protection-record comparison and optional identical-bundle rewrite were not demonstrated. |
| E | Not run | Pi-local RF excluded. Pi-local configuration tests do not qualify its RF backend. |
| Handback | Pass | Both transmitters disabled. Original settings restored. CLK0 terminated. All three OHFD streams healthy after 20 m restoration. |

For future trials retain one row per attempt with target, boot, carrier, UTC, authorization, expected and observed behavior, evidence hashes, anomaly disposition, and final state. Any new physical trial requires separate authority.
