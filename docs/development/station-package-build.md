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

On arm64, run `insights-off` and `insights-on` in independent fresh guests. Supply the authenticated station archive named in the guest fixture, the same revision's `tests/` tree for the software capture, and an offline `wheels/` directory for the guest Python interpreter, including build dependencies. Require the pinned digest before installation. Include an empty `qualify-removal` file to check worker continuity during station removal and reinstall. The disposable guest makes `/run` shared for systemd credential delivery and verifies a harmless test credential before enrollment. Use only the guest's disposable CA and token. The off case explicitly disables an enrolled station before package replacement. The on case keeps the collector endpoint offline until after replacement and validates the delivered records and producer checkpoint with a guest-local HTTPS receiver. This receiver does not exercise collector storage or queries. No Insights migration or shared collector installation is involved.

## Recheck a payload change

For a packaging-only change in a disposable builder with the same compiled inputs, advance the local changelog revision and run `dpkg-buildpackage -b -nc -us -uc`. Use a fresh build for changed compiled inputs. Compare the architecture-independent packages byte for byte within each suite. Inspect both ELF binaries through `scripts.precompiled_binary.inspect` and check the armhf recovery executable with `go version -m` for `GOARM=6` and `CGO_ENABLED=0`. Inspect eager symbol binding with `LD_BIND_NOW=1 LD_DEBUG=bindings /usr/bin/wsprrypi --version` inside the fixture.

In a minimal target with refreshed suite indexes, use `apt-get -s --no-install-recommends install` with the local core archive, then repeat with web and metapackage added. Repeat both with `--install-recommends`. Inspect every dependency error. Rejection leaves installation and lifecycle qualification open.

Check that the packaged adapter refuses script-era commands and preserves foreign overrides. A verified station must still be able to stop forwarding before reporting an override conflict. An ambiguous installation must receive no control request.

## Build and check picotool

For a tool-only release, pass `--inputs PATH` to both `scripts/build_picotool.py` and `scripts/build_picotool_deb.py` using the existing JSON format outside the checkout. Review the two source commits before building. Compare both revisions in each export’s `build.json` with that review, independently verify the archive and member hashes, and approve the corresponding target entries before packaging. Package from that export directory with `python3 -B scripts/build_picotool_deb.py EXPORT_DIR OUTPUT_DIR --inputs PATH`. The builder checks the target and both source revisions in `build.json` against the independent review. For a packaging change to the same upstream version, advance `--revision N` from its initial value of 1 to produce the next suite-specific Debian update. Keep the approved input with the build evidence. The default file describes the reference build only. The installed Pico USB consumer requires USB-enabled picotool 2.3 through 2.x and checks the command options before use.

Use a matching Raspberry Pi OS builder with Python 3, binutils, dpkg-dev, and the binary’s runtime libraries including libusb. Run `python3 -B scripts/build_picotool_deb.py ARCHIVE_DIR OUTPUT_DIR` with the original [project release archives](../../config/picotool-release.json). The builder selects by dpkg userspace and suite, verifies the archive and every member before execution, checks ELF and USB capabilities, and derives library dependencies using `dpkg-shlibdeps`. It retains the executable bytes, supporting data, licenses, and provenance. The source installation’s CMake exports refer to a different directory layout and are excluded from this runtime package.

Use a fresh offline Docker guest per suite and architecture with cached APT indexes, no devices, no installed picotool, and an empty dedicated output directory. Use a standard Lite image with libusb installed. Check that dpkg retains `/usr/share/doc` so the guest can verify installed license notices. Mount the matching station candidates and Trixie distribution picotool package as shown. Set `CANDIDATE` to a unique station build suffix such as `local3`. Use the matching platform and image for each run.

```sh
docker run --rm --network none --platform "$PLATFORM" \
  -v "$PWD:/src:ro" -v "$ARCHIVE_DIR:/archives:ro" -v "$OUTPUT_DIR:/out" \
  -v "$STATION_DIR:/station:ro" -v "$OLD_DIR:/old:ro" \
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
