# WSPR Transmitter

Canonical requests can bind one execution to `slot.start_time` and supply an optional application-neutral final-launch guard to `configureExecution()`. Bound WSPR slots use the existing scheduler and are never moved to another window after delay. Bound message requests wait for that same start. A late or refused launch cleans up and reports cancellation; a cleanup failure reports failure. Ordinary unbound scheduling and empty guards preserve existing behavior. Queued callbacks retain the handler that owned the event when it was queued; replacing the handler cannot retarget an earlier completion. The component does not interpret solar policy, storage records, or ownership. Run `make scheduled-launch-test BACKENDS=simulated SUDO=` in `src` for the standalone binding/guard contract; parent simulated execution tests cover the actual worker integration.

An explicitly selected simulator may supply a typed launch clock for the worker's final scheduled wait and admission samples. The ordinary binding, authority guard, and 50 ms cutoff still determine whether execution can begin. See the [simulated backend guide](../../docs/simulated-backend.md#virtual-and-real-time-execution).

`WSPR-Transmitter` is a C++20 component for generating WSPR (Weak Signal Propagation Reporter) RF transmissions with precise symbol timing.

### Legacy GPIO test-tone frequency

Legacy GPIO TONE targets the committed RF carrier during setup, start, and watchdog recovery. The [divider planner](src/gpio_frequency_plan.cpp) builds a zero-spacing table, so the continuous symbol-zero emitter targets that carrier. Both dither words must have the same integer divider. A pair that crosses the integer boundary fails configuration before GPIO routing in table setup. Hardware resources may already have been allocated during preparation.

When interpreting historical measurements, identify the build. At `654d51ab253fb5aaa26cf0ef3e8208cd2ffcfd6f`, a 14,097,100 Hz request targeted 14,097,097.802734375 Hz because the legacy TONE path used WSPR symbol zero. That 2.197265625 Hz displacement was independent of dial/audio offset and clock PPM. Corrected builds target 14,097,100 Hz for that request. WSPR uses its four centered tones, and QRSS, FSKCW, and DFCW retain their reference compensation. Si5351, RP1, and simulated TONE plans receive no extra correction.

Run `make legacy-tone-frequency-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=` from the component’s `src` directory for hardware-free coverage of the production plan adapter, table construction, divider limits, and symbol-frequency mapping. The reported carrier is a synthesis target. RF accuracy, including clock error and quantization, requires physical measurement.

### Raspberry Pi 5 output

On Raspberry Pi 5, RP1 output exclusively uses the externally provisioned endpoint `/dev/rp1-gpclk`; it never falls back to the legacy DMA backend. This component does not install or attest the provider. Runtime protocol and capability checks, operation-scoped ownership, bounded one-second DMA chunks, operational readiness, and cleanup remain required. WsprryPi translates every supported product mode into the provider's generic finite-event UAPI; product mode and operator authorization remain application policy and are not sent to the kernel. GPIO4 and GPIO20 are independent routes. The root-owned, mode-0600 endpoint is the production authority. The consumer requires WsprryPi/RP1-GPCLK-DKMS product major version 2 or later with a matching route identity for GPIO4 or GPIO20. That compatibility gate does not grant output authorization, publication status, or qualification.

### Shared chipset clock offsets

The reusable `../Chipset-Offsets` component owns the single intrinsic offset selector: BCM2835 (Pi1) -2.5 ppm, BCM2836/BCM2837 and BCM2711 0 ppm, and RP1 -46.245 ppm. Both physical GPIO backends and the GPIO clock-model API consume it; no offset table is owned by `WSPR-Transmitter`. The live DMA backend distinguishes BCM2835 from the 500 MHz chipsets and applies the Pi1 baseline to RF divider planning. Its separate PWM/DMA timing correction is unchanged.

All RP1 WSPR, finite/continuous TONE, QRSS, FSKCW, and DFCW divider plans use the shared intrinsic baseline **-46.245 ppm**, on both GPIO4 and GPIO20. It is added once to the caller's selected correction before computing divider words:

`corrected_parent_hz = 200000000 * (1 + (caller_ppm - 46.245) / 1000000)`

