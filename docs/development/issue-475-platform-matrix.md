# Controller platform qualification

## Slice 5 integrated acceptance

Controller-only installation is qualified on Ubuntu 26.04 arm64, macOS 27 on Apple silicon, and Windows 11 x64 build 26300. All #475 acceptance gates passed. The issue is marked **Ready for Release** and remains open to track release notes. [Issue #475](https://github.com/WsprryPi/WsprryPi/issues/475) · [Native installer PR #483](https://github.com/WsprryPi/WsprryPi/pull/483) · [Integrated acceptance PR #484](https://github.com/WsprryPi/WsprryPi/pull/484)

### Native installation and recovery

Each host passed clean installation, service stop/start, rejection of an incorrect bundle checksum, encrypted browser backup, update, rollback, automatic service startup after reboot, uninstall, and reinstall. Controller identity and the encrypted backup checksum survived rollback and reinstall. Uninstall removed the installed programs and services and preserved private state and rollback assets.

| Qualified profile | Native evidence | Local archive and evidence directory under `src/build/issue-475-slice-4/` |
| --- | --- | --- |
| Ubuntu 26.04 arm64 | Ubuntu 26.04.1 on the `ubuntu-arm64` UTM guest. The install verified separate backend and browser users, constrained maintenance privileges, Apache’s worker identity, private state isolation, and udev rule syntax. | `ubuntu26-arm64-qualification/` |
| macOS 27 on Apple silicon | macOS 27.0.1 on the local host and 27.2.1 on the `macos-arm` UTM guest passed with the same archive pair. The install verified four launchd service identities, private state isolation, the packaged UI, and browser origin checks. | `localhost-qualification/` and `macos27-arm64-utm-qualification/evidence/` |
| Windows 11 x64 build 26300 | Windows 11 Pro on ECM-mule passed with the MSVC 19.51 build. The install verified four virtual service account SIDs, private state access, packaged Apache and PHP, same-origin management, and zero local output. | `windows-x64-qualification/` |

Native lifecycle results apply to the six archived base and update bundles. All six passed their recorded SHA-256 checks. Their version metadata identifies the frozen checkout with uncommitted changes based on `2c91923e04438d6c584e176093126fa6b112f60e`. Their manifests match the accepted merge tree’s controller build and UI input fingerprint, `a3f5cf771cc49bd9754d83abc2ff01ed71d23e80ff820f9d090586531726703b`.

### Software and operator acceptance

All 31 merge CI jobs passed on WsprryPi `5d7d748ad30ccf006e3ccdcf1a43543ba2c9c4e7` with WsprryPico `0ea040bcf90b28f74aa2fb9381e37613fc2d484c`. The merge tree matched the tested PR head `0a21981954eac5798002ed58e0f08046de912a6c`. Coverage included Linux hardware-disabled semantics and cleanup, Debian installer checks, macOS portable semantics and native recovery, Windows native components, the production browser, and both production Pi/Pico software carrier suites. [Merge CI](https://github.com/WsprryPi/WsprryPi/actions/runs/46140445486) · [Non-hardware workflow](../../.github/workflows/debian-non-hardware.yml)

- On Ubuntu, both archived executables passed unprivileged, loopback-only startup with zero output backends. The audit verified empty enrollment, competing-instance and local-route refusal, identity-preserving restart, and recovery from occupied listener ports. System-call traces showed no forbidden device access.
- On macOS, the packaged UI passed controller-role admission, refusal of local actions and foreign origins, keyboard operation, and desktop and mobile checks in both themes. On Windows, the restricted native runner passed service, proxy, WebSocket restart, and production network and software USB peer checks. [Controller browser route inventory](controller-browser-routes.md) · [macOS 27 controller-host qualification](https://github.com/WsprryPi/WsprryPi/actions/runs/45441599007/job/138615401909)
- Two simulated targets each completed two recurring occurrences after the controller and browser services closed. Reconnection preserved execution and reservation records without replay. The prerequisite #473 records identify the earlier accepted source pair and autonomy evidence. [#473 integrated acceptance](issue-473/phase-8-acceptance.json) · [#473 autonomy evidence](issue-473/phase-8-autonomy-evidence.json)
- The operator guides passed strict Sphinx, rendered-link, desktop and mobile layout, and Bash and PowerShell command checks. [Operator documentation PR #33](https://github.com/WsprryPi/WsprryPi-Docs/pull/33)

The final local evidence inventory is `src/build/issue-475-slice-5/evidence/SHA256SUMS`. Its directory contains the Ubuntu startup traces, macOS browser results, Windows native and carrier logs, autonomy results, and documentation checks.

### Separate qualification gates

- **Signed public distribution** remains open under #486. Ubuntu requires a signed release manifest, macOS requires Developer ID signing, notarization, stapling, and Gatekeeper verification, and Windows requires timestamped Authenticode signatures. Each profile requires version-pinned public assets, verification before elevation, a fresh install and identity- and settings-preserving update from the published bytes, and refusal of tampered or untrusted assets. [Distribution acceptance criteria](https://github.com/WsprryPi/WsprryPi/issues/486)
- **Physical USB and RF** require separate hardware qualification. The carrier results above cover software peers. Local-transmitter timing is outside the zero-output controller profile.
