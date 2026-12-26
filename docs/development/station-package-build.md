# Station package development

Build unsigned packages only for isolated qualification. See [station packaging](station-packaging.md) for installation policy and [acceptance evidence](station-package-acceptance.md) for coverage.

## Choose where to build

Use local builders for routine iteration. Reserve the full GitHub matrix for clean candidate verification and test the downloaded artifacts in isolated guests. The [candidate workflow](../../.github/workflows/station-package-candidates.yml) currently runs automatically on matching pushes to `codex/apt-packaging`. Batch changes before pushing. The armhf builds use ARMv6 emulation on GitHub ARM64 runners. Local caches can save setup time, but equivalent clean builds have not been timed side by side.

## Build a local candidate

Use an unprivileged user in the matching Bookworm or Trixie builder. Start with the build stage of the repository's `containers/aarch64-<suite>` or `containers/armv6-<suite>` recipe and install debhelper 13 and fakeroot alongside the normal build dependencies. Use Raspbian armhf for ARMv6. The build needs access to the pinned application build inputs including the private recovery toolchain. Inspect untracked files first. Use a private output directory outside the checkout.

```sh
git status --short --branch
python3 -B scripts/build_station_debs.py --output "$HOME/station-debs"
python3 -B scripts/build_station_debs.py --output "$HOME/station-debs" --debug
```

The tool copies tracked and nonignored untracked sources into a disposable local clone. It rejects symlinks. A locked sequence in the output root orders revisions for that builder. Reuse the same root. Each successful build records the branch, commit, input digest, dirty indicator, profile, suite, and hashes in `manifest.json`. The tool never installs packages or modifies APT holds. Do not bypass enrollment to install a candidate.

## Install or hold a developer build in an isolated station

Build as a normal user and review the manifest. Keep the original checkout for source-level debugging. Debug core includes `/usr/lib/debug/usr/bin/wsprrypi.debug` and the executable carries its GNU debug link. Use the exact package identifier from the manifest. Local builds share one output directory per builder. Its locked `.sequence` reserves a number even if a build fails. Preserve this file and do not reuse a revision across separate builders.

Use a signed private feed with the three matching station packages. Run `apt update`, inspect `apt-cache policy wsprrypi-core` and `apt-mark showhold`, then simulate the intended installation with `apt-get -s install wsprrypi`. For a headless station request `wsprrypi-core` instead. Install with APT after reviewing the transaction. Only the administrator should change holds with `apt-mark hold` or `apt-mark unhold`. Test revision ordering with `python3 -B scripts/tests/station_developer_test.py` in the Linux builder.

## Inspect a candidate

```sh
python3 -B debian/test_package.py
python3 -B -m unittest scripts.tests.history_install_test scripts.tests.station_bootstrap_test scripts.tests.station_lifecycle_test scripts.tests.udp_log_control_test scripts.tests.rp1_qualification_test
python3 -B scripts/tests/controller_profile_entry_test.py
python3 -B scripts/tests/controller_build_profile_test.py
```

Compare the exact pins on the web and metapackage dependencies. Check that only core owns the executable and application companion. Extract into a fresh disposable Linux fixture using `dpkg-deb -x` and inspect vendor units, private helpers, modes, executable dependencies, and the web manifest. Never extract over a workstation or running station.

Only `wsprrypi-core` ships `/usr/lib/wsprrypi/support_upload.py`. Compare its bytes with `scripts/support_upload.py` and check the final archive for a regular file owned by `root:root` with mode `0644`. The daemon invokes it through isolated Python. Check that recovery and reinstall restore the same helper, removing only the web package leaves it available, and removing core removes it. Use offline submission fixtures for qualification.

With the extracted core in an isolated Linux test container and no mounted devices, run the following from a read-only source mount. Use two fresh containers, one for each fixture. Both require a fixture machine ID. The provisioned case uses separate reader and forwarder accounts with private groups 62001 and 62002 and observer group 62010 containing only the reader. The tests select the simulated backend explicitly.

```sh
WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 python3 -B src/tests/history_observation_runtime_test.py /usr/bin/wsprrypi --linux-fixture unprovisioned
WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 python3 -B src/tests/history_observation_runtime_test.py /usr/bin/wsprrypi --linux-fixture provisioned
```

