# Isolated Raspberry Pi OS archive rehearsal

## Station bootstrap

The node bootstrap enrolls fresh nodes in testing. Preserve existing subscriptions. Only node components carry new station packages and the independent driver. Never duplicate them into shared channels. Preserve historical indexes for replay and retain previous by-hash objects for clients with cached metadata. The installed hook can stop services before dpkg can refuse unpack. Verify [transition eligibility](../../docs/development/station-packaging.md#installation-and-conversion) first. Station package setup handles script conversion directly.

The installer authenticates `station_bootstrap.py` by SHA-256. The bootstrap authenticates the initial keyring package. APT verifies indexes and packages using the scoped source.

Use `--core-only` or `--no-web` for core only and `--repository-only` for enrollment alone. On supported new Pi 5 and CM5 stations, the bootstrap installs the standalone RP1 package and headers through APT unless `--no-rp1` is specified. Existing stations retain their driver setup.

Run `bash /src/scripts/apt/rp1_bootstrap_test.sh` only in a fresh, disconnected Debian container with dpkg-dev and scripts mounted read-only at `/src/scripts`. It tests the real APT transaction sequence using inert local packages. It does not exercise the actual driver or a kernel build.

## Production bootstrap inputs

Run `python3 -B scripts/apt/check_expiry.py` before signing. Follow the [maintainer signing and recovery procedure](../../docs/development/apt-signing-recovery.md) for alerts, hardware signing, renewal, and recovery.

Build separately from disposable fixtures with `python3 -B scripts/apt/build_keyring.py OUTPUT_DIRECTORY` in Debian with dpkg-deb. The directory must exist and the output must be new. Version 1 contains only the reviewed binary public export. The builder refuses changed input or output hashes.

Run `bash scripts/apt/keyring_test.sh` only inside a fresh offline Debian arm64 or armhf Docker container with Python, dpkg, and GnuPG. Include scripts/install.sh and scripts/station_bootstrap.py alongside scripts/apt. The test changes container enrollment and installs real fixture keyrings. Station package requests use command doubles.

Run `bash /src/scripts/apt/chrony_test.sh fresh` and `bash /src/scripts/apt/chrony_test.sh upgrade` in separate disposable offline Bookworm and Trixie containers with Python, APT, dpkg-dev, and the repository’s scripts directory mounted read-only at `/src/scripts`. The test installs dummy packages and verifies both the simulated and actual removal checks, including coexistence with an independent APT hook.

## Offline distribution preparation

Use one offline Debian environment and a private working directory outside Git. Populate `/inputs` with the independently reviewed packages for both suites and architectures, including the authenticated bootstrap keyring. An optional driver or compatible picotool update reuses unchanged Pi packages byte for byte. Keep the application trio at the same version within each suite. Verify the actual APT candidates for each enabled channel with the intended installed packages in disposable guests. Simulate core and full installation and upgrades, then exercise the upgrades before accepting the set. Refuse unsatisfied dependencies, unintended removals, downgrades, and required driver installation.

Use the [existing approval format](#release-paths) with the production primary and authorized signing subkey. Obtain the SHA-256 of that approval independently. Confirm that the tag is unused and that previously published filenames retain identical hashes. For metadata renewal, verify the existing signed inventory against the retained review digest and reuse the original approval and identical bytes. Skip uploading and repeat the download checks. Never promote a disposable feed.

Only replays of the immutable historical tags `apt-20261222.1` and `apt-20261224.1` use the [revision 3](rc27-r3.sha256) and [revision 7](rc27-r7.sha256) inventories respectively as their complete package sets. For new sets these records protect previously published filenames against byte changes, without requiring any old package. Omit `--approval FILE SHA256` for these two replays only. The historical client regression uses revision 7.

1. Run `python3 -B scripts/apt/distribution.py prepare /inputs TAG /out/STAGE --approval FILE SHA256` with a new stage directory under the same private staging root for every distribution. Preserve its `release-sets/` and `package-digests/` records across runs. A prepared tag is reserved even if publication is abandoned. Review `review.json`, both 180-day Release files, and every package name and hash. Retain the printed review SHA-256 separately. A preview does not authorize publication.
2. Run `python3 -B scripts/apt/distribution.py verify /out/STAGE DIGEST` before signing. Obtain separate approval. Follow the [Mac signing procedure](../../docs/development/apt-signing-recovery.md) on isolated copies of each `unsigned/dists/SUITE/Release`. Place only the resulting InRelease files under `signed/dists/SUITE/` in the stage. Leave the unsigned tree intact. Regenerate and review stale metadata before signing. Schedule refresh well before expiry.
3. Under separate publication authority, verify the repository identity and prior state. Attach exactly the files from `assets/` to the immutable WsprryPi/apt release named TAG. Check the draft before publication. GitHub stores release candidates with `.rc.` in place of `~rc.` and leaves other filenames unchanged. Preserve every plus sign. Reject other changes, collisions, and digest differences. Retain older releases. Independently download every asset into a separate empty directory through the intended package route. Request the original signed paths and save the responses under the exact GitHub asset names, without query parameters. Record the actual redirect chain and tag. Private draft downloads can verify the mapping offline but cannot satisfy the live check. Offline byte comparison alone cannot establish network provenance.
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

This harness accepts the frozen Phase 4 test artifacts, including local revision suffixes, disposable archive-keyring packages, and inert channel fixtures. It has no public upload step. Never promote the resulting feed, keys, or approval files. The [tracker](../../docs/development/station-package-acceptance.md) identifies the exact inputs and remaining release gates.

## Release paths

Use a JSON object with exactly `release_tag`, `authorized` (true), `primary` and `signer` (uppercase fingerprints), and `packages` (a map of original Debian filenames to lowercase SHA-256 hashes including the bootstrap keyring). Use a previously unused WsprryPi/apt release tag for each complete package set. The tag starts with `apt-` and digits, optionally followed by dot- or hyphen-separated lowercase alphanumeric segments. Maximum length is 100 characters. The suffix `.lock` is forbidden. Duplicate JSON keys and missing tags are rejected.

The signed indexes and inventory identify each file as `pool/<release-tag>/<filename>.deb`. Preserve the exact filename including `+` and `~` in the signed index. Apply the [RC redirect before the general pool rule](../../docs/development/station-packaging.md#hosting-and-support-boundaries). Verify literal and percent-encoded requests, including `%7e` and `%2b`. The current production mapping supports a single `~rc.` marker. Requalify other tilde formats before adding them. Keep the private `release-sets/` and `package-digests/` records with the staging root across builds. They prevent adding or dropping assets under a reused tag and changing bytes for a previously staged package filename. Reuse the same tag for metadata renewal only with an identical package set. Keep previous tagged paths available for cached indexes and rollback. Never upload private staging records.

## Build and review

1. Start with an empty directory named by `OUT`. Copy independently reviewed application trios for both suites and architectures, and a compatible USB-capable picotool for each cell into `$OUT/inputs`. Prepare `$OUT/reviewed.sha256` from the accepted manifests, using paths relative to OUT beginning with `inputs/`. Compare the source, version, architecture, provenance, and every digest before authorizing a build. Withhold approval on any difference.
2. In a network-disabled Debian container with Python 3, dpkg, GnuPG, coreutils, and diffutils, run the following from the checkout. The fixture generates approvals only for the test sequence and uses a new temporary key store. Keep the output private. The primary, routine, emergency, and restored key material share a test container, so this only simulates separation of custody.

```sh
docker run --rm --network none --tmpfs /keys:mode=0700 \
  -v "$PWD:/src:ro" -v "$OUT:/out" -w /src \
  -e GNUPGHOME=/keys -e PYTHONDONTWRITEBYTECODE=1 \
  wspr-apt-enrollment:test bash scripts/apt/disposable.sh
```

3. Inspect the JSON approvals and `vm/input/feed/snapshots/<id>/inventory.json`. The latter binds suites, components, indexes, and pool objects to the review. Stage immutable pool and by-hash objects first, then snapshot indexes and signed metadata. Before switching a local pointer run `python3 scripts/apt/select_snapshot.py ROOT POINTER ID INVENTORY_SHA256 PUBLIC_KEY PRIMARY_FINGERPRINT` with independently retained pins. Keep previous objects reachable. Verify the pointer remains unchanged after incomplete staging. Revert only to an eligible unexpired snapshot signed by a still-trusted signer. A pointer rollback must never force installed packages down.
4. Model the candidate and object endpoints with guest-only loopback HTTPS and a per-guest certificate. Test the two hops separately from any live redirect or CDN validation. The guest consumes a read-only copy of the reviewed bootstrap public key, fingerprint, and exact keyring archive digest. Production pins must arrive independently of the download server.

## Trust incident exercise

Monitor primary and signing subkey expiration before signing. Begin replacement preparation at 180 days. Distribute the successor in the current signer's authenticated keyring upgrade, check client uptake, switch signing, revoke and remove the old subkey, and test rejection. If authorization is withheld, the key is lost, or compromise is suspected, suspend publication and pointer changes. Identify affected fingerprints, snapshots, packages, and dates. Prepare an independently authenticated advisory with the affected versions, quarantine instructions, replacement fingerprint, verified repair archive digest, and recovery checks. Revoke offline using protected recovery material. Do not trust a suspect feed to repair itself.

On a missed overlap, authenticate the replacement keyring package on independent media before installing it. Refresh against the successor, verify the emergency path and prior signer refusal, and compare station records, channel choices, and installed versions. Resume only after independent review. An independently delivered keyring cannot repair a host already compromised by a malicious package. Keep that host isolated for separate recovery. No production advisory, key operation, or publication is performed here.
