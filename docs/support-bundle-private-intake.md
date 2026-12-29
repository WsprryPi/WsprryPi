# WsprryPi Support Bundle Private Intake Contract

Maintainer operations are documented in the [Support Bundle Intake Maintainer Runbook](support-bundle-maintainer-runbook.md).

## Purpose

This contract defines how a user can generate a support bundle locally, inspect it, associate it with useful support context, encrypt it for the maintainer, and deliver it through an enabled issue or a private invitation.

Bundles may contain identifying or operational information such as email addresses, amateur-radio callsigns, Maidenhead locators, hostnames, configuration, and private-network addresses. They are not intended to contain passwords, authentication tokens, private keys, or other secrets.

## Security and Identity Model

The workflow provides:

- public-key confidentiality for the uploaded bundle;
- integrity checking of the readable archive and encrypted upload;
- a readable local artifact the user can inspect before sharing;
- private transfer without publishing the maintainer's email address;
- correlation between the bundle and a support case; and
- an authenticated, replaceable upload destination.

It does not attempt to prove the uploader's identity or contact information, prevent deliberate diagnostic modification, hide upload metadata from Dropbox, guarantee availability against a determined denial-of-service attack, or permit anonymous GitHub issue creation.

The application-generated manifest records what the application collected. It is not an identity attestation.

## Project and Key Separation

WsprryPi SHALL have its own:

- bundle-encryption key pair;
- support-intake manifest-signing key pair;
- Dropbox `Incoming` and `Processed` directories;
- project identifier; and
- documented public-key identifiers and fingerprints.

Bundle encryption and intake-manifest signing SHALL use separate key pairs.

| Function | Private key used by | Public key used by |
|---|---|---|
| Bundle encryption | Maintainer during decryption | Installed application |
| Intake-manifest signing | Maintainer administration tool | Installed application |

Private keys:

- MUST remain under the maintainer's control;
- MUST NOT appear in the application, repository, installer, documentation, CI, logs, Dropbox, or published manifest;
- SHOULD be stored in the macOS Keychain when practical;
- SHOULD have an encrypted backup in the maintainer's password vault;
- MUST be rotated if compromise is suspected; and
- SHOULD be retained while related artifacts may still need validation or decryption.

Public keys MAY be distributed with the application or public repository. Each MUST identify its project, purpose, and version and have a documented fingerprint.

## Bundle Contents and Manifest

The application SHALL collect only information reasonably relevant to support. Known passwords, tokens, cookies, OAuth credentials, SSH private keys, encryption or signing private keys, and password-vault contents MUST be excluded or redacted.

Potentially identifying diagnostic categories MAY be included when relevant, but MUST be disclosed before upload. These include email addresses, callsigns, locators, hostnames, usernames, internal IP addresses, device identifiers, logs, and configuration.

Every version-1 readable bundle SHALL contain a machine-readable manifest with exactly these top-level fields:

```text
schema_version
contract_version
project_id
project_version
case_id
created_at_utc
collection_options
privacy_categories
support_context
collection_warnings
files, with relative path, size, and SHA-256
```

The v1 manifest deliberately contains no installation identifier, encryption key, recipient, fingerprint, or upload destination. Those values are not needed to inspect the readable archive and some are selected only after finalization. Collection errors, omissions, and partial results SHALL be recorded.

Private archives contain no symbolic links. When the collector removes links, `omitted-symlinks.txt` records their shell-escaped bundle paths. A `preserved` entry means the OS release or a recognized Apache configuration and its enablement record are already captured. A `review` entry raises `symlinks_omitted` because the link is unexpected or the corresponding evidence is incomplete. Treat paths as untrusted text.

## Local Creation, Review, and Finalization

Each admitted job owns its support context, review state, finalized archive, encrypted file, receipt, and upload state. A rejected request, including a failure to start collection, leaves the current job unchanged. A new job cannot use a previous job’s downloads or consent. A request without a GitHub issue produces a receipt with a null `issue_url`.

By default, the browser requires explicit approval of the retained candidate. The readable download is optional and does not grant or revoke approval. Finalization validates the checksum file and the archive against the collector’s recorded digest even when the browser skips the download. After finalization, the browser checks private upload availability automatically. If the check expires before encryption or submission, the operator must check again and renew consent for that action. The default path uses separate actions for collection, approval, encryption, and submission. **Encrypt and send without review** followed by **Create and send** authorizes these steps for one new job only. The PIN remains in browser memory until submission and is excluded from collection. Changing methods, cancelling, or leaving the page clears the one-click choice. A failed approval, availability check, or encryption stops automatic submission. The browser must not replay a support POST against another endpoint on failure or redirect. Restored checkboxes and enabled buttons grant no permission. A page reload or history restoration clears browser consent, even for the same issue.

