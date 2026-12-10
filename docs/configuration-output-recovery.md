# Configuration and output recovery

Each Pi and Pico executes its own native schedule. See [native execution and output safety](native-execution-safety.md) and [Pico USB management](pico-usb-management.md). Configuration and backup validation reject unsupported backends and obsolete sections before applying a change. Keep the original files when validation refuses a document.

## Initial station setup

On a new local transmitter, follow **Review initial settings** to **Setup**. Review the station identity, frequencies, and output settings. The first valid edit saves automatically after a short pause. Opening Setup alone leaves initialization pending. Once the Pi confirms the save and finishes startup, continue editing normally. Transmission stays off until enabled on Operation.

## Current recovery

The current control contract reports scheduling authority for the selected transmitter. Rollback supports restoration of a previous local schedule on the selected Pi. Controller retirement records and durable receipts establish which controller has released authority. Keep the device held if an unresolved schedule or cleanup duty remains, and preserve the records needed for recovery.

For native stop, preserve unknown state until an explicit authenticated readback verifies disabled schedules and inactive, unowned output. Use local Console safety recovery when the target cannot be reached. Settings drafts remain separate from saved or enabled schedules.
