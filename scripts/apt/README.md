# Isolated Raspberry Pi OS archive rehearsal

This harness accepts the frozen Phase 4 test artifacts, including local revision suffixes, disposable archive-keyring packages, and inert channel fixtures. It has no public upload step. Never promote the resulting feed, keys, or approval files. The [tracker](../../docs/development/raspberry-pi-os-apt-phase-1-results.md#phase-5-isolated-signed-repository) identifies the exact inputs and remaining release gates.

## Build and review

1. Start with an empty directory named by `OUT`. Copy independently reviewed application trios for both suites and architectures, picotool 2.3.1 for each cell, and the published RP1 2.0.2-1 and 2.0.3-1 packages into `$OUT/inputs`. Prepare `$OUT/reviewed.sha256` from the accepted manifests, using paths relative to OUT beginning with `inputs/`. Compare the source, version, architecture, provenance, and every digest before authorizing a build. Withhold approval on any difference.
2. In a network-disabled Debian container with Python 3, dpkg, GnuPG, coreutils, and diffutils, run the following from the checkout. The fixture generates approvals only for the test sequence and uses a new temporary key store. Keep the output private. The primary, routine, emergency, and restored key material share a test container, so this only simulates separation of custody.

```sh
docker run --rm --network none --tmpfs /keys:mode=0700 \
  -v "$PWD:/src:ro" -v "$OUT:/out" -w /src \
  -e GNUPGHOME=/keys -e PYTHONDONTWRITEBYTECODE=1 \
  wspr-apt-enrollment:test bash scripts/apt/disposable.sh
```

3. Inspect the JSON approvals and `vm/input/feed/snapshots/<id>/inventory.json`. The latter binds suites, components, indexes, and pool objects to the review. Stage immutable pool and by-hash objects first, then snapshot indexes and signed metadata. Before switching a local pointer run `python3 scripts/apt/select_snapshot.py ROOT POINTER ID INVENTORY_SHA256 PUBLIC_KEY PRIMARY_FINGERPRINT` with independently retained pins. Keep previous objects reachable. Verify the pointer remains unchanged after incomplete staging. Revert only to an eligible unexpired snapshot signed by a still-trusted signer. A pointer rollback must never force installed packages down.
4. Model the candidate and object endpoints with guest-only loopback HTTPS and a per-guest certificate. Test the two hops separately from any live redirect or CDN validation. The guest consumes a read-only copy of the reviewed bootstrap public key, fingerprint, and exact keyring archive digest. Production pins must arrive independently of the download server.

## Guest procedure

Use separate writable QEMU snapshots of the Phase 4 systemd fixtures for every case, with the distribution sources, empty project state, synthetic non-RP1 device tree, no device passthrough, and no RF. Prepare read-only virtio disk 2 mounted at `/input` with the above `vm/input` contents, `guest*` files, `scripts/{apt_enrollment,runtime_reconcile,route_application}.py`, the Phase 4 model, compatible data, guest modules, and station_state_probe.py. Put the verified test1 archive digest in `digest`. Boot with `systemd.unit=check.target` and export `WSPRRYPI_DISABLE_HARDWARE_ACCESS=1`. Set the check service entry to `bash /input/guest_test.sh --disposable-guest`. These scripts change packages, services, and system trust inside the guest. Never invoke them on the host.

- Add `fresh` for a direct current-snapshot install. Add `hooks` for distribution DKMS hook replay on the inactive synthetic board. Verify fresh logs with `python3 scripts/apt/audit_guest.py LOG INVENTORY INVENTORY_SHA256 SUITE CPU PROFILE`, using arm64 or armhf and core or full. After redirecting the signed metadata request, APT can fetch by-hash indexes directly from the object hostname.
- Use kernel argument `profile=full` or `profile=core` for separate provider and application updates. Add `combined` for ordinary project-only upgrade selection after stock dependency installation. Add `servicepolicy` to the combined case for interrupted source recovery, channel narrowing, package holds, solver refusal on full stations, and stopped or masked services. Add `repair` to the combined case for independent recovery after missing the signer overlap.
- Use `interrupt` instead of combined for a failed APT run after actual unpack, followed by configuration, removal, purge, and return. Use `takeover` only on the populated RC.2.2 fixtures with the independently verified RC.2.3 executable in `release`. The protected joint transaction requires unrelated dependencies to be satisfied first.
- Use `profile=trust` on a clean client for independent list directories, signature and hash failures, key succession, and retained shared enrollment. Require each expected PASS marker and successful service exit. Preserve the serial log, hop records, manifests, and snapshot IDs. Never count a QEMU exit code alone as success.

### Frozen prerelease guests

Use the same disposable systemd harness with an empty station and a fresh snapshot per case. Keep the frozen application, provider, and picotool bytes. Check the public keyring inside the bootstrap package for the approved primary, signing subkey, and a second live signing subkey before signing. If the keyring is unusable, preserve the original archive and record the replacement test bootstrap, approval, and snapshot identities separately.

Supply snapshot identifiers in `old` (lower local build with predecessor provider), `provider` (same build with current provider), `new` (frozen RC with current provider), and `untrusted` (foreign test authority), plus an exact `version-<suite>` file. Use the same signed trust chain for the first three. Include the helper scripts, station state probe, synthetic station.ini, and package inputs described above. Use `profile=core` or `profile=full` and verify the final guest success marker alongside the case markers.

- `releasecase fresh negatives hooks` tests clean trust refusals, unversioned installation, identical reinstall, package hashes, and opted-out hook replay. Use `releasecase fresh distrohooks` separately for the distribution image and header packages.
- `releasecase` installs the exact predecessor, upgrades only the provider, and then runs ordinary upgrade restricted to the project source. Add `interrupt nativefault` for unpack, configure, repair, removal, and purge checks.
- `releasecase developer` starts with the final provider so the local hold receipt stays current through developer return. A separate provider transaction after holding changes dpkg state and requires review.
- `releasecase schedulecase scheduled` uses simulated output for enabled scheduling through joint upgrade.
- `takeover seedrc migratecut` requires network access to the public script installer and published RC.2.2 and RC.2.3 binaries. Supply the independently verified RC.2.3 file as `wsprrypi-<cpu>-<suite>` (aarch64 or armv6). Stage dkms and picotool separately and include gcc-aarch64-linux-gnu on armhf before the protected takeover. The fixture replaces only newly initialized guest data before testing direct refusal and the bridge. Never use a populated operator disk.

### Additional disposable guest cases

Use separate snapshots for each kernel command line below. Include all `guest_*.sh` files in the read-only input image. Use only synthetic station data and test keys. These cases deliberately interrupt transactions or alter guest filesystems.

- Add `takeover migratecut` to the populated bridge fixture to interrupt an admitted migration before retry.
- Add `schedulecase` to the signed predecessor fixture with a sanitized legacy `/input/station.ini` containing grid EM18 and boot preference Never. Add `scheduled` for enabled scheduling and `always` for boot preference Always. Use the simulated backend only.
- Add `interrupt nativefault` to test unpack and configure failures followed by repair.
- Add `fresh workerchecks` with copies of `scripts/tests/apt_retry_test.py` and `scripts/tests/apt_reboot_test.py` in `/input`. The worker check verifies the installed module path and enrollment content before running the suites.

The separate modeled active-provider experiments in the phase tracker require their private fault harness. Do not package that harness or substitute it for hardware checks.

## Trust incident exercise

Monitor primary and signing subkey expiration before signing. Begin replacement preparation at 180 days. Distribute the successor in the current signer's authenticated keyring upgrade, check client uptake, switch signing, revoke and remove the old subkey, and test rejection. If authorization is withheld, the key is lost, or compromise is suspected, suspend publication and pointer changes. Identify affected fingerprints, snapshots, packages, and dates. Prepare an independently authenticated advisory with the affected versions, quarantine instructions, replacement fingerprint, verified repair archive digest, and recovery checks. Revoke offline using protected recovery material. Do not trust a suspect feed to repair itself.

On a missed overlap, authenticate the replacement keyring package on independent media before installing it. Refresh against the successor, verify the emergency path and prior signer refusal, and compare station records, channel choices, and installed versions. Resume only after independent review. An independently delivered keyring cannot repair a host already compromised by a malicious package. Keep that host isolated for separate recovery. No production advisory, key operation, or publication is performed here.
