# Installing a precompiled executable

The installer selects the newest published executable for the selected source branch and the Pi's OS/userspace architecture by default. Published prereleases are eligible when their executable branch matches. The release target identifies the branch when it names one; a published `publication-manifest.json` identifies the executable branch when the release target is a commit SHA. Supporting files still come from the selected application checkout or branch.

If no compatible published executable exists for that branch, the installer builds from source. A release lookup or validation failure stops installation rather than silently compiling. An explicit `--binary-source build`, `--release`, or debug build override requests compilation. Explicit local and tagged-release choices remain available through `--binary-source local` and `--binary-source release`.

To force a source build from a checkout:

```sh
sudo ./scripts/install.sh --binary-source build
```

To use an existing executable, select `--binary-source local`. Only the executable is required; no sidecar, source fingerprint, or matching Git commit is needed.

Run from the intended application checkout to select its supporting files. Outside a checkout, including `curl | sudo bash`, supporting files come from a private temporary checkout of the selected branch. The same entry point supports fresh installation, identical reinstall, and upgrade. Temporary sources are removed when the installer exits. An existing `~/WsprryPi` checkout is preserved and does not select the streamed installer's supporting files.

```sh
rm -f ~/finished
sudo ./scripts/install.sh --binary-source local --binary-path /home/pi/wsprrypi && touch ~/finished
```

Without `--binary-path`, local mode reads `wsprrypi` from the invoking user's home directory. The installer copies it into temporary staging and leaves the original file untouched. Use trusted WsprryPi executables.

## Supported targets and checks

The binary matrix is Bookworm and Trixie, each with ARMv6 hard-float and AArch64 builds. The installer checks the host OS release and Debian userspace architecture, then the executable's ELF architecture, floating-point ABI, dynamic loader, and runtime libraries. The ARMv6 build serves supported 32-bit Pis, including Pi 1A+ and the original Pi Zero. AArch64 serves supported 64-bit installations. Kernel bitness alone does not select the binary.

After dependencies are installed, library and symbol resolution and the executable's `--version` response are checked without root privileges, before replacing the installed executable. These checks do not qualify RF operation. The installer does not compare the executable with the checkout's commit.

The initial notices identify the selected release and make clear when the executable version is still pending validation. A source build from an existing checkout identifies its source version; a streamed source build waits for its checkout. After a successful installation, the summary reports the captured version used in the installation and service metadata. For precompiled installations, this is the executable's validated version, which can differ from its release tag or the supporting checkout. Dry runs do not report an installed version.

## Dependencies and resource use

Runtime packages are separate from application build packages. Precompiled mode installs runtime libraries and inspection tools, omits application compilers and development headers, and skips application compilation, build-resource reporting, and temporary build-swap preparation, including when the RP1 driver is selected. A compatible installed picotool is reused; otherwise the installer downloads the matching prebuilt picotool package, verifies its checksum and file inventory, and installs its executable and support files. Picotool installation never invokes a compiler or falls back to building from source. Existing development packages are not removed. Pi 5-family RP1 driver preparation retains its separate build requirements.

The normal APT handler installs Git, runtime packages, and inspection tools before RP1 planning or artifact preparation. After artifact inspection identifies additional runtime packages, the same handler installs those packages without repeating the index refresh or dependency-repair transaction. Invalid artifacts can therefore be rejected after baseline dependencies have been installed; the installed executable remains unchanged.

Executables built with DNS-SD support use the Avahi runtime libraries `libavahi-client3` and `libavahi-common3`. The installer includes `libavahi-client3`; its package dependencies provide `libavahi-common3`. Avahi development headers are needed only when building from source.

All four repository container recipes install `libavahi-client-dev`. Container builds require `pkg-config` to find `avahi-client` before compilation and require the executable to directly link both Avahi runtime libraries. The exported `elf-dynamic.txt` records these dependencies. A missing dependency fails the build; it does not silently produce a binary without DNS-SD discovery. Generic source builds retain their optional Avahi support. These checks validate build capability and library dependencies, not live discovery or RF operation.