The Insights adapter belongs to WsprryPi. Packaged builds invoke `/usr/lib/wsprrypi/history_install.py` with the vendor unit under `/usr/lib/systemd/system`. The optional Insights runtime remains under `/opt/wsprry-history`. The reader connects to `/run/wsprrypi-observation/producer.sock`. The administrator drop-in at `/etc/systemd/system/wsprrypi.service.d/60-history-observation.conf` requires a matching activation receipt. Configuration refuses an unrecognized override and leaves it in place. Correct the conflict and run `dpkg --configure -a`. The station package ships no Insights release policy. The pinned installer in the test fixture establishes artifact identity only.

Use the disposable systemd setup below with [the Insights guest checks](../../scripts/tests/station_insights_guest_test.sh) alongside the provisioning script on the read-only input disk. Supply `station.ini` from `config/wsprrypi.ini` with valid fixture call sign and locator, transmission off, and boot scheduling disabled. Run `insights-alone` on all four targets. The fixture imports only the guest's WsprryPi test configuration. It selects the simulator with a temporary unit override after initial installation.

On arm64, run `insights-off` and `insights-on` in independent fresh guests. Supply the station archive from [the pinned policy](../../config/history-station.json), the same revision's `tests/` tree for the software capture, and an offline `wheels/` directory for the guest Python interpreter, including build dependencies. Require the pinned digest before installation. Include an empty `qualify-removal` file to check worker continuity during station removal and reinstall. The disposable guest makes `/run` shared for systemd credential delivery and verifies a harmless test credential before enrollment. Use only the guest's disposable CA and token. The off case explicitly disables an enrolled station before package replacement. The on case keeps the collector endpoint offline until after replacement and validates the delivered records and producer checkpoint with a guest-local HTTPS receiver. This receiver does not exercise collector storage or queries. No Insights migration or shared collector installation is involved.

## Recheck a payload change

For a packaging-only change in a disposable builder with the same compiled inputs, advance the local changelog revision and run `dpkg-buildpackage -b -nc -us -uc`. Use a fresh build for changed compiled inputs. Compare the architecture-independent packages byte for byte within each suite. Inspect both ELF binaries through `scripts.precompiled_binary.inspect` and check the armhf recovery executable with `go version -m` for `GOARM=6` and `CGO_ENABLED=0`. Inspect eager symbol binding with `LD_BIND_NOW=1 LD_DEBUG=bindings /usr/bin/wsprrypi --version` inside the fixture.

In a minimal target with refreshed suite indexes, use `apt-get -s --no-install-recommends install` with the local core archive, then repeat with web and metapackage added. Repeat both with `--install-recommends`. Inspect every dependency error. Rejection leaves installation and lifecycle qualification open.

Check that the packaged adapter refuses script-era commands and preserves foreign overrides. A verified station must still be able to stop forwarding before reporting an override conflict. An ambiguous installation must receive no control request.

## Build and check picotool

Use a matching Raspberry Pi OS builder with Python 3, binutils, dpkg-dev, and the binary’s runtime libraries including libusb. Run `python3 -B scripts/build_picotool_deb.py ARCHIVE_DIR OUTPUT_DIR` with the original [project release archives](../../config/picotool-release.json). The builder selects by dpkg userspace and suite, verifies the archive and every member before execution, checks ELF and USB capabilities, and derives library dependencies using `dpkg-shlibdeps`. It retains the executable bytes, supporting data, licenses, and provenance. The source installation’s CMake exports refer to a different directory layout and are excluded from this runtime package.

Use a fresh offline Docker guest per suite and architecture with cached APT indexes, no devices, no installed picotool, and an empty dedicated output directory. Mount the matching station candidates, provider, and Trixie distribution picotool package as shown. Set `CANDIDATE` to a unique station build suffix such as `local3`. Use the matching platform and image for each run.

```sh
docker run --rm --network none --platform "$PLATFORM" \
  -v "$PWD:/src:ro" -v "$ARCHIVE_DIR:/archives:ro" -v "$OUTPUT_DIR:/out" \
  -v "$STATION_DIR:/station:ro" -v "$PROVIDER_DIR:/rp:ro" -v "$OLD_DIR:/old:ro" \
  "$IMAGE" bash /src/scripts/tests/picotool_deb_guest_test.sh --disposable-guest "$CANDIDATE"
```

