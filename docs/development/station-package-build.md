# Station package development

These unsigned packages are for isolated qualification. The [acceptance tracker](raspberry-pi-os-apt-phase-1-results.md#phase-3-local-package-qualification) records dependency checks and remaining station tests. Keep the existing station installer and controller workflows in use.

## Choose where to build

Use local builders for routine iteration. Reserve the full GitHub matrix for clean candidate verification and test the downloaded artifacts in isolated guests. The [candidate workflow](../../.github/workflows/station-package-candidates.yml) currently runs automatically on matching pushes to `codex/apt-packaging`. Batch changes before pushing. The armhf builds use ARMv6 emulation on GitHub ARM64 runners. Local caches can save setup time, but equivalent clean builds have not been timed side by side.

## Build a local candidate

Use an unprivileged user in the matching Bookworm or Trixie builder. Start with the build stage of the repository's `containers/aarch64-<suite>` or `containers/armv6-<suite>` recipe and install debhelper 13 and fakeroot alongside the normal build dependencies. Use Raspbian armhf for ARMv6. The build needs access to the pinned application build inputs including the private recovery toolchain. Inspect untracked files first. Use a private output directory outside the checkout.

```sh
git status --short --branch
python3 -B scripts/build_station_debs.py --output "$HOME/station-debs"
python3 -B scripts/build_station_debs.py --output "$HOME/station-debs" --debug
```

The tool copies tracked and nonignored untracked sources into a disposable local clone. It rejects symlinks. A locked sequence in the output root orders versions for that builder. Reuse the same root. Each successful build records the branch, commit, input digest, dirty indicator, profile, suite, and hashes in `manifest.json`. The tool never installs packages or modifies APT holds. Do not bypass enrollment to install a candidate.

## Install or hold a developer build in an isolated station

Build as a normal user and review the manifest. Keep the original checkout for source-level debugging. Debug core includes `/usr/lib/debug/usr/bin/wsprrypi.debug` and the executable carries its GNU debug link. Use the manifest version verbatim. Local builds share one output directory per builder. Its locked `.sequence` reserves a number even if a build fails. Preserve this file and do not reuse a version across separate builders.

For the private qualification feed, include the three matching packages and the supported dependencies in the enrolled, authenticated index. Refresh that index first. Installation by loose file path would bypass the required source selection. Use the enrollment helper installed during guest setup. Use `full` for the metapackage, core, and web, or `core` for a headless station. Keep the existing profile and channel. The command requests the exact local version and never requests removal, downgrade, or an override of administrator holds.

```sh
tool=/usr/local/lib/wsprrypi-apt/enrollment.py
version=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$BUILD/manifest.json")
sudo python3 -EsB "$tool" developer-install --profile full --version "$version"
```

The default install leaves holds alone. Append `--hold` to request holds after successful installation, or use the separate commands below. Only the installed application packages are eligible. Existing holds stay with their administrator. The provider, picotool, OS, and kernel are outside this operation.

```sh
sudo python3 -EsB "$tool" developer-hold --profile full --version "$version"
apt-mark showhold
sudo python3 -EsB "$tool" developer-unhold --profile full --version "$version"
```

The private record at `/var/lib/wsprrypi-apt/developer-holds.json` identifies the holds added by the tool. A changed dpkg status file, even after unrelated package activity, can make ownership ambiguous. Automatic release then refuses to change selections. Review current versions, the record, and independent administrator decisions before resolving the holds manually. Never delete the record as a shortcut to releasing a hold. Returning to an official package version requires separate compatibility and recovery checks.

For qualification, run `python3 -B scripts/tests/station_developer_test.py` in each unprivileged Linux builder. Use separate disposable systemd overlays for `dev-core` and `dev-full` with the provisioning fixture below. Supply the earlier debug build in `/input/debug` and the later release build in `/input/release` in place of `old/` and `new/`. Require the expected debug symbols, exact installed versions, preservation of administrator holds, refusal of a held upgrade and a downgrade, selective release, and refusal after an administrator unholds and re-holds the same package.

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

Use the disposable systemd setup below with [the Insights guest checks](../../scripts/tests/station_insights_guest_test.sh) alongside the provisioning script on the read-only input disk. Supply `station.ini` from `config/wsprrypi.ini` with valid fixture call sign and locator, transmission off, and boot scheduling disabled. Run `insights-alone` on all four targets. The fixture imports only the guest's WsprryPi test configuration. It selects the simulator with a temporary unit override after initial installation and clears the RP1 startup hooks that reject the test-only command.

On arm64, run `insights-off` and `insights-on` in independent fresh guests. Supply the station archive from [the pinned policy](../../config/history-station.json), the same revision's `tests/` tree for the software capture, and an offline `wheels/` directory for the guest Python version, including build dependencies. Require the pinned digest before installation. Use only the guest's disposable CA and token. The off case explicitly disables an enrolled station before package replacement. The on case keeps the collector endpoint offline until after replacement and validates the delivered records and producer checkpoint with a guest-local HTTPS receiver. This receiver does not exercise collector storage or queries. No Insights migration or shared collector installation is involved.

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

## Check station provisioning in systemd guests

Use [the destructive guest fixture](../../scripts/tests/station_provision_guest_test.sh) only in disposable QEMU virt guests with systemd as PID 1, no network adapter, no device passthrough, and a private writable overlay per scenario. Boot Raspberry Pi OS Lite with matching suite indexes, cached dependencies, dpkg-dev, GnuPG, and a dedicated `check.target` that mounts the read-only input disk and runs the test as root. Keep normal multi-user startup out of this target. Set `root=/dev/vda systemd.unit=check.target round=1` on the kernel command line. Mount `/dev/vdb` at `/input` with the test script, `scripts/apt_enrollment.py` at its root, the pinned provider and matching picotool packages, and the lower and candidate station package sets in `old/` and `new/`. The fixture binds a synthetic Pi identity over the guest device tree and signs its local file feed with a disposable key.

Run the following inside the guest, once for each of `live`, `mask`, `deny`, `upgrade`, `retry`, and `offline`. Use the dpkg architecture (`armhf` or `arm64`) and suite (`bookworm` or `trixie`). Require a zero exit status and the final PASS marker. Preserve the serial log and power down after each invocation.

```sh
bash /input/station_provision_guest_test.sh --disposable-guest "$scenario" "$suite" "$arch"
```

For `offline`, keep the same writable overlay across three boots and advance `round` to 2 and 3. Require `PASS-deferred`, `PASS-resume`, and `PASS-final-boot` in order. This exercises an already enrolled, machine-ID-bound fresh image with service starts denied, `SYSTEMD_OFFLINE=1`, and no visible `/run/systemd/system` during package installation. The test starts the enabled unit explicitly after injecting board identity. An unsafe sound configuration interrupts setup after the boot file update. The next start must finish setup and preserve the reboot request. The third boot must leave the completed settings and administrator edits untouched. This fixture does not cover cloning an unenrolled image or booting actual Pi firmware.

Live installation respects service masks and host start policy. The web profile checks the configured local listener and the Apache proxy when available and permitted. Core-only installation checks maintenance and daemon operation independently of the web endpoints. Upgrades must preserve local service choices and refuse protected replacement when maintenance cannot confirm readiness. Resolve the reported cause of a configuration failure before retrying with `dpkg --configure -a` inside the guest. Keep unrelated failed units and reboot requests intact.