Positive PPM means the source runs fast. The physical parent remains nominally 200 MHz; this software correction does not retune the parent or alter the DKMS set/restore lifecycle. The manual/Chrony selection policy and persisted values are unchanged; their selected value is now an additional correction to the RP1 baseline. Backend requests carry only that additional correction; the physical backend adds the intrinsic value once. Intrinsic compensation and the composed RF total remain internal, not operator settings or displayed values. Operator candidate and committed status report only the additional correction (`correction_ppm`; the existing `effective_gpio_ppm` field likewise excludes intrinsic compensation), with estimate/residual provenance. Refreshing a candidate does not change a committed request. Each correction input retains its independent +/-200 ppm bound; their sum may exceed that bound. A previous manual value representing the entire RP1 source error must have the new intrinsic value subtracted to avoid counting it twice (for example, a previous total of -46.245 becomes manual 0). The same accounting applies to Pi1's -2.5 ppm baseline: a manually entered total correction of -2.5 becomes an additional correction of 0. No persisted value is rewritten automatically.

The standalone numerical planner accepts explicit alternate-parent models; those models do not establish support in the physical adapter. Production event compilation always uses the nominal 200 MHz parent. The separate 50 MHz DMA pacing reference and tick divider 511 control divider-write timing, not the nominal frequency used to calculate RF divider words. The 66,792-entry dither period is a numerical weighting cycle, not the number of divider writes guaranteed for each event or symbol. The physical event compiler encodes adjacent Q16 words with positive counts for both words. Exact numerical words and counts that round to an endpoint use the nearest such representation only when its recomputed average remains within 0.01 Hz of the requested frequency. Profiles that cannot meet that tolerance or keep one shared integer divider are rejected before acquisition.

Implicit continuous tone is submitted as one maximum-duration finite event. WsprryPi retains stop ownership and requests bounded drain when the operator or application stops it. Long QRSS events are submitted directly; the provider's fixed one-second DMA chunks bound coherent allocation and cancellation latency without imposing a 120-second logical-event limit.

Finite execution uses the complete plan duration plus a cleanup allowance. A deadline-triggered STOP is a failed operation even when bounded drain succeeds. Provider refusals retain their diagnostic text and terminal evidence; cleanup faults remain latched across repeated cleanup. A new execution requires fresh configuration and operation reconciliation. Terminal records are owned by their operation, so destruction of an earlier backend cannot replace newer evidence. The injectable clock is a typed test seam with no CLI or persistent configuration surface.

The intrinsic baseline is a shared RP1 product default. It is not an individual-board calibration. Si5351 behavior is unchanged.

The current production-proven path is a Raspberry Pi backend that uses Broadcom mailbox, DMA, PWM, and clock hardware to emit RF. The codebase has been refactored so transmission control and scheduling live in a generic controller, while platform-specific hardware work lives behind a backend interface.

## Standard Feld compiler contract

The backend-neutral compiler supports the immutable
`standard-feld-wsprry-v1` profile. This is a production data and execution-plan
contract only; neither hardware backend is qualified for Standard Feld by this
source-level implementation.

The profile uses the MIT-licensed
`wsprry-standard-feld-radiolib-5x5-v1` asset derived from RadioLib commit
`0795caa41c6350a2f862137cfc22528c2aaad2bc`. Its retained license is in
`third_party/RadioLib-Hellschreiber-LICENSE.txt`. The canonical asset SHA-256 is
`025c4ee1227a6d2043b460c973a98b3c5f875b64c1ee96d20a71ad2e78091227`.

The compiler:

- accepts ASCII space through underscore and normalizes lowercase ASCII to
  uppercase;
- rejects an empty message or any other byte before constructing a plan;
- preserves fixed seven-column cells and every accepted space;
- adds one blank leader and trailer cell;
- scans columns left to right and 14 physical positions bottom to top;
- derives every boundary from integer position counts at exactly 245
  positions per second;
- emits one event per physical position so every position remains an explicit
  cancellation and progress boundary;
- finishes in the RF-disabled state.

For `C` normalized characters the plan contains `98 × (C + 2)` positions and
has exact duration `2 × (C + 2) / 5` seconds. Absolute nanosecond boundaries
use integer round-half-up of `n × 1,000,000,000 / 245`; rounded per-position
durations are never accumulated.

To verify the checked-in production table against the canonical research JSON:

```bash
python3 tools/check_standard_feld_asset.py \
  --asset ../../docs/research/standard-feld/assets/font/font.json
```

Use `--emit` to print the deterministic initializer for maintainer review.
The compiler test is available as `make standard-feld-test` where the
standalone Makefile is supported.