The test uses an unsigned guest-only file feed. It changes the disposable guest’s package database, installs and removes picotool, and simulates APT resolution for both station profiles. Require all three PASS lines in each guest. This check does not install or start station services.

## Check station provisioning in systemd guests

Build both architectures on both suites. Bookworm's `dh_installsystemd` needs a temporary `lib` link during packaging. Check the extracted archives for a single set of vendor units under `usr/lib/systemd/system`, no top-level `lib` entry, and one generated start and stop action per unit. On ARMhf, verify dynamic relocations inside the guest with `ldd -r /usr/bin/wsprrypi` and `LD_BIND_NOW=1 /usr/bin/wsprrypi --version`.

Use [the destructive guest fixture](../../scripts/tests/station_provision_guest_test.sh) only in a disconnected disposable QEMU ARM guest running systemd with a synthetic device tree and no hardware passthrough. Mount a read-only virtio disk at `/input` with the fixture, `station_bootstrap.py`, dependency archives, and the candidate packages in `new/`. The upgrade case requires the original `v4.0.0-rc.2.7:scripts/apt_enrollment.py` in the input root and verified revision 7 station archives, inactive RP1 2.0.6-1, and DKMS in `old/`. Keep historical tooling outside the candidate. Supply `station_factory_reset.py` for the post-purge preview. Include a higher station revision in `next/`, `station_insights_guest_test.sh`, and a configured, transmission-disabled `station.ini` for the observation tests.

Run the following inside the guest, once for each of `live`, `mask`, `deny`, `upgrade`, `retry`, `insights-alone`, and `offline`. Use the dpkg architecture (`armhf` or `arm64`) and suite (`bookworm` or `trixie`). Require a zero exit status and the final PASS marker. Preserve the serial log and power down after each invocation.

```sh
bash /input/station_provision_guest_test.sh --disposable-guest "$scenario" "$suite" "$arch"
```

For `offline`, keep the same writable overlay across three boots and advance `round` to 2 and 3. Require `PASS-deferred`, `PASS-resume`, and `PASS-final-boot` in order. This exercises a freshly enrolled image with service starts denied, `SYSTEMD_OFFLINE=1`, and no visible `/run/systemd/system` during package installation. The test starts the enabled unit explicitly after injecting board identity. An unsafe sound configuration interrupts setup after the boot file update. The next start must finish setup and preserve the reboot request. The third boot must leave the completed settings and administrator edits untouched. This fixture does not cover cloning an unenrolled image or booting actual Pi firmware.

The live fixture checks operation with RP1 absent, independent inert driver upgrades without a station restart, exact station reinstall, profile changes, and purge. The historical upgrade checks signature failure, changed hooks, held packages, service policy, proxy replacement, and continued ownership of the independent driver. These tests cover package behavior only.

Exercise configure failure and retry with `dpkg --configure -a`. Check service masks, independent start policy, optional logging, unrelated failed units, and reboot notices. Validate the Apache endpoint after startup.

## Historical managed-station guest fixtures

Use the corresponding historical checkout for these cases. They reproduce legacy station behavior and cannot validate current independent upgrades.

Use [the historical recovery fixture](../../scripts/tests/station_recovery_guest_test.sh) only on an isolated QEMU virt snapshot with systemd, no network device, no hardware passthrough, and a read-only second disk mounted at `/input`. The fixture deliberately modifies and removes guest software, tests data deletion, and generates a disposable signing key. Never supply real station data. Provide the station provisioning image and dependencies, previous and candidate application archives in `old/` and `new/`, project picotool and published RP1 archives matching the fixture pins at the input root, and the same `station.ini` as the upgrade fixture. Include `apt_enrollment.py`, `runtime_reconcile.py`, `route_application.py`, `rp1_gpclk_dkms_install.py`, `rp1_qualification.py`, `92-rp1-reconcile.conf`, `install.sh`, `update_local.sh`, `station_factory_reset.py`, the recovery and lifecycle guest scripts, and `station_state_probe.py` as `state`.

Boot with `root=/dev/vda systemd.unit=check.target profile=full` or `profile=core`. Invoke `bash /input/station_recovery_guest_test.sh --disposable-guest trixie arm64` from the guest check unit, substituting the actual suite and userspace architecture. Require exit zero, the expected case marker, and no failed assertions. Use a separate snapshot for each case.

