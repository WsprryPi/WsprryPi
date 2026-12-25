# Station package acceptance

The [APT prerelease](../../release_tools/README.md) passed the five [packaging acceptance criteria](https://github.com/WsprryPi/WsprryPi/issues/491). The issue remains open with the Ready for Release label. Stable publication has separate [release gates](../../release_tools/Release%20Punchlist.md).

## Release identity

The [installer and release source](https://github.com/WsprryPi/WsprryPi/commit/71054519272a90a7e889a7964edb95b4491a0075) and [frozen payload source](https://github.com/WsprryPi/WsprryPi/commit/b81628d891708693c45840319c8995cccbd53ac4) have distinct identities. Verify the [package hashes](../../scripts/apt/rc27-r7.sha256), [production keyring](../../scripts/apt/wsprrypi-archive-keyring.gpg), and [published metadata](https://github.com/WsprryPi/apt/commit/bb3f47453c0786683d0d5d53c0137b97d4e3cb19) together. All fourteen public assets were checked against the signed indexes through GitHub and the project redirects. See [signing and recovery](apt-signing-recovery.md) for trusted fingerprints.

## Evidence and limits

| Criterion | Result |
| --- | --- |
| Installation | Twelve clean systemd guests covered Bookworm and Trixie on armhf and arm64. Each cell passed full and headless installation, repeat bootstrap, and a separate repository-only enrollment followed by `sudo apt install wsprrypi`. |
| Kernel and provider | Physical tests included ARMv6 on wspr1, inactive RP1 on wspr4, mixed userspace and kernel on wspr5a, and native Pi 5 on wspr5. Coverage included kernel and header changes, provider recovery, intentional neutral state, interrupted handback, and readiness reply loss. The final startup correction ran on wspr5. Earlier board results apply to their tested inputs. No separate CM5 claim. |
| Lifecycle | The private matrix passed 36 cases including ordinary upgrades, recovery, purge, and scheduling. Populated takeover and customized stations used dedicated fixtures. Twenty public client logs covered repeat installs, exact selections, channel exclusion, and four real upgrades verified by package transactions. |
| Safety | Guest checks used isolated systems with hardware access disabled. Physical checks used disconnected transmitters and disabled transmission. Neither qualifies RF output. |
| Distribution | Both suites used scoped signing trust and authenticated package downloads. Stable excluded the candidate. The release linked to the verified development handbook while the handbook root remained stable. All six [non-Pi inputs](../../release_tools/non-pi-installation-inventory.md) matched their expected hashes. These were availability checks only. |

Use the [original acceptance ledger](https://github.com/WsprryPi/WsprryPi/tree/b1e8f71b3848df6255e12973c9de4995ecc172b3/docs/development/) for exact run identities, exceptions, and evidence locations. Keep the signed snapshots, qualification logs, hash reports, and production recovery material. Disposable disks and extracted source trees are not release inputs.
