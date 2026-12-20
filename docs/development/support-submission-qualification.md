# Support submission qualification

WsprryPi devel started at `f85c1bb536878d4c4c0dd2fbbf043241c0ca9799`, WsprryPi-Docs devel at `49ecaf2ab3024d7a8e8e8fac70b0f1f43ff4ad15`, and Support Inbox main at `d5c2bb224e2e95aad9a9ec0e5e9f4f58f7272f3d5eb4cafd378330069d31c4d5`. [ADR-020, ADR-026, and ADR-027](https://github.com/lbussy/Support-Inbox/tree/d5c2bb224e2e95aad9a9ec0e5e9f4f58f7272f3d5eb4cafd378330069d31c4d5/docs/decisions) distinguish the deployed explicit allowance from planned automatic initial eligibility. Concurrent service edits were excluded. No live submissions, policy changes, or hardware operations.

## Evidence

Use an issue number for an eligible initial submission. Use a private PIN to create an issue afterward or for a follow-up or support without GitHub. Recollect to change methods. The [contract](../support-bundle-private-intake.md#controlled-issue-uploads) preserves protocol 2, invitation identity, receipt schema 1, link checks, delivery order, and both content hashes. Only the service resolves eligibility, lifetime accounting, PINs, and correlation.

The following commands passed on the candidate. Run the UI commands from WsprryPi-UI. Run native and collector tests inside fresh network-disabled Debian containers using wsprrypi-merge-validation:local, a tracked source copy at /work, and read-only Git metadata. Missing Git metadata prevented the first build. The repeat passed 12 native checks and 27 HTTP scenarios.

```sh
php -l data/views/maintenance.php
node tests/support_bundle_ui_test.js
node tests/support_intake_ui_harness_test.js
WSPRRYPI_SUPPORT_INTAKE_SCREENSHOT_DIR=/tmp/wpi-method-ui node tests/support_intake_ui_integration_test.js
```

```sh
make -C src -j6 BACKENDS=simulated ANCILLARY_GPIO=0 SUDO= support-bundle-job-manager-test support-bundle-http-test support-bundle-private-artifact-test support-bundle-age-roundtrip-test ci-support-lifecycle-test
python3 -B scripts/tests/support_upload_offline.py
python3 -B scripts/tests/support_admission_test.py
python3 support/dropbox-issuer/client_test.py
bash scripts/tests/collect-support-bundle_test.sh
python3 support/dropbox-issuer/age_offline_test.py
```

The age fixture used a read-only /fixture prepared with `python3 support/dropbox-issuer/age_offline_test.py prepare` in wspr-apt-enrollment:test after the first image lacked GPG. Five client tests passed. The admission double checks 32 outcomes at the shared HTTPS boundary, independently of the browser and SSH interaction tests. It models explicit and automatic grants, consumed, closed, invalid, and pull request responses, denials, outages, interrupted issuance, partial transfers, malformed replies, and hash mismatch. It does not test a deployed automatic policy. The downloaded RC.2.4 package from `657852a10daa21f75a257da4c146024a9571c3e4` first failed the new invitation 400 classification. Its digest-specific regression expects uncertainty and zero uploads on that response. Both implementations stop without replay.

## Findings and reassessment

- High · The issue-first choices hid follow-up PIN entry. Maintenance now labels methods before collection. Chrome 159 passed seven consent scenarios and 21 workflow scenarios including private and new issue cases, stale responses, and recovery. Impeccable review covered 1440, 720, 390, and 320 pixels, light and dark, keyboard activation, focus, and live status. Medium · Long content overflowed the 320-pixel grid. Wrapping and minimum track sizing resolved it. The 720-pixel check approximates doubled zoom. Actual screen-reader output and browser zoom remain unverified.
- High · The shared uploader inferred exhaustion and suggested another direct attempt. Rejection guidance now requests private follow-up and reconciliation for uncertain delivery. The client and wire tests check refusal and retention. Medium · Generated NEXT-STEPS directed even PIN users to recollect. Conditional guidance and collector assertions distinguish switching methods.
- High · Retired issuer deployment instructions and public diagnostic attachment suggestions risked misrouting private files. The issuer README, maintainer runbook, GPT prompts, and issue template now direct private delivery to Support Inbox. Independent review caught remaining multi-Pi reuse language, removed on reassessment.
- Medium · The missing-age fixture omitted the incompatible issuer run. Exact assertions now count nine downloads and ten private directories. Retest passed.

## Publication gate

Four existing HTTPS downloads matched their digest names, including RC.2.4 (`09d27759f5c030a383e2a7a3fe83aa92991a8d8c2257ff188a4ef48469439a99`). The available Cloudflare account returned a legacy Worker with QUOTAS and no INBOX binding. Publication stopped before mutation. Verify the correct account, current code, settings, namespace, prior assets, and rollback version before adding any package. Never deploy a concurrent service checkout or change admission for publication.
