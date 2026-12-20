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

## Initial publication checks

Four existing HTTPS downloads matched their digest names, including RC.2.4 (`09d27759f5c030a383e2a7a3fe83aa92991a8d8c2257ff188a4ef48469439a99`). The initial Cloudflare account returned a legacy Worker with QUOTAS and no INBOX binding. Publication stopped before mutation. Verify the correct account, current code, settings, namespace, prior assets, and rollback version before adding any package. Never deploy a concurrent service checkout or change admission for publication.

## Verified source and distribution

[Producer 677bc9eb99c2efb4994895798a7de62bbe550c9f](https://github.com/WsprryPi/WsprryPi/commit/677bc9eb99c2efb4994895798a7de62bbe550c9f) passed [non-hardware validation](https://github.com/WsprryPi/WsprryPi/actions/runs/50640481660). The independent native repeat used the same make targets at -j4 with `CXX="g++ -fsanitize=address,undefined -fno-omit-frame-pointer"`. All 39 native and HTTP outcomes passed without sanitizer reports. [Manual 768172add08cf16fcc99b0de256e4e8323c60a53](https://github.com/WsprryPi/WsprryPi-Docs/commit/768172add08cf16fcc99b0de256e4e8323c60a53) passed [documentation CI](https://github.com/WsprryPi/WsprryPi-Docs/actions/runs/50640597119). These commit diffs enumerate the exact changed paths.

The [public manual](https://wsprry-pi.readthedocs.io/en/devel/User_Interface/Maintenance/support_bundle.html#command-line-alternative) served both anchors and two verified RC.2.4 pins. This interim correction replaces the pre-Option B command. The interim manual warned against the older repeat-attempt wording until the replacement became available. The new genuine screenshot and pages passed desktop and mobile review at 1280, 390, and 320 pixels. From WsprryPi-Docs:

```sh
source docs/.venv/bin/activate
python -m sphinx -b html docs docs/_build/html
python -m sphinx -b linkcheck docs docs/_build/linkcheck docs/Support/index.md docs/User_Interface/Maintenance/{index,support_bundle}.md
```

Build from the exact clean producer revision above on a local branch named `devel` in a disposable clone. Detached HEAD embeds a different version and failed hosted verification with HTTP 404. The following commands produced identical bytes in both modes. The Debian digest matched the Mac digest. The published package is `4.0.0-rc.2.4-devel+677bc9eb`, SHA-256 `ea58d6eaf004c111b9f368dbdc32a85c5634e0a80e5644b4bd5a9948a93700a7`. [Download the verified package](https://support.wsprrypi.net/support-ea58d6eaf004c111b9f368dbdc32a85c5634e0a80e5644b4bd5a9948a93700a7.pyz).

```sh
out=$(mktemp -d)
python3 support/dropbox-issuer/build.py https://support.wsprrypi.net 414 --support-inbox --verify-hosted --output-dir "$out/issue"
python3 support/dropbox-issuer/build.py https://support.wsprrypi.net --invitation --support-inbox --verify-hosted --output-dir "$out/pin"
cmp "$out"/issue/*.pyz "$out"/pin/*.pyz
shasum -a 256 "$out"/issue/*.pyz
python3 -B scripts/tests/support_admission_test.py "$out"/issue/*.pyz
```

ZIP integrity, both version markers, client, uploader, collector, policy, manifest contract, and both public metadata files matched. The build embeds no external executable. OpenSSL, Python, and age remain external. Both zipapps verified the public generation 9 signature, protocol, and version floor using private temporary rollback state. In network-disabled Debian, `python3 support/dropbox-issuer/package_offline_test.py` passed incompatible issuance and both modes across absent, broken, stopped, and running installations. These are synthetic installation states. The RC.2.4 and candidate zipapps each passed all 32 transport checks.

Support Inbox independently advanced to [83af7ca](https://github.com/lbussy/Support-Inbox/commit/83af7ca4069f7bbf27d4b7134fc9f1803e9a7539f2ed6534dbd4e7683a0f57dd) during validation. Automatic admission now has an offline implementation. Activation remains separate. In a disposable archive of that commit's Services/Cloudflare directory, run `bash test-direct.sh "$modules" "$producer"` with the absolute WsprryPi support/dropbox-issuer/node_modules directory and extracted RC.2.4 support_upload.py. Repeat in the disposable copy with only the expected uploader digest changed from `5a3a3c5e6a99d99ee44ccc84fc5c7472974c1be567e364f47c5b4e087bd59601` to `70cb4f0e3484be0270b6a042e04a62404f0955c139a61c72721c9139bc9c5926` and the extracted candidate module. Both network-denied workerd runs passed producer transfers, hash checks, manual limits, automatic issues, concurrent invitations, grant history, shutdown, restart, and rollback. These checks exercise the transport and service fixtures separately from browser interaction. No production activation was tested.

## Publication and final checks

The scoped production session resolved to a distinct account with `wsprrypi-support`, the existing `INBOX` Durable Object, no `QUOTAS`, an empty issue map, protocol 2, and generation 9. The production module matched the reviewed c57d2b7 bundle byte for byte. Wrangler 4.171.1 staged the fifth asset with `versions upload --keep-vars` in an isolated profile. The previous version `13cf392c-a026-4d3d-b188-8f8c389ef314` and replacement `912b77bb-a31f-4b8a-b910-9620021e9d58` had identical script ETag, runtime, and binding resources. The original version remains the rollback reference. After `versions deploy`, the replacement served 100 percent and verification matched the same namespace, settings, and module. All four prior downloads and the new package matched their local bytes over HTTPS. No policy, routes, credentials, or service logic changed.

Both hosted builds passed. A separate curl download matched the original package with cmp and SHA-256. Its packaged verifier accepted the signed generation 9 policy. All 32 admission checks passed against the retrieved ZIP. The network-disabled Debian package fixture used the retrieved bytes and both generated commands with local curl, sudo, and provider doubles. Incompatible issuance stopped before upload. Both commands passed in absent, broken, stopped, and running installation scenarios. No real PIN, grant, or diagnostic transfer was used.

[Manual 2db8d7c](https://github.com/WsprryPi/WsprryPi-Docs/commit/2db8d7c995a8eaaf28698e8e5556a101cca00ca9) updates only the two commands and removes the interim warning. Sphinx HTML and targeted link checks passed. The first headless screenshots were blank. Chrome DevTools captures after page load showed the final commands at 390 and 1280 pixels without page overflow.

[Manual CI](https://github.com/WsprryPi/WsprryPi-Docs/actions/runs/50643463258) passed. During [Read the Docs build 36798705](https://app.readthedocs.org/projects/wsprry-pi/builds/36798705/), the previous pin remained visible. After propagation, the canonical HTML contained both complete generated commands with the issue placeholder, both navigation anchors, and no interim warning or previous pin. Producer compatibility is qualified for the reviewed policies. Service activation remains a separate decision.
