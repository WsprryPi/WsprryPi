# Development guide

WsprryPi's application, first-party web UI, and reusable components are ordinary content in one Git repository. Follow [AGENTS.md](../../AGENTS.md) and preserve the [component boundaries](../components/README.md), standalone tests, licenses, and attribution.

## Builds and safe validation

Run application tests from `src`. Inspect a target before executing it; the ordinary `make test` target can operate hardware. Installation, services, GPIO, transmissions, and other device operations require separate authorization.

On Linux with libgpiod C++ development headers, the hardware-disabled profile is:

```sh
WSPRRYPI_DISABLE_HARDWARE_ACCESS=1 make semantics-test SUDO=
```

The explicit subset for a non-Linux host or Linux without those headers is:

```sh
make semantics-test-portable SUDO=
```

This selects simulated-only coverage with ancillary GPIO disabled. It excludes tests requiring physical backend capabilities. Do not retry a known broken macOS C++ toolchain without explicit repair or local-build authorization. Use an identified Linux environment for affected C++ validation when needed.

Both semantics profiles run the Pi pairing tests. The core checks run with the other prerequisites. The integration checks run serially after those prerequisites finish because they exercise loopback connections, process lifecycles, and timeouts. To run just the pairing checks on a portable host, run these commands in order from `src`:

```sh
make pi-pair-semantics-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
make pi-pair-integration-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=
```

Read the [simulation contract](../simulated-backend.md) before exercising the application without hardware. The [Debian CI workflow](../../.github/workflows/debian-non-hardware.yml) defines the canonical unprivileged suite. Use [container builds](../container-builds.md) and the [station package checks](station-package-build.md) for artifact production. Building an executable does not qualify installation or RF.

On its selected branches, the non-hardware workflow starts with a lightweight change-classification job. It inspects the complete Git diff rather than GitHub's bounded path-filter list. Only ordinary documentation skips the full jobs: the root `README.md`, prose under `docs/` or `release_tools/`, and images/PDFs under `docs/`. Other paths, including Markdown in source or test directories, require full validation. The exact policy lives in `scripts/ci/change_scope.py`.

`AGENTS.md`, the support-bundle intake contract, distributed license notices, and protected fixture/evidence directories remain checked inputs. Mixed changes, executable bits, symlinks, submodule/type changes, and moves across the documentation boundary also require full CI. Pushes use a two-dot comparison; pull requests use the merge-base comparison. New branches, force pushes, empty or unavailable comparisons and classification failures default to full validation. Cancellation still stops dependent jobs. Run the focused regressions from `src` with `make ci-change-scope-test SUDO= CXX=true GPIOD_CPP_HEADER_AVAILABLE=0`.

Concurrency groups include the commit SHA so a documentation-only successor cannot cancel or replace an earlier code-validation run. Different commits can therefore validate concurrently; duplicate runs of the same commit retain cancellation. When documentation becomes a build or regression input, add it to the classifier's checked-input policy before relying on it in tests.

## Hardware-free controller build

The explicit controller build reuses the controller role and remote-management runtime with no physical or simulated local output. Build from `src`:

```sh
make -j2 debug BUILD_PROFILE=controller SUDO=
./build/bin/profiles/controller/wsprrypi_debug --version
make controller-build-profile-test controller-profile-entry-test controller-transmitter-boundary-test BUILD_PROFILE=controller SUDO=
```

The profile requires empty `BACKENDS`, `ANCILLARY_GPIO=0`, and no explicit `SI5351_TRANSPORT`. Unset a transport selected in the shell before building this profile. Ordinary transmitter builds retain their backend validation and default role. The controller executable requires `--controller-only` for normal startup; safe `--help`, `--version`, and `--list-backends` do not construct a transmitter. An empty backend listing is intentional. Legacy transmitter run, debugger, install, and uninstall targets refuse this profile before building or operating an ordinary transmitter alias.

