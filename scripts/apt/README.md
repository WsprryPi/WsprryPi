# Isolated Raspberry Pi OS archive rehearsal

## RC.2.7 bootstrap qualification

This is an engineering procedure for the unpublished installer. Running the station bootstrap enrolls fresh or eligible script stations in testing and converts eligible script installations to APT. Settings are retained and services may restart. Existing APT installations keep their subscriptions and use normal APT updates. Keep operator instructions unchanged until cutover.

The installer authenticates `station_bootstrap.py` by SHA-256. Its streamed form uses the devel copy. The local form uses the adjacent file. Both validate the enrollment worker, migration helpers, public export, reviewed revision 7 manifest, RP1 first-install helper, and archive keyring against pinned inputs. After reviewing a dispatcher change, update the installer digest and run `python3 -B scripts/tests/station_bootstrap_test.py`. Exercise shell dispatch from the repository root with `docker run --rm --network none -v "$PWD/scripts:/src:ro" wspr-apt-enrollment:test bash /src/tests/station_dispatch_test.sh`. The disposable test uses a substitute builder and local download fixture.

For qualification, `--no-web` and `--no-rp1` select initial preferences. `--repository-only` stops before station installation and refuses a script takeover. Use the historical RC.2.3 bridge for RC.2.2 before conversion. On a local checkout `--binary-source build` delegates to `build_station_debs.py` under the invoking sudo user, writes to `~/wsprrypi-packages`, and stops after packaging. `--debug` selects the developer debug build. Explicit developer installation, holds, and return stay with the enrolled developer commands. Do not use a development download as a build fallback.

## Production bootstrap inputs

Run `python3 -B scripts/apt/check_expiry.py` before signing. Follow the [maintainer signing and recovery procedure](../../docs/development/apt-signing-recovery.md) for alerts, hardware signing, renewal, and recovery.

Build separately from disposable fixtures with `python3 -B scripts/apt/build_keyring.py OUTPUT_DIRECTORY` in Debian with dpkg-deb. The directory must exist and the output must be new. Version 1 contains only the reviewed binary public export. The builder refuses changed input or output hashes.

Preserve `apt/wsprrypi-archive-keyring.gpg` relative to `apt_enrollment.py` in the authenticated bootstrap bundle. Enrollment at `https://apt.wsprrypi.net` takes `--archive-keyring PATH` and uses built-in pins. Validate the bootstrap independently before execution. Run `bash scripts/apt/keyring_test.sh` only inside a fresh offline Debian arm64 or armhf Docker container with Python, dpkg, and GnuPG. The test modifies container enrollment and package state.

## Limited prerelease distribution

For a new distribution tag, `distribution.py` requires the [frozen RC.2.7 revision 7 manifest](rc27-r7.sha256) from `b81628d891708693c45840319c8995cccbd53ac4` with RP1 `2.0.6-1`. Only the existing immutable tag `apt-20261222.1` uses the [revision 3 manifest](rc27-r3.sha256) from `3b75fe13c057906248e3f91e1c12764d0e88873e` for historical verification and metadata refresh. Do not repoint or overwrite that release. The publication tool never signs, uploads, commits, or changes service settings.

Use one offline Debian environment throughout so dpkg and gzip render identical metadata. Use a private working directory outside Git. Populate `/inputs` with exactly the corresponding 13 payloads and the pinned production keyring package version 1. Compare the pinned manifest against independently retained qualification evidence. Requalify replacement inputs. Never use a disposable feed as the publication source. The offline regression below expects revision 7 inputs.