This slice does not add parent configuration, scheduling, CLI, persistence,
status, UI, backend enablement, physical timing tests, RF tests, or release
support. Those remain separate integration and qualification work.

- **EVIDENCE:** The production table checker matches all 64 stored glyphs to
  the checksum-pinned canonical asset, and the compiler test covers frozen
  input, raster, timing, duration, progress, cancellation-boundary, and
  terminal-state contracts.
- **DESIGN DECISION:** One event is retained per physical position so every
  frozen position boundary is directly addressable for cancellation and
  progress reporting.
- **INFERENCE:** The existing backend-neutral event vocabulary can represent
  the compiled raster without another hardware primitive.
- **UNRESOLVED QUALIFICATION:** Neither existing hardware backend accepts or
  physically realizes this mode yet. Timing, cancellation latency, safe idle,
  spectral behavior, RF behavior, and operator behavior remain unassessed.

## What The Project Does

The component can:

- Configure a WSPR transmission from RF frequency, power level, PPM correction, and optional callsign/grid/power message fields
- Run either continuous-tone output or full WSPR symbol transmissions
- Schedule WSPR transmissions on proper window boundaries
- Stop, reconfigure, and restart safely
- Monitor backend-specific hardware faults and recover through backend-owned recovery logic

The public facade is `WsprTransmitter`. Higher-level code uses that class and does not need to manipulate DMA, PWM, mailbox, or watchdog details directly.

## High-Level Architecture

The architecture is split into three layers:

### 1. Controller / Facade

`WsprTransmitter` owns:

- Public API
- Transmission configuration state
- Scheduler and worker-thread orchestration
- High-level transmission state machine
- Symbol timing decisions
- Callback delivery

The controller decides when a transmission starts and when each symbol should be emitted. It does not own backend-private hardware sequencing state.

### 2. Generic Backend Interface

`WsprTransmitBackend` defines the hardware-facing contract used by the controller. The interface is intentionally expressed in generic transmission operations rather than Raspberry Pi DMA concepts.

Shared backend-neutral data types live in `wspr_transmit_types.hpp`:

- `WsprTransmissionPlan` Snapshot of transmission intent and configuration passed from controller to backend. It currently includes:
  - RF center frequency in hertz (Hz)
  - Tone spacing in hertz (Hz)
  - Logical output power level
  - Symbol count
- `WsprTransmissionConfigureResult` Small result returned by backend configuration. It currently reports the applied RF center frequency in hertz (Hz) after backend quantization or hardware adjustment.

### 3. Raspberry Pi Backend

`WsprRpiBackend` owns all Raspberry Pi-specific implementation details, including:

- Mailbox allocation and peripheral mapping
- DMA control-block setup and ring management
- PWM / GPCLK programming
- GPIO drive-strength based output control
- DMA watchdog monitoring
- Watchdog recovery and hardware reset behavior

Those details are intentionally kept out of the generic controller/backend boundary.

## Backend Model

The backend model is designed so additional hardware implementations can be added without changing the controller's scheduling and transmission logic.

Current backend responsibilities:

- Prepare hardware resources for a configured transmission
- Apply the transmission plan to hardware
- Report the applied configuration back to the controller
- Enable and disable RF output
- Emit controller-scheduled symbols
- Handle backend-private fault monitoring and recovery

Current controller responsibilities:

- Build the transmission plan
- Determine symbol timing
- Drive lifecycle sequencing
- Maintain high-level state
- Coordinate stop and restart behavior

## Transmission Lifecycle

At a high level, the lifecycle is:

1. `configure(...)` The controller stores user configuration, derives WSPR symbol data when message mode is selected, and builds the backend-neutral transmission plan.
2. `prepareTransmission()` The backend allocates or initializes hardware-specific resources.
3. `configureTransmission(plan) -> result` The backend applies hardware configuration and returns the actual RF center frequency in hertz (Hz) that will be used.
4. `startAsync()` The controller starts either immediate tone transmission or the WSPR scheduler, depending on mode.
5. `beginTransmissionOutput(plan)` The backend enables RF output.
6. `emitSymbol(plan, sym_num, tsym, symbol_index)` The controller calls this once per scheduled symbol. `tsym` is expressed in seconds. In continuous-tone mode, `tsym` is `0.0`.
7. `endTransmissionOutput()` The backend disables RF output.
8. `cleanupTransmission()` Backend resources are released during shutdown or reconfiguration.