Controller objects, generated headers, link maps, license notices, and executables use isolated `controller` paths. Its artifact does not replace the ordinary `build/bin/wsprrypi` or `build/bin/wsprrypi_debug` aliases. The explicit `scripts/controller_sources.mk` manifest admits sources. Parent no-output adapters refuse local transmitter, PPS capture, and RP1 route operations; the controller excludes the local transmitter runtime while retaining shared identity and private-state validation.

The [controller browser route inventory](controller-browser-routes.md) records the role bootstrap, navigation, HTTP methods, WebSocket commands, and hardware-free browser checks.

Controller installation, native service lifecycle, browser behavior, and Pi/Pico software integration passed on Ubuntu 26.04 arm64, macOS 27 on Apple silicon, and Windows 11 x64 build 26300. The [platform matrix](controller-qualification.md#integrated-acceptance) records the accepted bundles, native results, and separate distribution and hardware qualification gates.

Run the Linux startup audit in an explicitly authorized, isolated native amd64 or arm64 environment with a private OS home, hidden host service sockets, and an unprivileged account. The isolation launcher is `scripts/tests/controller_native_namespace.sh`. The audit in `src/tests/controller_profile_production_test.py` exercises the actual binary and host identity, checks empty enrollment and restart, verifies refusal of local operations, and inspects syscall traces. Keep the audit isolated from interactive home directories and live transmitters.

## Production application and browser regressions

The Linux application regression builds the current source with the explicit simulated backend and ancillary GPIO disabled. It starts the explicit simulated backend in a private network namespace, verifies one-time migration and refusal of invalid source configuration through the actual application, and runs finite browser-read profiles with synthetic schedule time. A separate frontend serves reads, which must preserve the SQLite/WAL image, retired source backup, and exposed configuration. It opens no transmitter device and supplies no RF qualification.

```sh
make -C src production-browser-regression-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO= TEST_NETNS_RUNNER="sudo unshare --net"
make -C src tls-observer-test SUDO=
```

The TLS observer regression uses fresh loopback certificates, concurrent local streams, and strict validation of record identity, ordering, partial writes, and corrupt/truncated input. Both historical observer record formats remain accepted explicitly. The production network CI lane runs these checks and the rendered USB profile editor, including preserved explicit connection values, management-only selection, logging refusal feedback, and desktop/mobile light/dark layouts.

Both production network and USB pairs exercise all four GPIO drive strengths and a byte-identical Pi management producer from revision `411883266bfe4bcbf845b3b8f1caabd74851c23e`, before drive-field support. The checked fixture's hash and provenance are verified before execution. Engineering TLS and USB accept its complete-station Save while preserving the separate drive setting. Consumer-Radio refuses its profile-owned station writes without changing Pico journal bytes, generation, or cursor and preserves drive during valid unrelated saves. Invalid strengths must fail without mutation. The USB CI invocation sets `WSPRRYPI_GPIO_DRIVE_REQUIRED=1`, so missing drive support cannot silently bypass these cases. These checks establish software interoperability, not physical pad current or RF output. Installed-journal resume checks and hardware probes remain explicit opt-in tools.

### Support bundle case isolation

Run these regressions from the repository root on Linux with `age`, `age-keygen`, and the browser test dependencies installed. The [private intake contract](../support-bundle-private-intake.md#local-creation-review-and-finalization) defines the job boundary.

```sh
make -C src -j4 BACKENDS=simulated ANCILLARY_GPIO=0 SUDO= support-bundle-job-manager-test support-bundle-http-test support-bundle-private-artifact-test support-bundle-age-roundtrip-test ci-support-lifecycle-test
(cd WsprryPi-UI && node tests/support_bundle_ui_test.js && node tests/support_intake_ui_harness_test.js && node tests/support_intake_ui_integration_test.js)
```

The support case isolation regression retains a completed issue case while a second case without GitHub downloads a different archive. The loopback routes must withhold the second encrypted file and receipt until their own prerequisites pass. Check the returned bytes, hashes, case and artifact IDs, issue association, and PIN submission. The manager tests also cover competing requests, failed admission, late completion, deletion, and expiration. The browser uses simulated upload responses. These tests neither send diagnostics nor authorize intake activation.

### Browser consent isolation

Browser consent isolation has separate [operational qualification](https://github.com/WsprryPi/WsprryPi/issues/494). Review the [browser regression](../../WsprryPi-UI/README.md#support-consent-regression) against the integrated revision before returning the result to Support Inbox. Activation requires a separate decision.

### Shared support uploader

Install the matched backend, Maintenance assets, and root-owned `support_upload.py` beside the collector under `/usr/lib/wsprrypi` for the station package. The backend invokes `/usr/bin/python3 -I -S` with a private input channel. Python 3 with SSL, the system CA trust store, and the existing age dependency are required. The existing Apache support proxy covers submission. No new service or listener is required. The [standalone package](../../support/dropbox-issuer/README.md) includes its own copy of the same source.

Run the case isolation tests above. In a fresh disposable Debian build container with networking disabled, only synthetic data, the candidate at `/work`, the compiled HTTP test, and Debian age installed, run the following from `/work`. The offline fixture requires an empty helper destination and writes a test double there only inside that container.

```sh
python3 -B debian/test_package.py
python3 -B support/dropbox-issuer/client_test.py
python3 -B scripts/tests/support_upload_offline.py
```

Verify one local POST from a non-secure LAN test origin, status-only polling, no external browser requests for direct submission, and a fresh invitation case for follow-ups. Require both provider hashes for success. Test loss of the response, denial, stale policy, interrupted delivery, and modified files without consuming real allowances. Preserve both operator downloads for reconciliation.

## Maintained contracts and tools

- [Station packaging](station-packaging.md), [package builds](station-package-build.md), [acceptance](station-package-acceptance.md), and [archive signing and recovery](apt-signing-recovery.md).
- [Pairing provider](pairing-provider.md) and [remote write recovery](remote-write-recovery.md).

- [Native execution plans](../execution-plans.md), [Pico management](../pico-management.md), [scheduling](../device-scheduling.md), [status/recovery](../configuration-output-recovery.md), [USB management](../pico-usb-management.md) and [network transport](../pico-network-management.md).
- [Pico configuration compatibility](../pico-configuration-compatibility.md), [browser API](../browser-management.md), [Pi authority](../pi-management.md) and [Fleet](../managed-devices.md).
- [RP1 installation](../rp1-gpclk-dkms-installation.md), [provider acceptance](../rp1-provider-acceptance.md), [qualification metadata](../rp1-qualification-metadata.md) and [Si5351 support limits](../si5351-support.md).
- [Installer/support tools](../../scripts/README.md) and [maintainer runbook](../../release_tools/WsprryPi%20Full%20Regression%20Test%20Runbook.md).
- [Release artifact preparation](../../release_tools/Build%20Orchestration.md) and [calibration authority and scope](../../release_tools/Calibration%20Scope%20Decisions.md).

## CI ownership, synchronization, and build reuse

The non-hardware workflow runs scope admission, simulated macOS and native Si5351 checks on Apple silicon, strict Linux I2C, GCC release builds, Debian full validation, and the production network and USB software pairs. Each platform, capability, and carrier check provides evidence for its own test configuration.

The scope job resolves the selected Pico revision once. Both carrier jobs require and verify that immutable revision before building. The default companion is the committed Pico revision in the vendored control contract's provenance. Regenerate the vendored contract from the committed Pico candidate when updating the pair. Manual dispatch accepts an explicit `pico_ref` override. The network job also checks out its pinned Mbed TLS dependency, and Debian verifies the pinned RP1 provider. Missing, malformed, or mismatched source selections fail without substituting another checkout.

`make ci-focused-state-test ci-network-policy-test ci-support-lifecycle-test SUDO=` runs the focused parent state, network policy, and support lifecycle owners. `make ci-installer-offline-test SUDO=` runs the offline installation owners. Their workflow execution retains the named syscall traces and final fail-closed hardware-access audit. The audit covers those named processes, not every program or physical hardware behavior. `scripts/tests/ci_execution_graph_test.py` checks execution ownership and source-selection refusal; `scripts/tests/network_build_test.py` exercises real compiler input changes, failure and recovery.

Tests establish readiness and completion through acknowledgments, held transactions, actual lock contention, parser state or terminal results. Operation deadlines, bounded failure guards, logical test clocks, and observed duration have separate purposes. A sleep or absence of a marker does not prove entry into a race or completion of cleanup. Preserve the primary failure and secondary cleanup errors, retain ownership of unreaped children, and refuse reuse while cleanup remains unresolved. Fixed-delay manual fixtures are not ordinary-CI timing qualification.

The UI browser fixtures share CDP/startup/HTTP and owned-process primitives in `WsprryPi-UI/tests/browser_harness.js` and `browser_fixture_process.js`. Their fault checks run with `node --test tests/browser_harness_test.js` and `node tests/browser_fixture_process_test.js` from `WsprryPi-UI`. Scenario assertions and production carrier adapters remain independent of the shared plumbing; the dependency-free USB lane must not acquire an undeclared browser package.

Compatible network test binaries share object compilation through `scripts/network_build_rules.mk` and `scripts/build_identity.py`. Reuse depends on compiler-selected inputs, flags, toolchain, dependency contents, and output identity; missing or unstable identity refuses reuse. Required test executables still run on unchanged builds. Different architectures, profiles, source revisions, and cryptographic contexts do not share artifacts without equivalent input identity. Build budgets respect the parent jobserver and available resources.

Software checks do not qualify physical USB, installation, services, GPIO, transmitter timing, or RF. Native inventory delays and historical tracer failures without a demonstrated cause remain diagnostic limitations; a later successful run alone does not establish a repair. Keep manual/component entry points and recovery assets unless their present duties and equivalent replacements are established.

The production TLS pair uses a logical UTC epoch advanced by one monotonic clock; it does not repeatedly correlate independently sampled host wall/steady clocks. Its future scheduled-job case selects a full UTC second at least 60 seconds ahead. The actual Pico dry-run engine retains its UTC-second launch window and 1-ms uncertainty policy. `pico_execution_fixture_clock_test` checks exact projection, a valid start, and narrow-window, late-start, and inconsistent-clock refusals without sleeping. Host results do not qualify UTC accuracy or physical launch timing.

The USB pair lane uses the named Ubuntu 24.04 runner's installed CMake, Python, Node, C++ compiler, Make, and OpenSSL development tools. It checks executable availability, records tool identities and OpenSSL flags, then performs the actual CMake configure, compiled endpoint/client builds, and production pair checks. Missing or unusable tools fail the lane; setup does not silently install alternative CMake or Node packages. These image tools are inventoried inputs, not a claim of byte-reproducible system libraries.

## SQLite, local control, and recovery

The [SQLite data model](sqlite-data-model.md) diagrams both application state and Pico History receipts. Regenerate it when either store’s schema changes.

The [storage and process contract](sqlite-storage-contract.md) describes authoritative settings, one-time migration, private owners, separated services, and platform boundaries. The [local control guide](../../src/application_control/README.md) documents advanced settings and diagnostics. The [recovery guide](../../src/application_recovery/README.md) documents the shared CLI/Maintenance engine, encrypted archives, explicit confirmation, computer moves, and destination-review holds. `make recovery-integration-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=` runs the bounded actual-process role, relocation, round-trip, listener-override, and crash matrix. Browser checks use the separate `recovery-maintenance-browser-test` and `recovery-maintenance-controller-browser-test` targets with the existing local browser harness.

## Work and cleanup

The [release punchlist](../../release_tools/Release%20Punchlist.md) is the selected work authority.

Follow the [repository and work-harness cleanup instructions](repository-cleanup-prompt.md) for an explicit cleanup request. Inventory exact deletion, rewrite, retention, and hold decisions first. Preserve current dependencies, active work, and recovery assets; retire obsolete prompts and evidence without creating an archive.

## UDP logging

The [UDP logging contract](udp-logging.md) describes the worker package, export-safe journal projection, independent installation status, and finite tests. The linked Pico qualification record identifies successful production pairs, physical acceptance, and restoration; the combined backlog tracks coordinated publication.