For full installations, check the running Apache proxy after package configuration. The guest sends a WebSocket handshake through Apache with a non-default port in Host. The matching Origin must receive 101 and a foreign Origin must receive 403. Test the upgrade from a package without the proxy directives as well as a clean installation. A configuration syntax check alone cannot detect stale rules in running workers.

For active-provider fault injection, keep the provider simulation outside the packages. Record the model, enrolled hook, package digests, guest arguments, and serial results separately. Interrupt before unpack and after provider acceptance and route completion. Change the archive witness and require refusal, then restore the admitted witness and retry without changing the attempt identifier. Check the ordered provider events, saved settings, and effective transmit state. Count the simulated route and actual package lifecycle separately from physical Pi acceptance.

For concurrent browser checks, use a separate disposable guest with no device passthrough, the explicit simulated backend, restricted guest networking, and loopback-only host forwards. The global hardware-disable flag also suppresses the pairing listener needed to authorize local edits. Verify that a baseline Scheduling save reads back before starting APT. Keep an unsaved draft in a second profile. After a service restart, use the editor’s read action before editing if it reports the target unavailable. Verify each accepted change by reading it back, and confirm that transmission stays off.

- The default case interrupts APT and dpkg, checks direct configuration repair, reinstalls the same bytes, and exercises removal, purge, and separate reset. The `scheduled` case uses explicit simulation and the local control session to enable scheduling, then stops after verifying handback and identical reinstall. The headless guest temporarily runs a local web service to seed this choice. After reset and reinstall, allow up to 30 seconds for local control to become available while the daemon stays active. Reject restarts, other errors, and any observation that fails to confirm transmission is off.
- For `restart round=1`, preserve the writable overlay after `PASS-held`. Boot again with `restart round=2` and require a different boot ID, inhibited startup, and `PASS-final-reboot` after direct dpkg repair.
- The `official` case generates a private higher revision in the signed guest feed. The enrolled tool accepts `developer-return --profile full --version <exact-version>` or the corresponding core profile. The official target must be newer and match the suite and channel. A suite suffix can include a positive revision such as `+bookworm.1`. A missing set, downgrade, or ambiguous hold requires review. No production release is generated.
- The `provider` cases require the two published predecessor packages pinned by the recovery fixture under `providers/`. Core tests refusal of direct 1.x replacement. Full tests an inactive 2.x upgrade. Neither case qualifies an active hardware route.
- For `takeover published bridge`, provide the verified release executable as `rc-binary`, its checksum in `RC.sha256`, and the corresponding released companion scripts. Provide the intermediate unprivileged `make -C src release SUDO= PRJ=WsprryPi` executable as `bridge/wsprrypi` with its matching companion scripts, enrollment tool, reconciliation drop-in, and `SHA256SUMS`. The fixture uses stopped script paths, constructed unit fragments, and real RC-created SQLite state. Require direct refusal, refusal of a stale coordinator, and successful admission after the script update. This fixture does not exercise the complete public installer.
- For `takeover published bridge paired`, use the same private input and add the [pairing probe](../../scripts/tests/station_pair_probe.cpp) as `probe` and [loopback peer](../../scripts/tests/station_peer.py) as `station_peer.py`. Build the probe in the matching unprivileged package builder with `make -C src -f Makefile -f ../scripts/tests/station_pair_probe.mk station-pair-probe WSPRRYPI_PACKAGED=1 SUDO= PRJ=WsprryPi`. Copy `src/build/bin/station_pair_probe` to the input disk. Include `scripts/install.sh` as `install.sh`, the generic, maintenance, and browser service templates at the disk root, and `scripts/precompiled_binary.py`, `scripts/application_state_install.py`, `systemd/upgrade-idle.conf`, and `docs/licenses/botan/BSD-2-Clause.txt` at their checkout-relative paths. Require Python 3 with SSL, OpenSSL, binutils, and the normal disposable guest dependencies.
- The paired case renders units through the installer, runs the RC daemon with simulated output, and uses the local executable staging, replacement, and state admission functions. On ARM64, prepare the script logging group before initializing History through the daemon. Require the packaged observer to reopen the original receipt store and close a new session cleanly. Standalone armhf must leave the optional History store absent. The fixture seeds one synthetic Pico profile and one Pi manager through production storage owners. It retains the independent peer material only inside the disposable guest. Require mutual TLS with the original client certificate, rejection of an incorrect Pi key, and successful authenticated management handshakes before enrollment, after direct refusal, after the intermediate update, after APT takeover, and after starting and stopping the installed services. During packaged startup, retry the read-only observation for up to 30 seconds only on an unavailable local backend or a busy control lock. Fail on partial output, other errors, an inactive unit, or a restart. Require five successful client and pairing checks, the expected profile marker, `PASS-final-takeover`, and `RESULT=0`. Never use operator keys or real devices in this fixture.
- The fixture checks an existing pairing through the local TLS and authorization code. It does not perform discovery, initial pairing, or a physical Pico connection. The stopped handoff uses a reviewed predecessor manifest and local script inputs. Public release selection, a complete online installer invocation, and active driver recovery require separate evidence.

