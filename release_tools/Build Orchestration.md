# Release artifact preparation

For Raspberry Pi OS stations, build [Debian packages](../docs/development/station-package-build.md) and follow the [distribution procedure](../scripts/apt/README.md). Keep standalone build exports distinct from the station repository.

## Required release opening

For APT station releases, use the [current prerelease opening](Prerelease-Notes.md) as the model. Begin with Install or update. Disclose enrollment, mandatory conversion, retained settings, scheduling, and interruptions before the single matching bootstrap command. Verify its exact tag and branch, suite-specific Debian versions, and ordinary APT update instructions. A rerun preserves existing APT ownership. Publish only current station commands. Keep non-Pi procedures intact.

Before switching instructions, verify both signed suites, the release tag, the devel installer and helper digests, and the [non-Pi entry points](non-pi-installation-inventory.md). Check the rendered release body after publication. Match future releases to their actual suite versions and channel. Never promote a candidate through stable instructions.

## Standalone engineering builds

WsprryPi provides four container build commands for producing standalone, dynamically linked executables. The commands export locally; they do not create tags, upload assets, or publish a release. The [release punchlist](Release%20Punchlist.md) governs selected release work and acceptance gates. Publication requires its own authorization.

## Source and version identity

Build a release candidate from a clean checkout at an accepted full commit. Record the commit, tree, branch or detached state, supporting-source identities, and selected version before building. Keep the source fixed while producing the complete target set.

Set `RELEASE_VERSION` to the reviewed SemVer without the leading v. An unpublished candidate can supply this identity without creating a tag.

```sh
./scripts/build-aarch64-trixie-container.sh /absolute/new/output --release-version "${RELEASE_VERSION:?}"
```

Each wrapper accepts the same version option. Embedded metadata retains the actual commit and dirty state; the option does not make a modified checkout clean. Follow the [container build contract](../docs/container-builds.md) for prerequisites, all four commands, isolated output directories, and export checks.

## Target and asset identity

| Build target | Release executable name |
| --- | --- |
| ARMv6 Bookworm | `wsprrypi-armv6-bookworm` |
| ARMv6 Trixie | `wsprrypi-armv6-trixie` |
| AArch64 Bookworm | `wsprrypi-aarch64-bookworm` |
| AArch64 Trixie | `wsprrypi-aarch64-trixie` |

The wrappers export each executable as `wsprrypi` in its own target directory. For historical standalone releases, the asset names above are the installer's download contract, not an upload operation performed by the wrappers. Preserve each export's checksum, build metadata, target/OS identity, ELF attributes, resolved dependencies, package inventory, and build-image identity. Verify the complete matrix against the accepted source and version. ARMv7 `armhf` is not the ARMv6 baseline.

Keep generated executables and build evidence outside tracked source. Do not amend the accepted source commit to include binaries or move a tag after building. A changed source requires a new candidate identity, affected builds and acceptance checks. Resolve a release tag explicitly through `refs/tags/<tag>` and verify its commit against the accepted candidate before any separately authorized upload or publication.

## Acceptance and publication boundaries

Build and dependency inspection establish artifact properties, not target installation, service, GPIO, timing, or RF correctness. See [station package checks](../docs/development/station-package-build.md). Live installation requires separate authorization.

## Picotool release packages

Picotool is built by the maintainer in the same four userspaces as WsprryPi, using each target's existing digest-pinned base image and the signed Raspbian Trixie upgrade for ARMv6. `scripts/build_picotool.py` reads both source commits from the reviewed `--inputs` file (default `config/picotool-release.json`) for checkout and provenance, enables USB support, and exports the executable, its required support data, and upstream notices. This separate tool build does not rebuild or reidentify an existing WsprryPi executable. APT installs picotool independently of WsprryPi.

```sh
python3 -B scripts/build_picotool.py armv6-bookworm dist/picotool/exports/armv6-bookworm
python3 -B scripts/build_picotool.py armv6-trixie dist/picotool/exports/armv6-trixie
python3 -B scripts/build_picotool.py aarch64-bookworm dist/picotool/exports/aarch64-bookworm
python3 -B scripts/build_picotool.py aarch64-trixie dist/picotool/exports/aarch64-trixie
```

Each absent or empty export directory receives `picotool-<target>.tar.gz`, an exact file inventory, ELF and dependency evidence, package inventory, pinned source identities, and the build-image identity. After compilation, version/help checks run in that exact image with no network, no elevated capabilities, a read-only filesystem, and an unprivileged user. ARMv6 exports must retain ARMv6/VFPv2 hard-float attributes. These checks do not access a Pico or qualify firmware programming.

For each target, review the exported `package.json` and source identities against the authenticated inputs for that build. Use the same reviewed source identities for packaging. Follow the [Debian package checks](../docs/development/station-package-build.md#build-and-check-picotool). A compatible installed tool can upgrade independently. No WsprryPi release tag is required.