SQLite 3.31 or newer is required through `libsqlite3-0`; source builds also require `libsqlite3-dev`. Recovery uses an embedded, checksum-pinned age helper, not a runtime Go installation, and fixed Python modules packaged from the selected checkout. The independent maintenance service remains available with `--no-web`. Apache/PHP continue serving assets and proxying HTTP/browser WebSockets to `wsprrypi-web.service`; the backend owns state and transmitter/device control.

Web packages are installed unless `--no-web` is selected. Optional RP1 GPCLK DKMS installation still requires its own compiler, kernel headers, DKMS tools, and build-resource checks, even with a precompiled application.

The executable is staged before service interruption and published by an atomic rename. An active or unavailable maintenance job prevents executable replacement. Idle maintenance and browser services stop before their executable or modules are replaced. Before SQLite state admission begins, a failed later step can restore the previous executable and service state. Once a SQLite transition is established or incomplete, the installer retains the compatible executable, previous binary backup, and recovery state and withholds automatic service restart; rerun the installer to finish setup. It never runs an older writer against incompatible state. Supporting files and package changes are not rolled back. Actual installed service recovery requires separate qualification.

An upgrade preserves supported settings, WSPR frequency preferences, band-selector assignments, and current owner authority. Existing INI input is imported once into private SQLite state and retired to its original migration backup. Later starts and upgrades use the database without an INI projection, merge, or fallback. Retired `GPIO.Use NTP` input follows the existing clock-estimate migration rules; a valid explicit canonical value takes precedence. Failed validation or publication retains recovery state and refuses automatic replacement with defaults. See the [storage/process contract](development/sqlite-storage-contract.md) and [encrypted recovery guide](../src/application_recovery/README.md).

## First native scheduling policy installation

The first startup with the native scheduling policy holds the previous local scheduler before new work can be admitted. After native output quiescence and verified local ownership, the application uses its existing migration transaction to retire the previous schedule and save native scheduling disabled. Maintenance reports **Migration completed; schedule disabled pending review.** Review the saved policy and explicitly enable it when ready. Transmit permission and boot behavior remain separate.

Durable scheduling authority records make this a one-time handover. Reinstalling or restarting preserves a verified native schedule's current enable state. An explicitly restored previous local schedule remains a separate reviewed restoration. Unknown output, incomplete controller inventory, or unresolved work prevents automatic migration and keeps recurrence held; preserve the records and resolve the reported recovery condition. Existing remote authority and independent schedules remain with their owners; installation does not adopt or dispatch them.

## Explicit Beta release downloads

For 4.0 Beta 1, clone the exact application tag first to select matching supporting files. Follow the [versioned Beta installation guide](https://wsprry-pi.readthedocs.io/en/v4.0.0-beta.1/Install/beta1.html) for architecture/OS selection, independent checksums, dependencies, and recovery. Run from that tagged checkout:

```sh
rm -f ~/finished
sudo ./scripts/install.sh --binary-source release --release-tag v4.0.0-beta.1 && touch ~/finished
```

The installer downloads one asset named `wsprrypi-<cpu>-<release>` from the selected GitHub release, where `<cpu>` is `armv6` or `aarch64` and `<release>` is `bookworm` or `trixie`. This selects the executable only; normal installer branch selection controls supporting files. A missing or incompatible asset fails the installation without falling back to compilation. Release download support performs a checksum comparison when automatic selection supplies the published manifest or GitHub asset checksum. An explicit tagged-release invocation without an expected checksum retains its existing validation behavior. To install independently checked bytes, use the guide's local-binary procedure. Beta public-download verification is tracked in the [release evidence](../release_tools/4.0.0-Release-Evidence.md); draft or dry-run checks alone do not establish public availability.

`--dry-run` performs no downloads, package installation, executable replacement, or service changes. A local executable receives a basic ELF check; dependency and version checks wait for a real installation.

Automatic selection resolves the release before build-resource estimates and package selection. A selected executable skips application compilation, its time/parallelism estimates, and application build dependencies. Optional RP1 provider preparation remains separate. Dry runs do not query release metadata or download executables; they report that release availability and any source-build fallback remain unresolved.

Successful full uninstall removes the default installer log and attributable application/provider state after native removal succeeds. Operator checkouts, custom log paths, modified, or unknown files, and shared dependencies remain outside that removal. Shared picotool is installed under `/usr/local/lib/picotool`; a verified legacy copy is relocated there before application cleanup.