For a joint script-to-core migration, review the predecessor executable, unit fragments, and route helpers before enrollment. If the script installer supplied UDP logging, include both `/etc/systemd/system/wsprrypi-log.service` and `/usr/local/bin/wsprrypi-log` in the reviewed SHA-256 manifest. The supported dormant service must be inactive and disabled without local overrides. Verify that the packaged logging unit remains disabled and the daemon and maintenance worker run the package executable. Confirm the saved route, transmission state, and application records against the pre-transaction snapshot.

The enrolled tool provides `remove-web` and `remove-station`. Both require resolved recovery. Driver removal is independent. Web removal retains manually installed core. Purge is separate. Neither operation invokes factory reset. Review the standalone reset script and verify its digest against the reviewed input before use. Run `python3 -IB /input/station_factory_reset.py` for a preview in the removed guest. Only `--apply` followed by the exact confirmation can delete the listed files. An optional `--backup` needs a new absolute filename in a trusted external directory. Preserve the archive as private station data. The standalone tool requires the removal record and the matching application authority.

Historic managed-driver cases require the corresponding archived release inputs. Current station packages leave the optional driver installed independently.

For the disposable recovery guest, add kernel arguments `wal lifecycle` for committed WAL checks, `admission scheduled` for denied startup after admission, `diagnostics` for encrypted backup, recovery preview, cancellation, and a local support archive, or `official unheld` for resolver supersession. For `joint scheduled` and `joint scheduled driveronly`, supply the released `/input/providers/rp1-gpclk-dkms_2.0.4-1_all.deb`. Use the original predecessor station packages with their declared dependencies intact. Verify the installed provider revision, inactive policy, and absence of a provider ownership receipt. The synthetic Pi 4 leaves RP1 inactive.

For the Insights guest, use `insights-on` and `insights-off` separately. Supply the Insights-owned `/input/remove_station.py` and `/input/qualify-removal` marker for independent removal checks. Never put the removal tool in a WsprryPi package. Add the empty fixture marker `/input/interrupt-upgrade` to interrupt the installed upgrade after unpack. The enabled case holds startup after database admission and retries dpkg configuration. The disabled case retries APT. Both compare the live workers, configuration, credentials, and queued records through the interruption.

For interrupted script takeover on each supported ARM64 suite, add either `insights-on` or `insights-off` to `takeover published bridge paired`. Run both full and core profiles. Include the same station archive, wheels, test data, `station_insights_guest_test.sh`, and the script adapter `history_install.py` at the input root. The fixture installs the station role through its owner, interrupts after script retirement before package unpack, and retries APT. Verify the effective vendor command before applying the simulated backend override. Enabled forwarding must acknowledge all six queued records exactly once at the local HTTPS receiver and retain the producer checkpoint. Disabled forwarding must leave the History database unchanged and the producer socket absent. The receiver tests the delivery protocol. The dedicated Ubuntu collector is outside the Raspberry Pi OS station fixture.


This probe uses the real preflight policy and a simulated prior owner. Run the signed local APT lifecycle separately for core and full stations with Si5351 selected and transmission off. Check the enrollment choice, inactive provider policy, absent installation receipt and route intent, and unchanged backend after recovery, reinstall, removal and return, and purge and return. Neither test exercises electrical output.
