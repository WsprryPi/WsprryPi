# APT archive signing and recovery

Maintainer procedure for the shared WsprryPi archive. Keep the public export, the authenticated bootstrap, and the [distribution decisions](station-packaging.md#distribution-and-trust) together under review. The [private rehearsal](../../scripts/apt/README.md) uses disposable trust. Never use its credentials or test metadata for public enrollment.

## Trust and custody

| Role | Approved fingerprint | Use |
| --- | --- | --- |
| Certification primary | `4AF5999703D84086E3881119F1FC18BB1890DC46` | Offline certification and revocation |
| Routine | `02F24037ECC775EC99755A4CEB6D6A4B63063E32` | YubiKey 5C Nano |
| Reserve | `B79AACD948BD04B07DAFCA571A068FAD97F3FD53` | Separately stored YubiKey 5C NFC |

Keep the working primary offline. Require touch for both signing slots. Protect distinct user and administrator PINs with independent recovery. Never place secrets, revocation certificates, hardware serials, or unredacted card output in logs, tickets, Git, or CI. Keep a protected succession record with the designated custodian, authority to suspend and resume publication, access instructions, and a separate way to recover passphrases. Check it at each rehearsal and personnel change.

## Automatic checks

Run `python3 -B scripts/apt/check_expiry.py` from the repository root before every signing session. It reads only the digest-pinned public export in a temporary GnuPG home. Check all three UTC timestamps against the authorized keyring and use the earlier deadline if another deployed keyring expires sooner. This is a source check. It cannot detect an obsolete live endpoint or a lost token.

| Exit | Meaning | Action |
| --- | --- | --- |
| 0 | All three keys have more than 180 days left | Continue independent release review. |
| 1 | At least one key has 180 days or less left | Begin renewal immediately. Keep the alert open until the updated public export passes. A valid signer may still authenticate an approved transition. |
| 2 or any unexpected failure | Invalid authority, missing key, expired key, altered bytes, or failed inspection | Stop routine publication and investigate. Use the recovery process if trust is affected. |

The [read-only workflow](../../.github/workflows/apt-key-expiry.yml) runs daily at 07:23 UTC on the default branch, on relevant pushes, and by manual dispatch. After approved integration, enable failure notifications for the responsible maintainer, verify a scheduled run and notification delivery with a controlled test, and record the run URL. Keep independent calendar reminders ahead of each printed deadline. Check monthly for missed runs and after branch changes. GitHub can [disable inactive schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule). A missing run is a monitoring gap. Run the local check and restore scheduling.

## Monitor repository metadata

New Bookworm and Trixie Release files expire 180 days after their UTC Date. This lifetime is independent of the key renewal window. Run `python3 -B scripts/apt/metadata_expiry.py` from the repository root to verify the live InRelease files through `https://apt.wsprrypi.net` against the pinned archive keyring. The daily and manually dispatched workflow runs check both suites. Push runs exercise the offline tests only for metadata.

The monitor reports the most urgent inclusive threshold per suite on every run. At 30 days schedule signing, at 14 days prioritize renewal, and at 7 days treat renewal as urgent. Exit 0 means both suites have more than 30 days left. Exit 1 produces a warning and fails the job for notification. Exit 2 indicates an expired, unavailable, or invalid release and requires investigation. Check both suites even when one fails. Confirm Actions failure notifications and monitor missed schedules independently.

Follow the [distribution procedure](../../scripts/apt/README.md#offline-distribution-preparation) to prepare, review, sign, and deploy fresh metadata under separate authorization. Preserve unchanged immutable assets and retained indexes. Verify the live deadlines after deployment. Never extend an old signature or disable client expiry checks.

## Sign an approved Release file

1. Verify release authority, suite, channel, source revisions, package SHA-256 inventory, index hashes, by-hash objects, Date, Valid-Until, and rollback snapshot. Compare the production primary through independent GitHub and documentation channels. Stop on differences. Keep the offline image unmounted and the backup signer stored separately.
2. On the maintainer Mac use the everyday public keyring. Run the expiry check, then inspect `gpg --card-status` locally. Verify the selected signing fingerprint, `Sign=on`, and a hardware reference for that subkey. The primary secret must be unavailable. Stop if GnuPG requests a private software key passphrase or the wrong device. Never cycle through PIN guesses.
3. For each suite set `DIST` to an absolute, private staging directory containing the approved unsigned `Release`. The example creates a new local file only. Use the reserve fingerprint only after authorized failover. Review the PIN prompt and touch the intended token. Keep existing published files untouched. This routine example stops on any alert. For an approved renewal only, review exit 1 and use the remaining instructions with a still-valid signer. Never bypass exit 2.

```bash
(
  set -euo pipefail
  python3 -B scripts/apt/check_expiry.py
  unset GNUPGHOME
  export GPG_TTY="$(tty)"
  signer=02F24037ECC775EC99755A4CEB6D6A4B63063E32
  ring="$PWD/scripts/apt/wsprrypi-archive-keyring.gpg"
  cd "${DIST:?Set DIST to the reviewed suite directory}"
  test -s Release
  test ! -e InRelease && test ! -L InRelease || exit 2
  gpg --local-user "$signer"'!' --digest-algo SHA256 --output InRelease --clearsign Release
  verify=$(mktemp -d)
  gpg --no-options --homedir "$verify" --batch --no-autostart --no-default-keyring \
      --keyring "$ring" --status-fd 3 --output "$verify/content" --decrypt InRelease 3>"$verify/status"
  grep -F "[GNUPG:] VALIDSIG $signer " "$verify/status"
  cmp Release "$verify/content"
)
```

4. Require a valid signature by the exact authorized subkey and compare the verified content with the reviewed Release. Quarantine failures. Separately authorize any upload. Check immutable downloads, signatures, expiry, and client package selections before and after switching the public pointer. Retain the previous valid snapshot. On failure stop the switch or restore only a still-trusted, unexpired snapshot. Never roll back to compromised trust.

## Renew or replace

- For ordinary renewal, verify both backups first. Disconnect networking and work in an isolated encrypted GnuPG home with the matching certification secret. Inspect full fingerprints. Use `gpg --quick-set-expire PRIMARY_FINGERPRINT 2y SUBKEY_FINGERPRINT` for one signing key at a time, or `gpg --quick-set-expire PRIMARY_FINGERPRINT 10y` for the primary. Substitute verified full fingerprints. Maintain staggered dates, check the effective primary lifetime, and never extend a compromised key.
- For replacement, certify a new distinct signing subkey offline. Back it up and verify recovery before transferring from a working copy. Select only the intended subkey in the GnuPG editor, check the marked fingerprint before `keytocard`, and stop at unexpected overwrite prompts. Set signing touch **after** transfer. Verify the card fingerprint, PIN, touch, and a fresh detached signature from a public-only home. Preserve unrelated token applications.
- Export the reviewed public certificate with `gpg --export-options export-minimal --export PRIMARY_FINGERPRINT`. Review the complete signer set, update expiry roles for any overlap, bump the keyring package revision, independently reproduce and pin both hashes, and update the authenticated bootstrap and recovery records. Validate the installed payload, rotation, and both signer paths on isolated clients. Distribute the new keyring under a still-trusted signature, confirm client uptake, then switch. Retire replaced signers only after overlap, revoke offline, distribute retirement, and demonstrate old signer rejection. Refresh reminders and independently verify both new recovery copies.

## Recovery rehearsal

1. After key changes and before relying on a backup, export the full primary and both software subkeys from the protected offline master, plus the public export, fingerprints, protected revocation certificate, and succession instructions. A card stub cannot replace a secret backup. Encrypt locally before storing separate copies in OneDrive Personal Vault and a Dashlane Secure Note attachment. Keep the archive passphrase independently accessible outside both accounts. Preserve prior verified backups until replacements pass.
2. Retrieve each copy independently and compare its SHA-256 against a protected independent record. Offline with tokens removed, create a different empty GnuPG home with mode 0700 on encrypted storage for each restore. Confirm `gpgconf --list-dirs homedir` before importing. Inspect archive members before extraction. Import only the secret export. Never import the revocation certificate as part of a rehearsal.
3. Check `gpg --list-secret-keys --with-subkey-fingerprint` for the primary and both full subkeys without missing or card-only markers. Match all fingerprints independently. Sign harmless test data with each exact subkey using the trailing exclamation mark, then verify both against the approved public export. Check rejection after changing the data. Never sign production metadata from the restored software copies.
4. Stop agents in each temporary home, remove only the identified temporary restore material, and unmount encrypted storage before reconnecting. Record dates, public identities, hashes, and outcomes only. Investigate failures before replacing or deleting any known-good backup.

## Loss, compromise, and missed upgrades

Suspend publication and pointer changes immediately. Identify affected keys, revisions, snapshots, and exposure dates. Alert operators through independently authenticated channels. Revoke a lost or suspect subkey offline using the certification primary. For primary compromise, retire the entire hierarchy, including the reserve, and establish a new independently verified trust anchor. Never use a suspect feed as its own recovery authority.

For a single signer incident, independently verify the unaffected signer and its PIN and touch behavior. Use it only under explicit recovery approval. Replace the affected signer, disseminate the revocation and replacement through verified channels, and test rejection of old signatures. If both signing paths are unavailable, recover offline and re-establish independent bootstrap trust first.

For clients that missed overlap or expired trust, independently authenticate the replacement primary, signed advisory, full keyring package digest, and revision before local installation. Preserve station settings, enrollment, product channels, and holds. Refresh APT with repository-scoped Signed-By and normal freshness checks, verify expected origin and revisions, and compare station state. Never disable authentication, use global trust, or reset enrollment to bypass a mismatch. Isolate potentially compromised hosts for separate recovery. Resume publication only after independent review and successful clean-client checks.
