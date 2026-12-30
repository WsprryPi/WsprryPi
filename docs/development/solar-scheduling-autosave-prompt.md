# Implementation prompt for Solar Scheduling autosave

Implement autosave for **Setup → Solar** on **This Pi** and verified paired Pis in WsprryPi. Read the [Solar Scheduling autosave plan](solar-scheduling-autosave-plan.md) in full. Its transition table, recovery rules, and acceptance cases are requirements for this task. The 800 ms delay and acceptance of valid intermediate saves are settled decisions.

## Boundaries

Read applicable AGENTS.md files and follow Impeccable before editing the UI. Record the checkout, branch, HEAD, status, staged and unstaged changes, and both Git whitespace checks. Preserve existing work. Compare the current source with the plan’s reference revision. Adapt to renamed internals while preserving behavior. Stop and report any incompatible contract or missing safeguard that would require expanding scope.

Keep changes in WsprryPi-UI and directly affected regression tests. Preserve Signal Setup autosave, initial setup, the general paired editor’s explicit save, Pico, and unrelated controls. Limit shared changes to coordinating same-device writes, protecting drafts, and guarding Solar dispatch. Leave scheduling calculations, RF behavior, backend, protocol, authorization, dependencies, and build and release workflows unchanged. No hardware, live stations, installation, services, deployment, sibling repository edits, staging, commits, pushes, or CI dispatch is authorized by this prompt.

## Implement in order

Paths starting with `data/` or `tests/` below are relative to `WsprryPi-UI/`.

1. Trace the current manual path from `data/views/scheduling.php` and `data/scheduling-editor.js` through `data/pi-target-client.js` and `data/configuration-recovery-client.js`. Inspect `data/index.js`, `data/setup-targets.js`, and `data/pi-target-editors.js` for competing writes. Capture existing validation, persistence, and recovery behavior with tests before extracting candidate preparation and reconciliation.
2. Separate the verified baseline, raw draft, and immutable submitted snapshot per target. Track selection epoch, edit generation, last edit time, and operation identity independently. Let users keep typing during ordinary sends and readback. Preserve invalid text, focus, caret, and open periods. Honor the plan’s capacity limit and protect unresolved entries.
3. Invalidate the previous deadline on every distinct edit. Start a new 800 ms deadline only when the operator’s draft is valid and changed. Cover the Solar switch, period switches, lists, frequencies, and angles. Coalesce duplicate events and protect IME composition. Cancel stale callbacks. Initial population, polling, reconnect, and selection cannot authorize writes. Keep `data-manual-save` so the generic host PATCH never submits Solar.
4. Validate the entire candidate, including disabled periods. Reveal hidden errors with Solar still off. Preserve blank inheritance, WSPR skip values, all periods off, inactive modes, precision, and untouched preferences. Mirror grid and profile only for a real edit. Suppress invalid and unchanged candidates.
5. Coordinate writers by physical device. Respect existing dirty work, in-flight PATCHes, holds, and recovery. Preserve independent Stop access. Send the existing conditional full-settings PUT via the Pi client. Recheck target, generation, authority, revision, and locks at expiry and synchronously after session acquisition immediately before fetch. Limit the optional guard to Solar. Release only the matching provisional attempt on proven non-dispatch.
6. Confirm a matching receipt and bounded readback before showing Saved. Reapply only fields edited since submission to the verified result. Show a newer draft as unsaved or invalid even when an older version succeeds. Only uninterrupted success permits one follow-up at the later of matching readback and the last edit plus 800 ms. Revalidate before sending. Pause on uncertainty, loss of authority, navigation, or conflict. Never automatically replay an uncertain operation or silently rebase a stale draft. Preserve status checks, comparison, review, and read-only retries.
7. Replace Save schedule with accessible **Unsaved**, **Saving…**, **Saved**, and actionable failure and recovery feedback. Provide Discard changes for unsent drafts and Resume saving after verification. Keep recovery controls outside disabled fields. Preserve unsaved work across target changes and warn on exit without flushing. Keep the following guidance visible beside **Enable Solar scheduling** even when off.

> Changes save automatically. To prevent transmissions while editing your schedule, turn off Transmit first.

Ordinary edits require no confirmation and must work with Transmit on or off. Never change Transmit or boot settings, or invoke Stop, as a side effect.

## Prove the behavior

Run every acceptance case in the plan using hardware-free fixtures. Use fake time and controllable requests to test both sides of the deadline and every asynchronous boundary. Verify the exact target, conditional revision, operation ID, payload, request counts, confirmed state, and visible draft. Test local and paired targets across all supported modes. Preserve assertions for unaffected editors. Include these checks in addition to normal editing.

- Start with A saved. A → B → A before dispatch sends nothing, even during session acquisition. Reverting after B was sent requires exactly B then A on uninterrupted success. Invalid later text must survive B’s confirmation without a follow-up.
- With Basic `20m` and only Evening Gray Line enabled by the edit, verify a blank list stays blank and inherits Basic. Entering `40m` within the delay saves only the override. Waiting for confirmation first saves twice. Verify both Transmit states without operating a transmitter.
- While B is outstanding, queue C and then interrupt eligibility. Restore eligibility before B returns. No automatic C write is allowed. Test same-device reentry, a different device, Stop, and lost authorization. Verify recovery never uses another device’s receipt.
- Race the Solar PUT against host and paired saves in both orders. Test external revision changes, ambiguous outcomes, failed readback, expired comparison evidence, and discard failure. Require preserved drafts, reachable recovery, and no stale overwrite or automatic replay.

From WsprryPi-UI update `tests/scheduling_editor_browser_test.js` and `tests/pairing_actual_browser_test.js`. Replace manual clicks with observable state and request assertions. Arm lost-response injection before the triggering edit. Run `npm test` and `npm run test:browser`. Inspect the parent recipes before execution. From `src/`, run these focused simulated-only checks with hardware access disabled.

```sh
export WSPRRYPI_DISABLE_HARDWARE_ACCESS=1
make BACKENDS=simulated ANCILLARY_GPIO=0 SUDO= build/bin/ui_source_regression_test host-configuration-http-test pi-pair-operations-test pi-pair-recovery-test build/bin/pi_pair_browser_fixture
./build/bin/ui_source_regression_test
```

From `WsprryPi-UI/`, run the default pairing path without Insights flags. Require a single committed write and receipt recovery without replay.

```sh
node tests/pairing_actual_browser_test.js "$PWD/../src/build/bin/pi_pair_browser_fixture"
```

Inspect desktop and mobile light and dark renderings with Impeccable, including keyboard operation, focus, pending edits, validation, paused saves, recovery, and successful confirmation. Review the operator handbook read-only and identify the exact instructions and screenshots needing separate authorization.

Review the final diff against the plan. Correct in-scope failures and rerun affected checks. Report revisions, files changed, commands and outcomes, visual evidence, Documentation Impact, remaining gaps, and final Git status. An unavailable fixture, skipped required check, or unresolved race remains open. Claim only software behavior actually demonstrated.
