# Direct support uploads from a Pi

A maintainer can post one command in a WsprryPi issue. The operator runs it from an interactive SSH terminal on each affected Pi. The command checks the downloaded program against the SHA-256 printed in the issue and runs the collector with sudo so it can read installation logs and private configuration metadata. WsprryPi can be stopped, missing, or partially installed. Each run gets a fresh case ID. The Pi retains its readable archive in a private directory under `/var/tmp`.

## Support Inbox controlled beta

The deployed Worker and both RC.2.4 upload paths passed joint verification. All issue allowances are closed. Opening one requires separate owner approval. Use invitations for current submissions. Deployment instructions elsewhere in this guide apply to the original issuer.

The Maintenance console and standalone SSH client declare protocol 2 when requesting links for a GitHub issue. Earlier SSH commands pin an older package. Obtain a fresh command from the maintainer after issue access opens. If the issuer rejects the [protocol declaration](../../docs/support-bundle-private-intake.md#option-b-issue-upload-wire-contract), keep both files and contact the maintainer. Neither client retries with an empty request. Invitation redemption is unchanged.

From this directory on the maintainer Mac, build a local example for issue 123 with a deliberately invalid download host.

```sh
python3 build.py https://packages.invalid --invitation --support-inbox --output-dir "$(mktemp -d /private/tmp/wsprrypi-invite.XXXXXXXX)"
python3 build.py https://packages.invalid 123 --support-inbox --output-dir "$(mktemp -d /private/tmp/wsprrypi-package.XXXXXXXX)"
```

For offline prerelease checks, add `--release-version 4.0.0-rc.2.4` to both builds. This uses the executable build's SemVer rules and appends the source commit. The complete producer version must fit the signed policy validator's 128-character limit. The Support Inbox hostname requires `--support-inbox` even when it also hosts the package. Run `python3 support/dropbox-issuer/package_offline_test.py --release-version 4.0.0-rc.2.4` from the repository root inside a disposable Debian container with networking disabled. Rebuild from the clean release tag without the override before distribution.

The printed command pins the package digest. The package host is independent of the fixed upload issuer at `https://support.wsprrypi.net`. Before distributing a command in a separately authorized rollout, verify the published bytes with `--verify-hosted` on the actual HTTPS package host. Confirm the issue allowance and expiry. For browsers, coordinate the [signed opt-in](../../docs/support-bundle-private-intake.md#controlled-issue-uploads) with the matching Pi backend and UI. The LAN browser contacts its Pi only. Both Pi clients use HTTPS without an Origin header. No new browser origin registration is required. An absent Origin does not authenticate a reporter.

The package includes the same `scripts/support_upload.py` used by the browser backend. It has no dependency on the installed helper or a running service. Rebuild and verify the package whenever the module changes. Keep existing pinned downloads intact.

Review the local archive before approving delivery. The issuer receives the issue number and returns two private links. The client sends the encrypted archive and v1 receipt directly to Dropbox. Never share links or receipt contents in an issue. A confirmed transfer still needs maintainer inspection. If either upload is uncertain, retain both local files, report the case ID privately, and have the maintainer reconcile the pair before any retry. Use local export during outages.

Without an issue, use the separate **invitation** command supplied privately. Enter a description and follow-up contact, inspect the readable archive, approve encryption, and keep the saved pair. Confirm sending separately. Enter all six digits at the non-echoing prompt. An empty answer cancels. Keep the PIN out of shell commands, diagnostic text, and GitHub. Use the case ID for private follow-up.

The controlled package requires Python 3, OpenSSL 3, and age. If age is missing, the temporary download requires an authenticated HTTPS distribution source without redirects. The temporary download runs as `_apt` in separate scratch space. The client verifies the downloaded size and SHA-256 against APT metadata before extracting a private copy. Missing download privileges or a verification failure stops the operation and leaves the readable archive private. The package checks signed policy before encryption and again before transfer. It stores only generation and digest for rollback protection in `/var/lib/wsprrypi-support-ssh`, independently of station state. A changed policy stops the attempt. Retain the local files and consult the maintainer.

Invitation storage uses an `anonymous-<uuid>` stem with the same suffixes. For issue storage expect matching `<issue>-<uuid>.tar.gz.age` and `<issue>-<uuid>.receipt.json` names under App Folder API path `/Incoming/`. Keep qualification files separate under `/_Qualification/Incoming/`. Inspect both files using the existing maintainer procedure. Client size checks and issue quotas cannot enforce stored bytes against a modified client. Keep public intake disabled.

## Send a support command for a GitHub issue

Use this procedure with the deployed Worker whenever a reporter needs to send diagnostics. On the maintainer Mac, open Terminal and substitute the reporter’s actual WsprryPi issue number for the example number.

```bash
cd ~/GitHub/WsprryPi/support/dropbox-issuer
ISSUE=1234
ORIGIN=https://wsprrypi-support.lee-7e8.workers.dev
```

1. Open [wrangler.jsonc](wrangler.jsonc). Inside `vars.OPEN_ISSUES`, add an entry for the same issue number alongside any existing entries. For example, `"1234": { "limit": 4, "expires": "YYYY-MM-DDT23:59:59Z" }` allows four attempts. Replace the date with a future UTC date and separate entries with commas. Omitting `destination` selects the shared Dropbox intake folder. Each attempt uses one allowance for a bundle and receipt pair.
2. Run the following in the same Terminal window. It builds the download, deploys the allowance, verifies the publicly hosted bytes, and prints the reporter’s command. On a fresh checkout, run `npm ci` first. If Wrangler asks you to sign in, run `npx wrangler login`.

```bash
python3 build.py "$ORIGIN" "$ISSUE" >/dev/null &&
  npx wrangler deploy &&
  python3 build.py "$ORIGIN" "$ISSUE" --verify-hosted
```

3. Copy the complete final line beginning with `bash -c` into a code block in the GitHub issue. Suggested reply follows.

> Please run the command below in an SSH terminal on each affected Pi. It collects diagnostics locally and asks before uploading the encrypted bundle. When it finishes, reply here with the case ID from each Pi and which Pi it belongs to. No reinstall is needed.

4. In Dropbox, open `Support Bundle Intake/WsprryPi/Incoming`. Match the reported case ID in the receipt to the encrypted file with the same filename prefix, then follow the [inspection procedure](../../docs/support-bundle-maintainer-runbook.md#receiving-and-inspecting-a-bundle). To close the issue allowance early, remove just that issue from `OPEN_ISSUES` and run `npx wrangler deploy`. Previously issued links can remain usable for up to 30 minutes.

## Set up Dropbox once

1. Sign in to the Dropbox account that should receive the bundles. In the [Dropbox App Console](https://www.dropbox.com/developers/apps), choose **Create app**, **Scoped access**, and **Full Dropbox**. Give it a unique name.
2. Under **Permissions**, enable **files.content.write** and submit the change. Keep the app key and app secret available from **Settings**. The maintainer authorizes this app once. Operators need only SSH, sudo, and outbound HTTPS.
3. Use the existing `Support Bundle Intake/WsprryPi/Incoming` folder in the project Dropbox account. New SSH issue allowances use the web File Request folder by default. Full Dropbox access lets the credential write elsewhere in the account within its OAuth scope. The issuer fixes the destination on the server.

## Switch an existing App Folder deployment

Create a new scoped Full Dropbox app, enable `files.content.write`, then run `python3 authorize.py` from this directory against the existing Worker. The helper provisions secrets prefixed with `INTAKE_DROPBOX_` so the live App Folder Worker continues using its original credentials during setup. Run `npm test`, deploy with `npx wrangler deploy`, and verify a synthetic upload and receipt in the shared intake folder. To switch an existing issue to the shared folder, remove its `destination` override and redeploy. Keep its issue number, limit, and expiration to preserve the posted command and allowance. Previous uploads and already-issued temporary links keep their original destinations.

## Deploy the Worker

Use a Cloudflare account with Workers and SQLite-backed Durable Objects enabled, Node.js 22.12 or newer, npm, and Python 3 on the maintainer computer. A workers.dev address is sufficient. Choose the account's workers.dev subdomain in **Workers & Pages**. The default Worker name is `wsprrypi-support`. Change `name` in `wrangler.jsonc` before deployment if necessary.

From the repository root, run the following, substituting your actual Worker origin. The build packages the repository collector and public encryption key with the Python client. The printed command pins the exact package digest.

```bash
cd support/dropbox-issuer
npm ci
npx wrangler login
ORIGIN=https://wsprrypi-support.YOUR-SUBDOMAIN.workers.dev
python3 build.py "$ORIGIN" 490
npm test
npx wrangler deploy
python3 authorize.py
```

The settings in `OPEN_ISSUES` determine which uploads are open. Compare the URL Wrangler prints with `ORIGIN`. If they differ, set `ORIGIN` to the deployed URL and run the build command again. The authorization helper prints a Dropbox approval URL, accepts the single-use code in the terminal, and writes the refresh token and app credentials to Wrangler secrets through standard input. Keep the Dropbox credentials and bundle decryption identity private. The Worker needs only the Dropbox credentials. [Dropbox OAuth](https://developers.dropbox.com/oauth-guide) · [Worker secrets](https://developers.cloudflare.com/workers/configuration/secrets/) · [Durable Objects setup](https://developers.cloudflare.com/durable-objects/get-started/)

## What the operator sees

The script collects the installer log when available, the cgroup v2 controller list when present, and the generation-1 UDP sender and collector flags when readable. Missing data is expected on some systems. The collection metadata uses `0.0.0-unknown` for the application version because installation may have failed. Binary and runtime findings from the collector are recorded separately.

The terminal shows the archive path, size, case ID, privacy categories, and collection warnings. A second SSH session can inspect the archive before approval. Declining retains the archive locally. After confirmation, the client uses the distribution's `age` executable. If it is missing, the client downloads and extracts the distribution package temporarily using the Pi's configured APT sources and indexes. This requires an available age package for that OS. The client sends the encrypted archive and its separate receipt directly to Dropbox over HTTPS. The receipt includes the readable archive filename, which contains the hostname. Only the case ID belongs in the public issue.

The Worker chooses both destination names under a random common prefix. The Dropbox API issues single-use links. The client checks each returned Dropbox content hash and reports success only after both match. If only one file arrives, keep it pending and use the complete matching pair from a successful retry. Retry at the prompt to reuse the same encrypted bytes and receipt. Pair reservations, including failed or abandoned attempts, count toward the limits. Stop after a quota error and contact the maintainer. [Dropbox upload links](https://docs.dropboxapi.com/dropbox-api/api-reference/user-endpoints/files/get-temporary-upload-link) · [Maintainer inspection procedure](../../docs/support-bundle-maintainer-runbook.md#receiving-and-inspecting-a-bundle)

## Operating limits

The issue number is public. Anyone can consume an open issue's allowance. A single Durable Object atomically limits both per-issue and global issuance. The client limits readable archives to 64 MiB. Dropbox receives file bodies directly, so client size checks do not impose a server-side storage quota on other callers. Keep issue windows short and review the Dropbox intake folder and Cloudflare usage. Treat each incoming pair as untrusted pending inspection.

The public endpoint serves the checksummed Pi package and issues links only for open issues. Keep old package downloads available as long as their issue commands are in use. Rebuild, deploy, and post a fresh command when the collector or recipient changes. Closing the Worker route and closing the browser intake are separate operations. To suspend all intake, close both.

## Local validation

Run `npm test` in this directory for Worker integration coverage using a real local Durable Object with mocked Dropbox responses. Run `python3 client_test.py` **inside a disposable Debian container** with Python, Perl, age, age-keygen, and the standard collector utilities. This test collects the container's diagnostics, uses a temporary encryption identity and loopback HTTP fixture, exercises partial delivery and cancellation, and runs the maintainer inspector. Production Dropbox traffic uses HTTPS. Run the repository collector regression suite with `bash scripts/tests/collect-support-bundle_test.sh` on Debian. A Worker deployment dry run is available with `npx wrangler deploy --dry-run` after building the Pi download.

### Missing age regression

Use fresh disposable Debian containers with `--network none`, a writable copy of the candidate with readable Git metadata, and no station mounts. The fixture changes only disposable container paths, including the age executable and APT test source. Populate an empty scratch mount at `/fixture` with the architecture-matched distribution binaries `age` and `age-keygen`. Run `python3 support/dropbox-issuer/age_offline_test.py prepare` once with GnuPG, dpkg-dev, and Python. The signing key stays in that container. Mount the resulting folder read-only at `/fixture` in each new test container and run `python3 support/dropbox-issuer/age_offline_test.py` as root. The test serves a signed repository on loopback with ephemeral TLS trust, exercises rejection and evidence retention, and runs both package commands across four installation states. The test checks the effective user of APT and its HTTPS helper, verifies that the download account cannot access the private diagnostic directories, and rejects package replacement or symlink substitution before extraction.
