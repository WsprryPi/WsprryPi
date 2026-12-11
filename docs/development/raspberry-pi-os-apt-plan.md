# Raspberry Pi OS APT implementation plan

After one-time repository enrollment, a Raspberry Pi OS station operator must be able to run `sudo apt install wsprrypi` on Bookworm or Trixie with either armhf or arm64 userspace and receive subsequent updates through ordinary APT upgrades. The operator uses the same command on every supported Pi. Track the package pair and the cutover in [issue #491](https://github.com/WsprryPi/WsprryPi/issues/491).

**Platform scope.** Every non-Pi installation keeps its existing setup script for installation, updates, and recovery until that platform is expressly migrated to its own native package system in separate work. This includes controller-only installations on Debian-family hosts. Keep those scripts and their release instructions available after the Pi cutover. Scope package-ownership checks to package-managed Pi stations. If shared installer code changes, exercise the affected non-Pi setup and update regressions, including controller-only dispatch.

## Phase status

Status: ▧ not started · ⏳ in progress · ✅ complete.

1. ▧ Establish ownership and safe transaction order · [Implementation prompt](raspberry-pi-os-apt-phase-1-prompt.md)
2. ▧ Qualify and release the RP1 provider first · [Implementation prompt](raspberry-pi-os-apt-phase-2-prompt.md)
3. ▧ Build WsprryPi packages and port provisioning · [Implementation prompt](raspberry-pi-os-apt-phase-3-prompt.md)
4. ▧ Migrate script-managed Pi stations · [Implementation prompt](raspberry-pi-os-apt-phase-4-prompt.md)
5. ▧ Qualify the signed candidate repository · [Implementation prompt](raspberry-pi-os-apt-phase-5-prompt.md)
6. ▧ Cut over Raspberry Pi OS station instructions · [Implementation prompt](raspberry-pi-os-apt-phase-6-prompt.md)

## 1. Establish ownership and safe transaction order

- Inventory the [installer](../../scripts/install.sh), uninstall and maintenance paths, package and source receipts, units, and data stores. For each item record its owner, installed path, ownership evidence, and disposition on migration, retry, remove, and purge. Include accounts, permissions, both SQLite stores, credentials, recovery records, Apache configuration, USB and shared picotool, support bundles, logging, history, I²C, sound, and RP1 integration.
- Define how unattended fresh installations receive web and provider choices before the first transaction. Identify the evidence for inherited choices on existing stations. Preserve explicit administrator policy on retry and upgrade. Refuse ambiguous ownership or conflicting evidence before replacement.
- Agree with the provider on recognition of both the legacy and packaged executable paths. Trace real APT transactions using the actual released legacy package. The outgoing provider's prerm can run before the incoming preinst, and application unpack can precede application configuration. Identify and prove an intervention point available through enrollment or installed software that checks maintenance, establishes required transmission inhibition, and obtains provider-owned recovery authorization before either package can disturb an active station.
- Gate provider publication on a transaction trace for provider-only, application-only, and combined updates. Include refusal and verify the protected files and recovery inputs survive. Supported migrations must work with the literal operator command. Keep an unsafe migration blocked pending resolution. See the [RP1 ownership and recovery contract](../rp1-gpclk-dkms-installation.md).

## 2. Qualify and release the RP1 provider first

- Implement the Bookworm DKMS cache check in the provider repository. Accept the expected regular copy of the kernel headers’ .config only after ownership, file safety, and byte equality checks. Test and preserve modified, unsafe, and unrecognized entries. Issue #491 records the passive ARM64 experiment and its limitations.
- Use positive Pi 5/CM5 identification, actual kernel ABI, matching headers, and compiler availability. On older boards and opted-out stations, configure successfully while keeping registration, builds, loading, and overlays inactive, including through later kernel hooks. Defer board effects in offline images and re-evaluate on the target. Preserve the distinction between passive package installation and managed runtime activation.
- Extend the provider lifecycle suite for stock Bookworm and rerun Trixie. Exercise both userspace architectures, identical reinstall, a second kernel and matching headers, hook-driven rebuild of both modules, upgrade from the released provider, removal, purge, missing prerequisites, and persistent opt-out. Include a provider-only upgrade with the legacy application installed.
- Set dependency bounds from passing results. Resolve the complete dependency set on all four targets with recommendations disabled and verify required build tools are present on RP1. Record the qualified provider version, source revision, package hashes, and results before releasing the independently owned provider. Record physical driver qualification separately from passive package tests.

## 3. Build WsprryPi packages and port provisioning

- Package the executable, UI, units, private helpers, recovery tools, and notices from one identified release. Build for both suites and architectures, retaining the ARMv6 hard-float baseline for Pi 1 and original Pi Zero. Require the qualified provider with a justified version bound and retain runtime interface checks.
- Install the executable under /usr/bin, vendor units under /usr/lib/systemd/system, private code and assets under suitable package-owned paths, administrator configuration under /etc, and mutable state under /var/lib/wsprrypi. Audit compiled defaults, helper lookups, Apache integration, provider checks, and effective service commands against the built manifest.
- Assign each provisioning operation to package payload, declared dependencies, or a retry-safe helper. Preserve web-disabled operation, custom Apache sites, maintenance availability, service masks and enablement, and reboot notices. Honor host service-start policy. Verify service/API readiness when startup is permitted and defer checks for offline images. Avoid nested APT transactions, source cloning, and application compiler or swap provisioning.
- Verify manifests, permissions, dependency closure, executable loading, service paths, fresh install, reinstall, and upgrade on clean Raspberry Pi OS images. Run affected application, installer, and provider integration tests.

## 4. Migrate script-managed Pi stations

- Capture a consistent baseline for application state and History, including committed SQLite WAL contents. Compare settings, schedule, frequency preferences, band assignments, populated history, device identity, owner authority, pairings, credential usability, and file permissions after migration. Exercise supported one-time INI import and its backup. Keep secrets out of test output. See the [SQLite data model](sqlite-data-model.md) and [installation and recovery behavior](../precompiled-installation.md).
- Retire only attributable legacy files. Verify shell executable resolution and systemd's effective ExecStart after handling /usr/local/bin, local units, masks, and administrator drop-ins. Preserve customized web sites, web-disabled stations, provider receipts, saved routes, and opt-out. Verify that upgrade leaves Transmit off while preserving the schedule and Enable on Boot preference. Include a station using another transmitter backend.
- Interrupt before unpack, after unpack, during configuration, and after SQLite admission but before restart. Test ordinary APT/dpkg recovery and retry. Retain compatible executable and recovery inputs once a state transition begins. Prevent older writers and automatic restart against incomplete state.
- Exercise remove, purge, and reinstall with populated fixtures against the ownership inventory. Preserve shared dependencies and documented operator data. Ensure the Pi installer, uninstaller, and updater recognize package ownership. Verify that refusals for incompatible identity, active maintenance, or unknown ownership preserve recoverability.

## 5. Qualify the signed candidate repository

- Publish complete compatible package sets before exposing new indexes. Provide signed suite and architecture metadata, scoped Signed-By enrollment, a verifiable key fingerprint, and a rotation procedure. Provide stable and explicit prerelease channels. Test dev, beta, RC, and final Debian version ordering, exact published version installation, and stable-channel isolation. Respect provider downgrade and recovery rules.
- Start from clean APT state in each Bookworm/Trixie × armhf/arm64 cell. Verify origin, suite, architecture, signature, and selected package versions. Exercise enrollment, the literal install command, reinstall, exact version, and ordinary upgrade. Reject unsigned or incorrectly signed metadata.
- Run the executable on ARMv6 and cover older non-RP1 and Pi 5/CM5 hardware, including mixed userspace and kernel architectures where supported. Repeat legacy migration, interrupted recovery, independent provider upgrade, and kernel update using the exact candidate package pair. Check service paths, retained data, both eligible modules, and inactivity on older or opted-out boards. Physical driver and service checks require an authorized target and procedure. No RF transmission is required.
- Record the repository snapshot, source commits, package versions and hashes, OS, userspace, board, kernel, commands, results, and which evidence came from images or hardware. Keep failed or unrun acceptance cases open.

## 6. Cut over Raspberry Pi OS station instructions

Promote the tested artifacts and verify enrollment and package selection at the public endpoint. Update the Pi release-body policy and operator documentation together for enrollment, installation, channels, exact versions, upgrades, migration, removal, and recovery. Keep pinned Pi installer instructions available through the validated cutover. Confirm the release still publishes each supported non-Pi setup script and its platform instructions. Coordinate separate authorization for publication and sibling documentation edits. Close #491 when the published package pair passes the documented Pi workflow.
