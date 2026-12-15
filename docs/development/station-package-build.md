# Station package development

These unsigned packages are for isolated qualification. The [acceptance tracker](raspberry-pi-os-apt-phase-1-results.md#phase-3-local-package-qualification) records dependency checks and remaining station tests. Keep the existing station installer and controller workflows in use.

## Build a local candidate

Use an unprivileged user in the matching Bookworm or Trixie builder. Start with the build stage of the repository's `containers/aarch64-<suite>` or `containers/armv6-<suite>` recipe and install debhelper 13 and fakeroot alongside the normal build dependencies. Use Raspbian armhf for ARMv6. The build needs access to the pinned application build inputs including the private recovery toolchain. Inspect untracked files first. Use a private output directory outside the checkout.

```sh
git status --short --branch
python3 -B scripts/build_station_debs.py --output "$HOME/station-debs"
python3 -B scripts/build_station_debs.py --output "$HOME/station-debs" --debug
```

The tool copies tracked and nonignored untracked sources into a disposable local clone. It rejects symlinks. A locked sequence in the output root orders versions for that builder. Reuse the same root. Each successful build records the branch, commit, input digest, dirty indicator, profile, suite, and hashes in `manifest.json`. The tool never installs packages or modifies APT holds. Do not bypass enrollment to install a candidate.

## Inspect a candidate

```sh
python3 -B debian/test_package.py
python3 -B -m unittest scripts.tests.history_install_test scripts.tests.apt_retry_test scripts.tests.apt_reboot_test scripts.tests.route_application_test scripts.tests.udp_log_control_test scripts.tests.runtime_reconcile_test scripts.tests.rp1_qualification_test
python3 -B scripts/tests/controller_profile_entry_test.py
python3 -B scripts/tests/controller_build_profile_test.py
```

Compare the exact versions on the web and metapackage dependencies. Check that only core owns the executable and application companion. Extract into a fresh disposable Linux fixture using `dpkg-deb -x` and inspect vendor units, private helpers, modes, executable dependencies, and the web manifest. Never extract over a workstation or running station.

With the extracted core in an isolated Linux test container and no mounted devices, run the following from a read-only source mount. Use two fresh containers, one for each fixture. Both require a fixture machine ID. The provisioned case uses separate reader and forwarder accounts with private groups 62001 and 62002 and observer group 62010 containing only the reader. The tests select the simulated backend explicitly.

```sh
WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 python3 -B src/tests/history_observation_runtime_test.py /usr/bin/wsprrypi --linux-fixture unprovisioned
WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 python3 -B src/tests/history_observation_runtime_test.py /usr/bin/wsprrypi --linux-fixture provisioned
```

The Insights adapter belongs to WsprryPi. Packaged builds invoke `/usr/lib/wsprrypi/history_install.py` with the vendor unit under `/usr/lib/systemd/system`. The optional Insights runtime remains under `/opt/wsprry-history`. The reader connects to `/run/wsprrypi-observation/producer.sock`. The administrator drop-in at `/etc/systemd/system/wsprrypi.service.d/60-history-observation.conf` requires a matching activation receipt. Never copy a script-era command into a packaged service.

Inspect the actual configured and running commands again during installed qualification. Receipt and socket fixtures alone cannot establish service preservation, forwarding behavior, or delivery to the collector.

## Recheck a payload change

For a packaging-only change in a disposable builder with the same compiled inputs, advance the local changelog version and run `dpkg-buildpackage -b -nc -us -uc`. Use a fresh build for changed compiled inputs. Compare the architecture-independent packages byte for byte within each suite. Inspect both ELF binaries through `scripts.precompiled_binary.inspect` and check the armhf recovery executable with `go version -m` for `GOARM=6` and `CGO_ENABLED=0`. Inspect eager symbol binding with `LD_BIND_NOW=1 LD_DEBUG=bindings /usr/bin/wsprrypi --version` inside the fixture.

In a minimal target with refreshed suite indexes, use `apt-get -s --no-install-recommends install` with the matching local core and provider archives, then repeat with web and metapackage added. Repeat both with `--install-recommends`. Inspect every dependency error. Rejection leaves installation and lifecycle qualification open.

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
