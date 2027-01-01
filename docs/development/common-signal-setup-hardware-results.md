# Common Signal Setup hardware results

**Reduced Pico C qualification passed.** The retained evidence supports one conducted path, four modes, interrupted WSPR recovery, and durable Disable and Stop. The [full qualification matrix](common-signal-setup-hardware-qualification.md#7-closeout-and-verdict) has additional open cases. This record grants no authority to operate equipment.

## Configuration and limits

- The source baselines were WsprryPi devel a3c516d1 and WsprryPico devel b76cd070, both with local changes. The commits alone cannot reproduce the candidates. Earlier tests spanned several builds.
- The installed Pi core, web, and metapackage versions matched build `4.0.0~rc.3-1+trixie.local1798822478405138337`. SHA-256 of the local packages in that order was `a137d5cf1f824e749c9985c7ef701a5a356ab89c028ffe8bedb48323db27883d`, `11e5a2c642f8a9a4a8684f3e9596a2409533fa0e7d09c463cb15b92a8a30e210`, and `5bd128443e10a1bc5de22a832428942ac42b3e4a375b228109997c7bcb194a87`. Matching package versions is not a byte comparison of the live installation.
- Pico C was a Pico 2 W. Normal RF-capable build `drf4-bundle78` had UF2 SHA-256 `71c55bb611a8bc2db0374509aeaa0bcddabd97bd440c92ef256da3f63481403b`. The local bundle, archived bundle, and completed installer transaction agree.
- The test harness used USB management. This exercises Pico C independently of the Pi web management workflow. WsprryPi stayed disabled. The operator handled power and cables. The [RF procedure](common-signal-setup-pico-c-rf.md) describes the separate approvals and cutoff requirements.
- Si5351 CLK0 at 8 mA fed RSP1B through the operator-confirmed 60 dB path. No antenna, external filter, or DC block was in that path. CLK2 feedback was configured. IQ used a 14,097,100 Hz center, 12,000 complex samples/s, and signed big-endian 16-bit I and Q. The driver warned about a missing `sdrplay_gain` symbol. Startup reported fixed LNA state 6, IF attenuation 59, and IF AGC off.
- The observations establish waveform and relative frequency behavior. The WSPR decode frequency was about 13.7 Hz above nominal in this receiver chain. No independent absolute frequency, output power, attenuation, harmonic, or spur certification follows. Advertised WSPR power is message content.

## Installation and disabled testing

The installer transactions are listed in chronological order. Dates are UTC file modification dates, not precise programming times. All five transactions requested History protection.

| Date | Attempt | Outcome and disposition |
|---|---|---|
| 2026-12-30 | 1 | Failed at validated stage. Retained as preflight evidence, no successful install credited. |
| 2026-12-31 | 2 | Legacy transition failed at verification boot. Retain the original recovery-required record and its successor. |
| 2026-12-31 | 3 | Completed legacy-to-signal/1 transition after recovery work. No factory reset. |
| 2027-01-01 | 4 | Completed subsequent upgrade. No new legacy transition recorded. |
| 2027-01-01 | 5 | Completed final upgrade with the UF2 above. No new legacy transition recorded. |

The campaign included installer readback and password-redaction fixes, station application and stack recovery, CW Cancel and profile selection corrections, and network session and request handling fixes. The DRF4 failure required recovery of existing records. Later testing addressed CW preview, Solar restoration, and stale-write feedback. These are campaign observations. The snapshot does not contain a complete per-build chain for every repair, installer hold, or browser interaction.

The disabled campaign covered native Pico, Pi-managed network and USB, and native Pi profile switching, including distinct CW settings on Pi. The requested transition set on each surface is WSPR, QRSS, FSKCW, and DFCW each to the other three. Treat those earlier runs as session-reported coverage. Individual transition receipts, debounce timings, per-path stack margins, and full F3–F6 traces were not located in this snapshot. Do not infer 48 independently audited passes on the final pair. Software tests of the maximum hardware record plus all profiles are separate from the physical pin plan. The bench used the installed hardware and returned to its original settings.

## Conducted attempt ledger

All captures below are from 2027-01-01 UTC. The [capture index](common-signal-setup-captures.tsv) gives the first packet time, 20 ms frame count, byte size, and SHA-256 for each capture's `tone.iq`. First packet time includes the quiet baseline. See `frames.json` for packet times, peak, and RMS, and the accompanying status and receipt files for job timing. The operator authorized bounded tests and explicitly authorized retries after interruptions. Individual signed run cards were not recovered.

| Case | Capture ID | Observation and disposition |
|---|---|---|
| C1 | c1-01 | Review and intent only. No signal above the check threshold. No completed tone credited. |
| C1 | c1-02 | Early Stop. Device launch-to-end interval 0.156 s. Output inactive confirmed. Excluded from the five-second test. |
| C1 | c1-quiet | Quiet receiver check. No tone requested. |
| C1 | c1-fixed | Ten-second request at 14,097,100 Hz. Stop during output, 5.265 s launch-to-end. Terminal receipt confirms Si5351 register shutdown and no recovery required. |
| C2, C3 | wspr-live | One 110.60 s frame at the 18:26 slot. Offline wsprd decoded the expected type 1 message at 14.0971137 MHz. Disable allowed completion. |
| C2 | cw-live | QRSS complete. Run stopped at the next readiness assertion. Restoration comparison initially included changed job history. |
| C2 | cw-rest | FSKCW complete. Next readiness assertion failed. Settings restored. |
| C2 | cw-final | DFCW stopped after the first dot. The harness sampled an intentional gap following the USB acknowledgment. Excluded. |
| C2 | cw-retry-iq | DFCW completed after checking IQ against the first-dot interval. Restored. |
| C2, C6 | cw-qualified-iq | All three CW jobs completed in one capture. Readiness observed holdover twice before FSKCW and once before DFCW. No start until synchronized. |
| C2, C6 | cw-deferred-iq | All three CW jobs completed with restoration deferred. Both transitions passed on their first check. Settings restored. |
| D2 | power-d2-iq | 13.68 s interrupted. Linux serial permissions were not ready. Readback showed retained permission. Manual Stop before the recovery slot. Incomplete. |
| D2 | power-d2b-iq | 7.60 s interrupted. Reconnection succeeded. A comparison expected disabled selection during retained enable. Harness stopped the test and settings were restored. Incomplete. |
| D2 | power-d2c-iq | Interrupted frame and one automatic recovery frame. Disable persisted and settings restored. Pass. |
| D3 Disable | power-d3-iq | First cold restart. Disabled and silent through 19:18:01. Original settings restored. Pass. |
| D3 Stop | power-d3-iq | Second cold restart in the same capture. Disabled and silent through 19:20:01. Original settings restored. Pass. |

### Waveform checks

The WSPR dial was 14,095,600 Hz. Four requested tones span 14,097,097.802734375 to 14,097,102.197265625 Hz in 1.46484375 Hz steps. The single type 1 message encoded the first four characters of the saved six-character locator. No paired-frame claim is made.

The final deferred run sent the same five-character identifier once per mode. Each analysis file contains 12 keyed elements and 11 intervening intervals. The check used 10 ms RMS bins for duration and windowed spectra inside the elements. CW timing and level checks alone do not establish calibrated carrier accuracy.

| Mode | Requested frequencies in Hz | Measured duration | Result |
|---|---|---|---|
| QRSS | 14,097,001 | 49.01 s | Expected marks and silent gaps |
| FSKCW | 14,097,015 mark and 14,097,011 space | 49.01 s | 3.999 Hz mean separation |
| DFCW | 14,097,021 dot and 14,097,027 dash | 31.01 s | 6.002 Hz mean separation and silent gaps |

### Timing and recovery

USB acknowledgment time made the original 400 ms comparison unreliable. The revised check brackets the status request. The later recorded holdover was real. GPS sample ages reached 4.45 and 4.51 seconds, beyond the three-second synchronized limit. Flash writes interrupt PPS pairing. Host replay reproduced GPS holdover and fallback to an older NTP sample. The stored readings do not independently identify every source transition. Deferred restoration removed the intervening profile saves. Sample ages at the next two checks were 2.53 and 2.54 seconds. No claim of uninterrupted GPS lock is made.

D2 used temporary 120-second recurrence with an expiry before a third start. The completed run confirmed a new boot. IQ showed 11.88 seconds from the 19:10:01 slot and 110.60 seconds from 19:12:01, with no replay between them. The first slot watermark survived reboot. Permission was true at boot with output off, and no manual enable occurred. Disable during the recovery frame was read back as durable before expiry. The next slot was silent, with expiry also in effect. D3 independently tested persisted disable before expiry.

D3 used future 600-second schedules with separate phases and expiry 116 seconds after each test slot. Each action followed confirmed enable while idle. Both restarts produced distinct boot identities. The watermark remained at 19:12:01. Across 13,928 intervals the maximum RMS was 27.73 counts against a median of 24.17. None exceeded twice baseline. These tests cover cold restart after durable acknowledgment. They do not measure a cut during an uncommitted write.

## Handback and remaining work

Pico C ended disabled, idle, and on the dummy load with CLK0 register-disabled. Configuration, profiles, selection, drafts, Solar, and Si5351 settings matched the baseline. Job history changed as expected. WsprryPi remained disabled. The operator reconnected the 20 m antenna to the RSP1B. Only ka9q-one and ka9q-resample20 were started. Raw and corrected 20 m plus 30 m and 40 m passed fresh-stream checks twice. Decoder and bridge sockets showed zero drops, OHFD accounting was live, and the existing duo and decoder PIDs were unchanged. This handback was observed at restoration, not by manipulating services during documentation.

No additional RF is required for the agreed reduced scope. Before claiming the full matrix, obtain missing per-surface and final-build evidence or repeat only the unsubstantiated cases under fresh authority. The remaining physical cases are listed in the matrix. Separately deferred work includes CLK2 coupling and the GPS/PPS/CLK2 calibration proposal in the [RF procedure](common-signal-setup-pico-c-rf.md#pending-clk2-calibration-proposal), Pico footer tag plus commit, and removal of the browser API version display. No firmware, UI, handbook, or screenshot change is part of this record.

## Private evidence

The restricted station snapshot contains 271 checksummed files, including IQ, harness sources, receipts, the final Pico bundle, and installer metadata. It excludes full recovery backups and Pi packages. Preserve the original recovery records separately. The station snapshot is on the acquisition host. A separate workstation copy contains the three Pi packages and two manifests.

| Evidence | SHA-256 |
|---|---|
| Station `SHA256SUMS` | `6fd364b85444c1e091df4f287cf6bd937b3343ffd95e031cbf5308b69f7d3191` |
| Original private capture index | `a9e745ae29e173e415d9950c014a2ec3643d28b6408e2dc3d61a3a8410e58324` |
| Public capture index | `e2aa357d7d2eb679d018ecf88c0286f219b304ca3a70f539373f94b969001ee2` |
| Workstation `verified.sha256` | `b99294ec632b34224d46a66ddf1372f59da96bac5ef1373849354b4abd815bb5` |

Match public capture IDs to private IQ files by SHA-256. The public index omits the private quiet-run suffix and labels the first column as an ID. Verify the station snapshot with `sha256sum -c INDEX.sha256 && sha256sum --quiet -c SHA256SUMS` and the workstation copy with `shasum -a 256 -c verified.sha256` in their respective directories. Integrity checks cannot establish completeness, signed provenance, or use of one build throughout.
