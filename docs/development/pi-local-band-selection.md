# Pi-local band selector contract

## Configuration representation

The Pi owns `private.band_selector` in its SQLite `local-settings/1` configuration record. The field is optional. Absence selects the existing native table and frequency-suffix behavior. Once present, its value must be a complete object. The controller role has no such field. Legacy Pi INI input encodes this same object as one line of JSON under `[Band Selector]` with the key `Profile`. A malformed profile is a configuration error. All object fields listed below are required. Unknown members, duplicate keys, fractional numbers, and booleans in numeric fields are invalid.

| Field | Values and meaning |
| --- | --- |
| `route` | `manual`, `native`, or `i2c`. Manual suppresses native assignments. Native retains existing GPIO behavior. |
| `mode` | `simple` or `binary`. Each map remains independently stored. |
| `board`, `chip`, `mapping` | Board is `logic` or `relay`. Chip is `pcf8574` or `pcf8574a`. Mapping is `identity`. Relay channels 1 through 8 correspond to P0 through P7 on an identity-wired board. |
| `adapter` | Null until selected, otherwise exactly one member, `bus` (nonnegative signed 32-bit integer) or `identity` (nonempty durable USB identity in the Linux I²C identity grammar). |
| `address` | Null or a seven-bit integer in 32–39 for PCF8574 or 56–63 for PCF8574A. |
| `speed` | Null or an object containing `adapter` (identical to the selected adapter), `source` (`declared`), and `hz` (integer 1–100000). A declaration describes the external bus configuration. |
| `simple`, `binary` | Each is an object with one member per canonical amateur-band name. Each member is null for unassigned or an integer. Simple accepts 0–7 and Binary accepts 0–255. |
| `inversion_mask`, `idle`, `intermediate` | Logical-order bytes. The mask defaults to 0. Idle and intermediate may be null in a draft. A null intermediate disables that step. |
| `between_jobs` | `idle` (default) or `hold`. Startup, shutdown, and fault cleanup request idle. |
| `release_ms`, `dwell_ms`, `settle_ms`, `lead_ms`, `tail_ms` | Whole milliseconds from 0 through 1000, initially 50, 0, 50, 200, and 200. Disabled intermediate requires zero dwell. Release plus dwell plus settle plus lead is at most 1500. Two 100 ms operation allowances and a 300 ms dispatch reserve bring the total preparation budget to at most 2000 ms. |
| `confirmation` | Null or an exact copy of the confirmed circuit fields and PTT allocation described below. |

The canonical map keys in catalog order are `2200m`, `630m`, `160m`, `80m`, `60m`, `40m`, `30m`, `20m`, `17m`, `15m`, `12m`, `10m`, `8m`, `6m`, `5m`, `4m`, `2m`, `1.25m`, and `70cm`. Every realized RF-on frequency must correlate to an assigned band with the same resulting logical pattern. Logical one asserts a channel. The physical port byte is the logical pattern XOR the inversion mask. The conversion applies once to each full-byte write.

Confirmation binds `board`, `chip`, `mapping`, `adapter`, `address`, `speed`, `inversion_mask`, `idle`, `intermediate`, `release_ms`, `dwell_ms`, `settle_ms`, `lead_ms`, and `tail_ms`, plus a `ptt` object containing `enabled` (boolean), `pin` (the saved Amp Pin), and `active_high` (boolean). Enabling I²C requires the operator to confirm both idle selection and timing suitability for this circuit. Changing any bound field clears the confirmation in the draft. An enabled route requires a selected adapter, address, speed, and idle. Confirmation records an operator decision. Software cannot verify that an external interlock is installed or that a relay has reached its commanded position.

## Save and admission contract

The local settings request carries `expected_revision` (the configuration record's decimal revision string), `band_selector` (the complete profile), and `ptt` (the same three fields as the confirmation). The existing local command authorization applies. The Pi validates the proposed after-image at that revision and commits the selector and PTT in the same settings-owner transaction. Shared settings and capability documents retain their existing shapes.

A selector-domain change takes effect at process start. A successful change or uncertain commit inhibits dependent local RF until restart. Saving the former settings again preserves that inhibition. The saved configuration can be edited offline. Selecting a remote station gives no ownership of these outputs.

The local browser reads and saves the complete draft at `/config/band-selector`. A standalone CLI test tone without managed state has no saved selector profile. A managed Pi uses its startup profile for local work, including a test tone requested through Setup. Malformed stored settings hold local output. The existing Maintenance recovery path can restore a previously validated backup.

The save lock order is test-tone lifecycle, configuration update, native management admission, selector domain, and settings transaction. Execution owns its job through backend cleanup and amplifier tail. The bus transaction order is device-operation mutex followed by adapter guard. I/O uses the admitted snapshot. Cancellation invalidates the epoch and attempts independent PTT release before waiting for any outstanding transfer. A write already submitted to the kernel can physically complete later. An unsuccessful PTT release or unconfirmed RF shutdown prevents an idle write.

## Physical qualification procedure

Obtain separate authorization for a bench session. Record the board revision and chip for each logic breakout and relay board. Disconnect RF and independently inhibit the amplifier. Verify pull-up rail voltages, power domains, grounding or isolation, and the absence of backfeed before connecting the Pi. Check power-up and power-loss output states with the external interlock in control.

With RF inhibited, observe P0 through P7 and PTT across startup, intermediate selection, target selection, tail, and idle. Compare release and settling times against the actual load and measure relay contact movement or receiver thresholds. Disconnect the adapter during a transfer, record its actual timeout and terminal state, and verify the independent inhibit with the application stopped and the expander still powered. Restore power and verify that an explicit restart establishes idle before new admission. RF qualification requires separate approval for the specific frequency, mode, duration, output path, attached hardware, and stop procedure.