1. Choose an unused immutable distribution tag for a new package set. For a metadata-only refresh, reuse the existing tag only after independently verifying all published assets against the unchanged inventory. Skip release creation and upload in step 3, and repeat the independent download checks. Run `python3 -B scripts/apt/distribution.py prepare /inputs TAG /out/STAGE` with a new directory name. Review `review.json`, both 180-day Release files, and all package names and hashes. Retain the printed review SHA-256 separately. A preview is not publication approval.
2. Run `python3 -B scripts/apt/distribution.py verify /out/STAGE DIGEST` before signing. Obtain separate approval. Follow the [Mac signing procedure](../../docs/development/apt-signing-recovery.md) on isolated copies of each `unsigned/dists/SUITE/Release`. Place only the resulting InRelease files under `signed/dists/SUITE/` in the stage. Leave the unsigned tree intact. Regenerate and review stale metadata before signing. Schedule refresh well before expiry.
3. Under separate publication authority, verify the repository identity and prior state. Attach exactly the files from `assets/` to the immutable WsprryPi/apt release named TAG. Check the draft before publication. GitHub stores the eight station assets with `.rc.` in place of `~rc.` and leaves the other six filenames unchanged. Preserve every plus sign. Reject other changes, collisions, and digest differences. Retain older releases. Independently download every asset into a separate empty directory through the intended package route. Request the original signed paths and save the responses under the exact GitHub asset names, without query parameters. Record the actual redirect chain and tag. Private draft downloads can verify the mapping offline but cannot satisfy the live check. Offline byte comparison alone cannot establish network provenance.
4. Run `python3 -B scripts/apt/distribution.py assemble /out/STAGE DIGEST /downloads /out/PAGES --first` only for an empty archive. For updates replace `--first` with `--previous /previous/docs --previous-digest PREVIOUS_SHA256` using the retained Pages digest. Use `--role emergency` only for authorized reserve signing. Archive the new Pages digest independently. The output includes current indexes, signed InRelease files, retained by-hash indexes, and .nojekyll. Reject partial outputs after any error.
5. Only with deployment approval, copy the resulting contents into the distribution checkout’s `docs/` on main. Review the complete file list against the generated output. Keep all other stage files outside Git. Verify live Pages and proxied APT downloads before enrollment. On interruption leave existing metadata in place. For rollback reassemble a still-trusted unexpired prior stage against the current Pages tree to preserve cached indexes. For an initial failure keep enrollment closed.

### Offline distribution regression

Run on Debian with GnuPG, dpkg, OpenSSL, APT, and Python. Mount the exact input directory read-only. The test creates only ephemeral signing and TLS keys, uses loopback HTTPS, and checks stable exclusion and testing/development downloads. No station packages are installed.

```sh
docker run --rm --network none --tmpfs /keys:mode=0700 \
  -e GNUPGHOME=/keys -e PYTHONDONTWRITEBYTECODE=1 \
  -v "$PWD:/src:ro" -v "$INPUTS:/inputs:ro" -w /src \
  wspr-apt-enrollment:test python3 scripts/apt/distribution_test.py -v
```

## Disposable qualification

