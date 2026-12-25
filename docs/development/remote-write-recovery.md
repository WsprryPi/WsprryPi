# Recovering an accepted remote write

The target owns the accepted settings and the operation result. The controller and any intervening gateway retain their own outstanding records until they recover the exact result or complete an explicit review. A lost reply is an unknown outcome. A matching current setting, a new browser session, a replacement controller, or moving a Pico does not resolve it.

Use the original operation identity and authenticated target context to recover the result. Do not resend a save to discover its outcome. If exact recovery is unavailable, require a fresh authenticated readback and explicit review. Retire the original context before another write. Preserve the unresolved historical outcome.

See [storage ownership](sqlite-storage-contract.md) and the [application control contract](../../src/application_control/README.md).
