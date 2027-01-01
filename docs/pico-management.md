# Pico management

The Pi manages a Pico independently of its own transmitter backend. Saving a Fleet connection does not select an output or enable a schedule. Use the full target identity, current boot and revision, and existing authenticated management carrier. Duplicate display names remain distinguishable by identity. Native Pi GPIO/Si5351/RP1 behavior and the explicit simulated backend retain their own policies.

## Management connection

Select the saved Pico in Setup and open **Device I/O**. The saved profile determines the connection. USB uses the selected cable automatically. Engineering HTTPS uses the saved certificate settings. For Consumer Wi-Fi, check the displayed address, enter the saved Pico Wi-Fi password, and press Enter or select **Connect**. The password clears after each attempt. Check the connection message beside the controls to confirm the result. Select another saved profile to change connections.

After the connection is confirmed, Setup reads the saved settings automatically. Wait for the reads to finish before saving. When returning to the same Pico and profile, compare retained edits with the current saved values. If the login expires, select the Pico again and reconnect. If all three logins are occupied, use **Recover an Occupied Pico Login** to inspect them and retire only a login you recognize.

On consumer Wi-Fi, the Pi can repeat an interrupted configuration or signal read once within the existing login and request deadline. If the connection still fails, check the selected Pico and reconnect. The Pi does not repeat a save, profile change, or stop command automatically.

In **Signal Setup**, check the profile selection message before enabling transmission. If a change is unconfirmed, use **Read saved settings** to check the Pico before submitting another change. Reconnecting does not establish whether the earlier request succeeded.

### Diagnose a managed Wi-Fi disconnect

On the managing Pi, run `journalctl -u wsprrypi.service -b --grep=PicoRadio --no-pager` after a connection failure. Match lines by the local `id` and start with the first `retry` or `failed` event. A `recovered` event confirms that the interrupted read received a validated reply. A logout event reports cleanup of that login and repeats the original failure details. It does not establish the outcome of a save.

`resource` identifies the underlying request, which can differ from the editor being loaded. `leg=identity` identifies the separate public identity check. `phase` locates the client check, and `transport` identifies the socket or HTTP stage. `wire` is the parsed HTTP status, or zero when no status was parsed. `peer` reports only recognized outer error codes. Treat these codes as observations, since the outer HTTP error is unauthenticated. A complete HTTP reply can still fail authentication or device binding.

Compare `elapsed_ms` with the exchange budget, and `received` with `expected` for incomplete responses. Both response counts include headers. Expected size is zero until framing is known. A nonzero `errno` is the local socket error. A timeout or closed connection alone cannot establish why a remote device stopped responding. The journal excludes credentials, session selectors, station settings, and message bodies from these entries.

## Recover and Update

The protected Pi USB installer adapter accepts `recover-update` for an interrupted, flash-verified upgrade that remains in verification hold. Ordinary `recover` continues to use its original frozen installer and image. The correction uses the installer selected by a new image check. A missing or incompatible installer stops the operation. This is an installer command. The current Fleet browser has no firmware installation action.

1. Keep the selected member out of service. Confirm disabled transmission, no owner or active job, stable power, and the original USB port. Preserve its private transaction directory. Use `plan` with a fresh protected cache destination and the required control schema digest. Verify a different, compatible normal image.
2. Supply `recover-update` with the original `--transaction`, checked cache path via `--bundle` (or `--local-bundle` for a developer plan), matching `--device`, `--board pico2_w`, `--yes`, and the same control digest. The running checkpoint must report `correction_awaiting_bootsel` before physical reconnection. Repeat the identical request on the same port in BOOTSEL. Keep the plan available between stages.
3. Treat `application_verified_maintenance_held` as pending. Retain the returned successor transaction privately. Check identity and saved settings before separately requesting `recover` with that successor and `--finish-verification`. An ordinary retry cannot authorize release. Require a verified complete result, a matching target, and a disabled member before reconnecting it to control.
4. Keep both receipts and backups. If a stage fails, preserve the reported state and investigate before retrying. An interrupted write must use the successor's frozen installer. Never substitute a new image in an existing transaction or erase the device to resolve verification.

Standalone installer state and Pi-managed state have independent ownership. Continue with the installer that owns the original receipt. The Pi adapter rejects transactions outside its private state tree.