This harness accepts the frozen Phase 4 test artifacts, including local revision suffixes, disposable archive-keyring packages, and inert channel fixtures. It has no public upload step. Never promote the resulting feed, keys, or approval files. The [tracker](../../docs/development/raspberry-pi-os-apt-phase-1-results.md#phase-5-isolated-signed-repository) identifies the exact inputs and remaining release gates.

## Release paths

Each approval must include a top-level `release_tag` alongside `authorized`, `primary`, `signer`, and `packages`. Use a distinct WsprryPi/apt release tag such as `apt-20261222.1` for each complete package set. The tag starts with `apt-` and digits, optionally followed by dot- or hyphen-separated lowercase alphanumeric segments. Maximum length is 100 characters. The suffix `.lock` is forbidden. Duplicate JSON keys and missing tags are rejected.

The signed indexes and inventory identify each file as `pool/<release-tag>/<filename>.deb`. Preserve the exact filename including `+` and `~` in the signed index. Apply the [RC redirect before the general pool rule](../../docs/development/raspberry-pi-os-apt-plan.md#hosting-and-support-boundaries). Verify literal and percent-encoded requests, including `%7e` and `%2b`. The current production mapping supports a single `~rc.` marker. Requalify other tilde formats before adding them. Keep the private `release-sets/` and `package-digests/` records with the staging root across builds. They prevent adding or dropping assets under a reused tag and changing bytes for a previously staged package filename. Reuse the same tag for metadata renewal only with an identical package set. Keep previous tagged paths available for cached indexes and rollback. Never upload private staging records.

## Build and review

1. Start with an empty directory named by `OUT`. Copy independently reviewed application trios for both suites and architectures, picotool 2.3.1 for each cell, and the published RP1 2.0.5-1 and 2.0.6-1 packages into `$OUT/inputs`. Prepare `$OUT/reviewed.sha256` from the accepted manifests, using paths relative to OUT beginning with `inputs/`. Compare the source, version, architecture, provenance, and every digest before authorizing a build. Withhold approval on any difference.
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

For revision 5 upgrades, add `revision4` to `releasecase` to require the frozen revision 4 station predecessor. Index only RP1 2.0.5-1 in `old` and only 2.0.6-1 in later snapshots. Keep the explicit 2.0.4 recovery fixture separate.

Supply snapshot identifiers in `old` (lower local build with predecessor provider), `provider` (same build with current provider), `new` (frozen RC with current provider), and `untrusted` (foreign test authority), plus an exact `version-<suite>` file. Use the same signed trust chain for the first three. Include the helper scripts, station state probe, synthetic station.ini, and package inputs described above. Use `profile=core` or `profile=full` and verify the final guest success marker alongside the case markers.

- Run `releasecase fresh bootstrap` separately for both profiles to exercise the fresh command with RP1 disabled. Keep the direct APT cases below as independent package tests.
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
- Use `releasecase schedulecase slotcheck profile=core` to miss one UTC occurrence during a joint upgrade. Verify the next occurrence once with `scheduled` and silence without it. Allow over two minutes per boot and avoid CPU contention. The simulator compresses transmission duration.
- Add `scheduled finishedslot` to the slot check for a separate completed-slot boundary. A transient guest-only systemd stop command waits for the predecessor PID to report completion. Allow over three minutes per boot. Require completion before shutdown and verify that the predecessor already reserved the following minute in the persistent recurrence record. On recovery require the same consumed timestamp, a cleared in-flight entry, silence at the reserved minute, and exactly one start and completion at the first unreserved minute. This does not test mid-slot cancellation.
- Use `releasecase schedulecase scheduled operatorstop profile=full` separately to disable through the revision-checked host API inside APT before service shutdown. Require both acceptance and disabled readback after upgrade.
- Use `releasecase servicepolicy workerchecks profile=full` for stopped and masked services with the installed worker tests below. Include `guest_postcheck.sh` with the other guest scripts for all profiles.
- Add `fresh workerchecks` with copies of `scripts/tests/apt_retry_test.py` and `scripts/tests/apt_reboot_test.py` in `/input`. The worker check verifies the installed module path and enrollment content before running the suites.

The separate modeled active-provider experiments in the phase tracker require their private fault harness. Do not package that harness or substitute it for hardware checks.

## Trust incident exercise

Monitor primary and signing subkey expiration before signing. Begin replacement preparation at 180 days. Distribute the successor in the current signer's authenticated keyring upgrade, check client uptake, switch signing, revoke and remove the old subkey, and test rejection. If authorization is withheld, the key is lost, or compromise is suspected, suspend publication and pointer changes. Identify affected fingerprints, snapshots, packages, and dates. Prepare an independently authenticated advisory with the affected versions, quarantine instructions, replacement fingerprint, verified repair archive digest, and recovery checks. Revoke offline using protected recovery material. Do not trust a suspect feed to repair itself.

On a missed overlap, authenticate the replacement keyring package on independent media before installing it. Refresh against the successor, verify the emergency path and prior signer refusal, and compare station records, channel choices, and installed versions. Resume only after independent review. An independently delivered keyring cannot repair a host already compromised by a malicious package. Keep that host isolated for separate recovery. No production advisory, key operation, or publication is performed here.

## Private Pi 5 first installation

Verify the [RP1 v2.0.6](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.6) asset `apt_first_install.py` against `SHA256SUMS`, `release-metadata.json`, and `scripts/apt_first_install.py` at `71ea451fcae9047b3bd14296b907166232f0e37d`. Stage that asset beside `apt_enrollment.py` before scoped enrollment. Confirm its SHA-256 matches `FIRST_SHA`. The private hook needs Git, HTTPS access to the provider release, and the existing provider build prerequisites before unpack. This separate test tool is outside the frozen packages. Use a disconnected test station with transmission disabled and no retained station or provider state for a fresh install.

Before counting a reused disposable card as a clean bootstrap test, compare the package inventory and boot configuration with the pretest baseline. Check for retained enrollment, station and provider state, DKMS registrations, and the root account’s hidden `.wsprrypi-*` directories, including pairing, recurrence, controller retirements, and output history. A package purge can leave device-owned state that blocks fresh initialization. If any remains, stop and use a clean image or an explicitly authorized test reset. Preserve operator data. To exercise prerequisite installation, verify that DKMS, matching headers, and the armhf cross-compiler are absent before enrollment.

For authorized Phase 5 tests, refresh APT indexes after scoped enrollment and run `sudo python3 -EsB /usr/local/lib/wsprrypi-apt/enrollment.py fresh-install --profile full`. Use `--profile core` for a headless station enrolled with `--web disabled`. Repository-only setup stops at enrollment. Use a clean station with the current bootstrap bundle. Existing installations and retained stations use their own upgrade and recovery procedures.

On a Pi 5 or CM5 with automatic RP1 selection, the command downloads the provider candidate for authenticated policy inspection. Eligible systems require the enrolled helper digest and matching file. A separate APT transaction installs missing build prerequisites, Git, and exact running-kernel headers. On eligible Trixie armhf stations it also installs missing `gcc-aarch64-linux-gnu` and verifies that `aarch64-linux-gnu-gcc` is available. The exact headers alone can supply only the versioned compiler. The command checks the build tree and requires successful `dkms status -m rp1-gpclk-dkms` before requesting the station. After a prerequisite failure, resolve any reported dpkg interruption and rerun the same command. Do not bypass the check with a direct station install.

The core dependency selects the provider in that transaction. The hook verifies the incoming policy, prepares the selected release from the authenticated core, and obtains provider admission before unpack. Post-invoke verifies configured package identities and asks the provider to activate neutral administration before station startup. Preserve the private transaction directory during recovery. Do not run a second package installer, write ownership manually, or use admission to adopt a previously installed provider. Verify neutral status before saving Setup, then check the requested idle route, disabled transmission, and service health independently.

For full teardown of a disposable RP1 station, disable transmission and finish pending recovery first. Retain the packaged provider client and its matching requirements in a private directory before removing core. Use the updated enrollment tool’s `remove-station --prepare-rp1` to save service choices, stop the daemon, and retire the runtime while the package companion is available. Do not call standalone `prepare-runtime-removal` first because it restores a previously active daemon. If preparation fails, resolve the reported condition and retry the same command with the original service record intact. After station removal use the retained client’s `remove --remove true` and verify provider absence. Station data is retained.

Capture a journal cursor and failed-unit baseline before removal. From that cursor through provider removal, require no daemon start, startup reconciliation error, transmission request, or new failed unit. Check the saved settings and service choices after reinstall, including disabled transmission, an idle route without a lease, and successful final reconciliation. Use independent station state for a fresh-install test.

For the retained-station upgrade regression, first complete a signed provider upgrade. Keep the six station completion records in place through runtime preparation and station removal. Only the retained client's verified provider removal retires the matching records. If interrupted, retry the same removal with the retained client before reinstalling. Do not move or delete records manually. Pending, unknown, or contradictory evidence requires recovery. Verify that the provider ticket, station handoff records, and retirement journal are absent, reinstall the lower provider with the station, and complete another signed upgrade. Require a new handoff, unchanged saved settings, transmission off, and no failed units.

For a retained-station test, keep the station database, service removal record, and enrollment authority intact. Reinstall through the same signed feed with the provider absent. The new provider still requires admission before unpack. The returning station restores its previous service policy instead of running fresh provisioning. A running RP1 station uses the existing installation procedure only for a matching current-boot neutral activation with the selected GPIO still saved, no later route transaction, and transmission off. Compare the active route and stored settings separately and check the journal for transient failures.
