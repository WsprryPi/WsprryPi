# Direct support uploads from a Pi

A maintainer can post one command in a WsprryPi issue. The operator runs it from an interactive SSH terminal on the affected Pi for this case. The command checks the downloaded program against the SHA-256 printed in the issue and runs the collector with sudo so it can read installation logs and private configuration metadata. WsprryPi can be stopped, missing, or partially installed. Each run gets a fresh case ID. The Pi retains its readable archive in a private directory under `/var/tmp`.

## Support Inbox controlled beta

Use [Support Inbox](https://github.com/lbussy/Support-Inbox) exclusively. The earlier issuer, its deployment configuration, and its authorization tooling are historical compatibility fixtures. Do not deploy them, create Dropbox credentials, or restore File Request routing.

## Send a support command for a GitHub issue

Use the [published SSH commands](https://wsprry-pi.readthedocs.io/en/devel/User_Interface/Maintenance/support_bundle.html#command-line-alternative). Use the issue number only for an eligible initial submission. Support Inbox controls eligibility. For private support or any follow-up, start a new collection with `--invitation` alone even if an issue exists. The invitation receipt has a null issue URL. Support Inbox handles correlation using the new case ID.

## Build and verify

From this directory on the maintainer Mac, build a local example for issue 123 with a deliberately invalid download host.

```sh
python3 build.py https://packages.invalid --invitation --support-inbox --output-dir "$(mktemp -d /private/tmp/wsprrypi-invite.XXXXXXXX)"
python3 build.py https://packages.invalid 123 --support-inbox --output-dir "$(mktemp -d /private/tmp/wsprrypi-package.XXXXXXXX)"
```

For offline prerelease checks, set `RELEASE_VERSION` to the same candidate SemVer in the Mac shell and the disposable Debian container. Omit the leading `v` and the commit suffix. Add `--release-version "${RELEASE_VERSION:?}"` to both builds. This uses the executable build's SemVer rules and appends the source commit. The complete producer version must fit the signed policy validator's 128-character limit. The Support Inbox hostname requires `--support-inbox` even when it also hosts the package. Run `python3 support/dropbox-issuer/package_offline_test.py --release-version "${RELEASE_VERSION:?}"` from the repository root inside a disposable Debian container with networking disabled. Rebuild from the clean, verified source commit without the override before distribution.

The printed command pins the package digest. The package host is independent of the fixed upload issuer at `https://support.wsprrypi.net`. Before distributing a command in a separately authorized rollout, verify the published bytes with `--verify-hosted` on the actual HTTPS package host. A verified download does not confirm eligibility. For browsers, coordinate the [signed opt-in](../../docs/support-bundle-private-intake.md#controlled-issue-uploads) with the matching Pi backend and UI. The LAN browser contacts its Pi only. Both Pi clients use HTTPS without an Origin header. No new browser origin registration is required. An absent Origin does not authenticate a reporter.

The package includes the same `scripts/support_upload.py` used by the browser backend. It has no dependency on the installed helper or a running service. Rebuild and verify the package whenever the module changes. Keep existing pinned downloads intact.

Review the local archive before approving delivery. For issue submissions, the issuer receives the issue number and returns two private links. The client sends the encrypted archive and v1 receipt directly to Dropbox. Never share links or receipt contents in an issue. A confirmed transfer still needs maintainer inspection. If either upload is uncertain, retain both local files, report the case ID privately, and have the maintainer reconcile the pair before any retry. Use local export during outages.

For either PIN workflow, use the published invitation command. Enter a description and follow-up contact, inspect the readable archive, approve encryption, and keep the saved pair. Confirm sending separately. Enter all six digits at the non-echoing prompt. An empty answer cancels. Keep the PIN out of shell commands, diagnostic text, and GitHub. Use the case ID for private follow-up.

The controlled package requires Python 3, OpenSSL 3, and age. If age is missing, the temporary download requires an authenticated HTTPS distribution source without redirects. The temporary download runs as `_apt` in separate scratch space. The client verifies the downloaded size and SHA-256 against APT metadata before extracting a private copy. Missing download privileges or a verification failure stops the operation and leaves the readable archive private. The package checks signed policy before encryption and again before transfer. It stores only generation and digest for rollback protection in `/var/lib/wsprrypi-support-ssh`, independently of station state. A changed policy stops the attempt. Retain the local files and consult the maintainer.

Invitation storage uses an `anonymous-<uuid>` stem with the same suffixes. For issue storage expect matching `<issue>-<uuid>.tar.gz.age` and `<issue>-<uuid>.receipt.json` names under App Folder API path `/Incoming/`. Keep qualification files separate under `/_Qualification/Incoming/`. Inspect both files using the existing maintainer procedure. Client size checks and issue quotas cannot enforce stored bytes against a modified client. Preserve the service policy and all local validation.

## Local validation

Run `npm test` in this directory for historical Worker integration coverage using a real local Durable Object with mocked Dropbox responses. Run `python3 client_test.py` **inside a disposable Debian container** with Python, Perl, age, age-keygen, and the standard collector utilities. This test collects the container's diagnostics, uses a temporary encryption identity and loopback HTTP fixture, exercises partial delivery and cancellation, and runs the maintainer inspector. Production Dropbox traffic uses HTTPS. Run the repository collector regression suite with `bash scripts/tests/collect-support-bundle_test.sh` on Debian.

### Missing age regression

Use fresh disposable Debian containers with `--network none`, a writable copy of the candidate with readable Git metadata, and no station mounts. The fixture changes only disposable container paths, including the age executable and APT test source. Populate an empty scratch mount at `/fixture` with the architecture-matched distribution binaries `age` and `age-keygen`. Run `python3 support/dropbox-issuer/age_offline_test.py prepare` once with GnuPG, dpkg-dev, and Python. The signing key stays in that container. Mount the resulting folder read-only at `/fixture` in each new test container and run `python3 support/dropbox-issuer/age_offline_test.py` as root. The test serves a signed repository on loopback with ephemeral TLS trust, exercises rejection and evidence retention, and runs both package commands across four installation states. The test checks the effective user of APT and its HTTPS helper, verifies that the download account cannot access the private diagnostic directories, and rejects package replacement or symlink substitution before extraction.