Starting a new collection does not delete retained files. Expiration of an earlier job removes only its own files. A late download callback for an earlier job cannot authorize the current job’s next step.

Bundle generation SHALL produce:

1. A readable local archive for the user.
2. An encrypted upload artifact containing the exact bytes of that archive.
3. A readable receipt for the encrypted artifact.

The current WsprryPi `.tar.gz` format MAY remain the readable artifact; this contract does not require ZIP.

The Pi SHALL retain the readable archive locally before upload. The application SHALL show its filename or download result, size, case ID, included data categories, collection warnings, and a warning that the bundle may identify the user, station, equipment, or network. It SHALL offer local download or saving and separate controls to continue or cancel.

The application SHOULD encourage inspection. It MUST allow the user to download the readable archive independently of encryption and submission. Upload requires explicit consent in either workflow.

The default review sequence is:

```text
choose collection options and support context
collect
build readable archive
offer optional download for local review
either cancel/recollect with changed options, or approve the retained candidate
finalize readable archive
hash the exact readable archive bytes
encrypt those exact bytes
verify the ciphertext and write the readable receipt
offer both files for independent optional download
send the encrypted artifact and receipt only with separate consent
```

The application MUST NOT recollect diagnostics between review and encryption.

## Integrity Terminology and Local Receipt

The application SHALL calculate the finalized readable archive's SHA-256 digest and SHALL provide a receipt containing exactly the v1 fields:

```text
schema_version
project_id
case_id
artifact_id
created_at_utc
archive_filename
archive_size
archive_sha256
encrypted_filename
encrypted_size
encrypted_sha256
bundle_encryption_key_id
issue_url, nullable
upload_state = encrypted_artifact_downloaded
```

Support Inbox requires the literal `encrypted_artifact_downloaded` for version 1 receipts. The Pi creates the receipt at encryption time. This field proves neither a browser download nor delivery. The Python maintainer inspector also accepts `encrypted_artifact_ready` from affected development builds. Keep the original receipt unchanged.

Documentation and UI MUST distinguish a hash, a digital signature, and encryption. A hash alone MUST NOT be called a signature. A bundle application signature is optional and, if implemented, attests to the manifest and file hashes rather than the user's identity.

## Bundle Encryption

After approval and encryption consent, the application SHALL encrypt the exact readable archive bytes with the WsprryPi bundle-encryption public key using a standard format such as `age`.

It SHALL record the key identifier, require successful non-empty exact-size and SHA-256-verified output, retain the readable archive unless the user deletes it explicitly, and never upload the readable archive. Real packaged-`age` encrypt/decrypt fixtures validate the format; the application does not claim that superficial ciphertext parsing proves decryptability.

Recommended encrypted filename:

```text
wsprrypi-support-<case-id>-<artifact-id>.tar.gz.age
```

The encrypted manifest is authoritative. Dropbox may alter the stored filename.

## Required Support Context

Before upload, the user SHALL provide one of:

- an existing GitHub issue reference;
- intent to create a new GitHub issue, plus a meaningful description and user-approved contact method until that public issue exists; or
- a meaningful problem description and contact method.

A bundle MUST NOT be uploaded with no GitHub correlation, no useful description, and no contact method. Private submission does not guarantee anonymity. Both PIN methods require a description and contact.

## GitHub Workflow and Authentication Boundary

Validate the issue number locally and construct the canonical WsprryPi issue URL. Never query GitHub for admission. After delivery, offer the existing issue or optional new issue continuation only for the selected workflow. Use the case ID for public correlation. Never include the private description, contact, PIN, receipt, or diagnostics.

GitHub requires an authenticated user or authenticated intermediary to create or comment on an issue. The application MUST explain that sign-in is required and MUST NOT contain maintainer GitHub credentials or create issues automatically. WsprryPi does not provide an anonymous issue-creation intermediary.

If the issue is created after encryption, the case ID SHALL correlate it with the bundle. The version-1 receipt is immutable and is not retroactively rewritten; it retains the issue reference known when encryption began.

## Non-GitHub Workflow