This split keeps timing control in the controller while leaving hardware sequencing private to the backend.

## Repository Layout

```text
src/
  main.cpp                    Demo / test harness
  Makefile                    Standalone build rules
  wspr_transmit.hpp           Controller / facade public API
  wspr_transmit.cpp           Controller implementation
  wspr_transmit_backend.hpp   Generic backend interface
  wspr_transmit_backend_rpi.hpp
  wspr_transmit_backend_rpi.cpp
                              Raspberry Pi backend
  wspr_transmit_types.hpp     Shared state, plan, and result types
```

## Dependencies

Inside WsprryPi, this component uses ordinary sibling component trees that provide:

- WSPR message encoding
- Broadcom mailbox access and DMA-safe memory allocation

The standalone `Makefile` resolves them at `../WSPR-Reference`, `../Mailbox`, and `../Signal-Handler` relative to this component root. The compatibility stubs under `external/` remain part of this component's standalone boundary.

## Linux I2C adapter identity

On Linux, the Si5351 device uses the `linux-i2c` transport. Set `Si5351Device::Config::adapter_identity` to a metadata-discovered USB identity for stable selection; a nonempty identity overrides `i2c_bus` without rewriting it. VID/PID plus serial must match exactly one adapter. Without a serial, an explicit canonical USB topology identity is local to the host and port. MCP2221A requires stable identity; generic numeric I2C selection is retained. Metadata discovery never opens a device or probes a slave.

Injected `I2CAdapter` implementations must implement `queryCapabilities()`. Opening requires raw `I2C_FUNC_I2C` support before slave selection, and the production adapter verifies its retained sysfs/device binding before transfers. Fake adapters declare their capabilities explicitly. `Si5351Device::close()` returns success/failure; callers must preserve a close failure in startup or cleanup results. The production transmission controller combines execution and cleanup results, and repeated cleanup retains its receipt without reopening. These software checks do not prove physical output inhibition.

Run `make linux-i2c-identity-test` from this component's `src` directory for metadata-only identity, ambiguity, permission, renumbering, and rebind fixtures. The [parent engineering guide](../../docs/development/linux-i2c-identity.md) describes configuration integration, local container validation, and the separate physical qualification boundary. No native macOS USB transport is provided by this Linux path.

## Native macOS MCP2221A transport

The same Si5351 backend can use the explicitly selected `mcp2221a-hid` transport on macOS. Its production interface is `Si5351Transport`: open, checked byte transactions, close, and retained diagnostics. Linux descriptors remain inside the Linux compatibility adapter. Existing qualification tools and fake-I2C fixtures retain their `I2CAdapter` seam; new transports implement `Si5351Transport` directly.

Build from the parent `src` with `BACKENDS=si5351 ANCILLARY_GPIO=0 SI5351_TRANSPORT=mcp2221a-hid`. IOKit and CoreFoundation come from macOS; there is no HIDAPI dependency. `--si5351-transport` reports the compiled transport without probing. `--list-i2c-adapters` reads native registry metadata only. Set the exact reported `Adapter Identity` through the existing INI/CLI configuration; native HID ignores the retained Linux bus setting.

The [native transport guide](../../docs/development/macos-mcp2221a.md) defines identity, deadline, cancellation, and qualification limits. CLI configuration and selected-address validation are implemented; the native web adapter/status workflow and deferred machine-power UI slice are separate work. Compilation and scripted reports do not qualify a physical adapter or synthesizer.

From this component's `src`, run `make SI5351_TRANSPORT=mcp2221a-hid mcp2221a-transport-test si5351-planner-test si5351-transition-test si5351-startup-portable-test SUDO=`. The last target retains the Si5351 and controller startup assertions without linking Linux GPIO/MMIO sources.

## Building

```bash
cd src
make debug
```

Common targets:

- `debug` builds the debug test binary
- `release` builds an optimized binary
- `test` runs the hardware-free component suite without `sudo`
- `simulated-backend-test` and `simulated-backend-realtime-test` exercise only the simulated backend
- `transmission-controller-contract-test` and `si5351-planner-test` exercise backend-neutral contracts
- `si5351-transition-test` uses fake I2C, and `startup-quiesce-test` uses fake device boundaries
- `linux-i2c-identity-test` exercises metadata-only USB identity resolution
- `clean` removes build artifacts

The `watchdog` and `gdb` targets are live diagnostics, not ordinary tests. They refuse to proceed unless `WSPR_TRANSMITTER_LIVE_TEST=YES` is explicitly set. The live qualification targets only build their executables; running those executables requires a separate, reviewed hardware/RF procedure.

No hardware test, installation, service operation, GPIO, mailbox, DMA, I2C, or RF activity is part of the ordinary `test` target.

## Debian contract CI

The active `.github/workflows/debian-non-hardware.yml` workflow runs the simulator, transmission-controller, startup-quiescence, and fake-I2C transition contracts in an isolated Debian Trixie checkout without hardware or elevated privileges.

Si5351 transition, startup-quiescence, full debug-build, and physical-backend regressions use the ordinary sibling component trees recorded by WsprryPi. The workflow does not perform installation, service management, transmitter device access, live transmission, or RF qualification.

## Runtime Notes

- RF frequency values are expressed in hertz (Hz)
- Symbol duration values are expressed in seconds
- Power reporting helpers return estimated milliwatts (mW)
- The Raspberry Pi backend is the only production-verified backend at present

## License

This component is covered by the WsprryPi repository's root `LICENSE.md` (MIT).

## Extraction

To extract this component for independent use, copy `src/WSPR-Transmitter` and the required sibling components (`WSPR-Reference`, `Mailbox`, and `Signal-Handler`) while preserving their relative layout, then add repository metadata and an appropriate license file. Run the hardware-free suite from this component's `src` directory before considering any separately authorized physical-backend qualification. WsprryPi-specific integration should remain outside the extracted component.

## Si5351 comparison capabilities

The planner reports output frequency from the calibrated reference multiplied by the programmed PLL ratio, divided by the programmed MultiSynth and R-divider. Bounded rational approximation is used for the fractional ratios. The configured output drive strength is retained when applying tone control registers.

Execution first attempts all-output inhibition, then checks SYS_INIT before ordinary RAM programming. Initialization and post-programming PLLA/XA readiness each permit at most 50 reads with interruptible 1 ms waits. These attempt limits do not bound a blocking kernel I2C transaction. A valid non-ready status and an I2C transport failure are reported separately; either while RF is active fails execution and proceeds to disabling cleanup without re-enable. Cleanup failures are retained separately from the primary fault, including output uncertainty, and repeated cleanup returns the retained job receipt without I2C access. Accepted disable writes or register confirmation do not establish measured RF inactivity. Release item 6 was closed by maintainer acceptance after software repairs and two consecutive inhibited wspr1 I2C checks passed; historical SYS_INIT causation remains unestablished. See the [readiness investigation and disposition](../../docs/si5351-support.md). Duty-cycle fades use the scheduled event deadlines, including I2C overhead; missed slices are skipped. The typed `Config::monotonic_clock_for_test` hook lets hardware-free deadline tests advance waits and fake I2C latency on one controlled clock. Production leaves it unset and uses `CLOCK_MONOTONIC`; it has no CLI, INI, or UI control. Scripted MCP2221A channels likewise control `Channel::now()` and `waitPoll()` to test poll budgets and elapsed deadlines independently. Native channels retain the steady clock, 1 ms polling waits, and 500 ms transaction deadline. These fades still switch RF fully on/off and do not produce an analog amplitude envelope. Spectral improvement must be measured, not inferred from the shape name.

Maintainer-only typed options and the standalone backend harness support:

- `--pll-only`: compatible integer-MultiSynth plans retune PLLA without repeated reset or output inhibition. First and incompatible tones remain guarded.
- `--integer-ms`: choose a common even integer MultiSynth/R-divider over the full TONE/WSPR tone set, then tune through the fractional PLL.
- `--burst`: burst contiguous parameter bytes within one PLL/MultiSynth block while RF is off/inhibited, and elide unchanged stable clock controls. Active programming retains individual writes after a live burst/readiness failure. Cache elision requires exclusive register ownership; errors invalidate cache.

These three experiments remain opt-in; the application retains fixed-PLL HF planning and full inhibited 2 m transitions. No persisted setting or UI control was added. These options do not qualify a physical board, full encoded WSPR frames, other output paths or temperature extremes. Current limitations are described in the parent Si5351 support guide.