If the user cannot or chooses not to use GitHub, the application SHALL require a meaningful problem description and user-approved contact method, include both inside the encrypted bundle, use the case ID for correlation, and explain that no public issue will be created.

For either PIN choice, keep the contact and problem description in the encrypted archive. Never put a PIN in either field or a public issue.

## Controlled issue uploads

Support Inbox alone determines eligibility. The deployed policy requires explicit allowances. [ADR-027](https://github.com/lbussy/Support-Inbox/blob/main/docs/decisions/ADR-027.md) selects one automatic initial grant per valid open issue for future activation. Reopening would not renew it. Neither policy requires client discovery. Signed availability establishes neither eligibility nor PIN validity. Accepted direct storage exposure does not relax producer validation.

For every follow-up, collect a fresh PIN case even for an existing issue. Never convert an approved pair. POST to `/v1/invitations/redeem` with exactly `pin` (six ASCII digits), `case_id`, and `artifact_id`. Keep `issue_url: null` in the v1 receipt. Only Support Inbox associates the case with an issue. Both methods return only `bundle` and `receipt` links. A grant can be spent before delivery. A denial does not prove why access failed.

The controlled beta requires signed protocol 2 with the single pinned issuer. The active status response requires both `client_protocol: 2` and `direct_issue_upload: true`. Old and new UI and backend combinations reject each other’s active response. Local collection remains available.

Use **Maintenance** on a trusted LAN. The ordinary HTTP console needs no workstation certificates or browser security exceptions. HTTP does not protect this local hop. A network attacker could change the interface or consent and read downloads, including the unencrypted archive. The Pi needs outbound HTTPS and a working system trust store for delivery. Local export remains available offline.

For one-click submission, select **Encrypt and send without review**, enter the PIN if applicable, and select **Create and send**. The browser advances through the same job, policy, encryption, and submit endpoints without downloading any files. The Pi still verifies the archive, signed policy, and file pair. Keep the page open until submission starts. A recheck cannot resume automatic submission.

For manual review, create the readable candidate. Download it to inspect the contents if desired. Approve the candidate and wait for the automatic availability check. Give separate permission to encrypt. Encryption prepares the encrypted bundle and matching receipt on the Pi. Either download is optional. Check the issue number and case ID, give separate send consent, and select **Send both files** once. The Pi requests two temporary links and sends the encrypted file followed by the receipt. It checks both Dropbox content hashes. Confirmed delivery still requires maintainer review. For private support or a follow-up, obtain a six-digit invitation privately from the maintainer. Enter the PIN after giving send consent, including leading zeroes. Unchecking consent clears the PIN. HTTP exposes the PIN on the LAN. Use SSH on an untrusted network.

Closing the page does not cancel a submitted job. If the page loses contact, the Pi restarts, or the result is uncertain, retain any local copies and give the maintainer the case ID privately. Ask for reconciliation before another attempt. Do not switch to manual delivery or start a replacement case to retry an uncertain transfer. The Pi does not restore or replay an interrupted submission after restart. Existing local expiration and startup cleanup still apply.

The same-origin command is `POST /api/support-bundles/{job-id}/submit` with JSON `{"consent":true,"generation":32}`, using the generation returned by the current signed policy. A 202 response reserves one attempt. Poll the job with GET for `transfer` values `sending`, `unavailable`, `uncertain`, or `delivered`. GET never starts a transfer. The job owner blocks replacement, deletion, and expiry while sending. The backend resolves the signed policy again before issuance. The browser cannot select paths, keys, commands, or destinations. The uploader verifies the original receipt bytes, job identities, file sizes, and SHA-256 digests before requesting links. Issue uploads use the [protocol 2 request](#option-b-issue-upload-wire-contract). For a PIN job, include a string `invitation_pin` in the same-origin request. The helper redeems it once with the reviewed case and artifact IDs. Only the helper sees the two upload URLs. The encrypted file limit is 25 MiB and the receipt limit is 16 KiB.

### Option B issue upload wire contract

**Option B complete.** [WsprryPi v4.0.0-rc.2.4](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-rc.2.4) and the tagged standalone SSH package passed live verification under signed policy generation 9. The deployed [Support Inbox Worker](https://github.com/lbussy/Support-Inbox/commit/c57d2b763ea092c7c7a349fb23cf6c9d3a3f584afc1445edfd09df63cf5d7fd2) rejects the empty POST sent by earlier clients, including RC.2.3. The pre-Option B Worker rejects a nonempty body on an enabled issue. HTTP 400 stops the Pi before either file is sent. The console reports the transfer as unavailable, and SSH reports the protocol mismatch. All issue allowances are closed. Opening an allowance requires separate owner approval. Invitations remain available.

On 20 December 2026 UTC, a synthetic ARM64 Trixie guest with transmission disabled sent one bundle through the LAN console and one through the hosted SSH package for test issue #493. The allowance closed immediately after the second delivery. The empty issue map and HTTP 403 response confirmed closure. Support Inbox decrypted both pairs on the Mac. Independent byte comparisons matched both original archives, and all 136 manifest entries in each archive passed size and SHA-256 checks.

Both the LAN console and standalone SSH path use the shared Pi uploader. After signed policy verification and consent, the Pi sends the following HTTPS request to the pinned issuer. Replace `{issue}` with the existing positive decimal issue number matching `[1-9][0-9]{0,9}`. No query string is allowed.

```http
POST /v1/issues/{issue}/uploads HTTP/1.1
Host: support.wsprrypi.net
Content-Type: application/json
Content-Length: 21

{"client_protocol":2}
```

The body is exactly the 21 UTF-8 bytes shown, without a BOM, whitespace, trailing newline, or compression. Require one `application/json` media type (case-insensitive, no parameters). Bound the actual body read and verify end of input independently of the declared length. Reject empty, truncated, oversized, malformed, or differently serialized bodies, including missing, duplicate, or extra fields, strings, booleans, nulls, decimals, protocol 1, and future versions. The declaration identifies compatibility only. It neither authenticates a reporter nor authorizes an issue. No application version is sent or required by this endpoint.

Preserve existing routing, mode, origin, and signed policy checks. For requests reaching protocol validation, return HTTP 400 on any declaration or media type failure before reserving an allowance or contacting Dropbox. A valid declaration proceeds to normal issue authorization. Return 403 for closed, unauthorized, or expired issues and 429 for exhausted allowances. Neither denial issues links. Preserve per-issue limits, expiry checks, and accounting after reservation.

Only HTTP 200 with the existing JSON object containing exactly `bundle` and `receipt` as distinct validated Dropbox upload links permits transfer. Treat HTTP 400 as incompatibility in either rollout direction. Advise updating the client or contacting the maintainer and retaining both files. Never retry with an empty body, downgrade, or switch delivery paths automatically. Preserve interrupted-transfer reconciliation, local export, invitation redemption, receipt schema 1, encryption, and archive formats.

Before opening access, use synthetic fixtures and isolated provider doubles to verify both Pi paths, both mixed-version failures on an enabled fixture, all rejection cases, unchanged allowances and zero provider calls on protocol rejection, successful authorized delivery, invitations, interruption recovery, and local export.

## Standalone SSH intake

See [SSH commands and operator instructions](../support/dropbox-issuer/README.md#support-inbox-controlled-beta). The controlled package independently checks the signed policy before encryption and again before submission. The producer version embedded at build time governs compatibility. An unknown station version stays unknown in diagnostics.

## Dynamic Support Intake Configuration

The application MUST obtain its upload destination from a remotely published, cryptographically signed intake manifest. It MUST NOT treat a build-time Dropbox URL as permanently valid.

The configuration SHALL be published as exact-byte-signed files:

```text
intake.json
intake.json.sig
```

The detached signature SHALL cover the exact published bytes of `intake.json`. The application SHALL pin a public key used exclusively for intake-manifest verification.

The version-1 manifest SHALL contain exactly:

```text
schema_version
project_id
generation
published_at
expires_at
minimum_upload_version
minimum_client_protocol
issue_upload_origin, required only when active
release_url
status
user_message, nullable
bundle_encryption_key_id
```

The signing key ID is carried by the detached signature envelope together with the Ed25519 algorithm and signature. It is not duplicated inside `intake.json`.

Before every upload attempt, the application SHALL retrieve the manifest and signature and verify the exact-byte signature, project ID, supported schema, expiry, minimum application version, and active status. Only the fixed issuer may receive requests.

The application MUST fail closed for a missing, invalid, expired, incorrectly signed, wrong-project, disabled, or incompatible manifest. Retrieval failure SHALL be reported as a network or availability problem, not automatically as an upgrade requirement. Local collection, review, and saving SHOULD remain available.

## Intake Status, Rotation, and Upgrade Gating

Active policies require `minimum_client_protocol: 2`, `issue_upload_origin: "https://support.wsprrypi.net"`, and no `request_url`. Rotate by signing a higher generation. Disabled recovery uses protocol 1 and neither destination so both client generations can process it. Historical active configurations cannot re-enable redirected uploads.

The maintainer MAY raise `minimum_upload_version` when older clients must no longer upload. An older application SHALL preserve local generation and review, block upload without a bypass, show the minimum version, offer the official release location, and leave submission unavailable.

Recommended upgrade-required copy:

```text
Support bundle upload has changed

This version of WsprryPi can still create a local support bundle, but it can no longer upload one securely.

Upgrade to version <minimum-version> or later and try again.

Your local bundle has not been uploaded or deleted.
```

Recommended actions are **Download Latest Version**, **Save Local Bundle**, and **Cancel**.

Applications released before dynamic intake configuration cannot display this project-specific warning. Dynamic configuration SHOULD therefore ship in the first WsprryPi release that supports uploading.

## Manifest Publication and Expiration

The manifest and signature MAY be public; their signature provides authenticity, not secrecy. A maintainer-only tool SHOULD provide `inspect`, `rotate`, `disable`, and `renew` operations rather than requiring manual JSON or signature editing.

The tool SHOULD validate URLs, read the current generation, set timestamps and minimum version, create deterministic bytes, sign and self-verify, preview the exact change, publish only after explicit approval, and retrieve and verify the published result.

The manifest SHALL expire. An initial policy MAY use 90-day validity and a reminder 14 days before expiration. Renewal increments the generation and creates a new signature without requiring URL rotation. Expiration blocks upload but not local bundle creation.

## Dropbox Upload and Privacy Disclosure

Dropbox receives the ciphertext and a readable v1 receipt. The receipt includes filenames, which may reveal a hostname, sizes, hashes, case and artifact IDs, and the existing issue URL or null. A PIN grants one redemption. It establishes neither identity nor consent. The client reports delivery only when both provider hashes match. Keep both files pending maintainer inspection.

## Maintainer Intake and Retention

For every received artifact, the maintainer SHOULD pair it with the separately downloaded receipt; decrypt it with the project key; verify the ciphertext and readable archive sizes and hashes, project, case ID, format, and key ID; reject absolute paths, traversal, symlinks, and excessive expansion; inspect before opening individual files; correlate the support context; promote it from `Incoming` to a canonical `Processed` case; and assign retention.

Dropbox may append uploader identity to its stored filename. The processor SHALL therefore treat that name as untrusted personal metadata and SHALL NOT copy it into the canonical processing record. Canonical correlation comes from the validated receipt and encrypted manifest, not the provider filename.

Decryption or integrity failure MUST be reported and MUST NOT be treated as valid.

Recommended retention defaults are:

- uncorrelated or unusable submissions: 14 days;
- active cases: while active;
- resolved cases: 30 to 90 days unless justified otherwise;
- decrypted working copies: only as long as needed; and
- the user's local archive and receipt: under user control.

Deleting from Dropbox may not remove downloaded, synchronized, or backed-up copies. Maintainer documentation SHALL describe actual storage behavior.

## Abuse Controls

The issuer owns expiry, revocation, replay protection, rate limits, and shared quotas. Reconcile uncertain results before any replacement. A previously copied File Request bypasses issuer controls and requires separate closure verification or an owner decision.

## Failure Behavior

- Collection failure: do not upload; identify partial results and explain omissions.
- Encryption failure: retain the readable archive; do not open Dropbox or fall back to plaintext.
- Intake-manifest failure: report availability or validation failure; do not use stale or unverified routing.
- Obsolete application: retain local creation and review; block upload and offer the official upgrade.
- Dropbox failure: retain the encrypted artifact, case ID, and receipt for reconciliation; never suggest a public plaintext attachment.
- GitHub failure or refusal: continue only with sufficient description and contact information.

Operator instructions live in the separate `WsprryPi-Docs` repository. This repository retains only the normative contract and durable maintainer runbook.

## Deliberate Operational Limits

- Local deletion cannot erase Dropbox history, synchronized replicas, backups, downloaded copies, or user-held artifacts.
- Retention deletion is one explicit case at a time; there is no automatic bulk deletion or automatic active-to-resolved transition.
- GitHub authentication remains user-controlled. There is no anonymous issue proxy and no embedded GitHub or Dropbox credential.
- Provider behavior and the signed request route must be revalidated when account behavior changes or a new intake generation is published.
