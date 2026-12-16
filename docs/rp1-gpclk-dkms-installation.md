# RP1-GPCLK-DKMS installation

WsprryPi installs the independently maintained [`WsprryPi/RP1-GPCLK-DKMS`](https://github.com/WsprryPi/RP1-GPCLK-DKMS) provider. The package and DKMS name remains `rp1-gpclk-dkms`; its kernel-module and UAPI names are unchanged. WsprryPi does not vendor its module source, reproduce its DKMS lifecycle, edit boot configuration, or enable transmission. A source or release that implements the reviewed runtime contract is first activated to route-neutral controller and manager administration. Setup then restores an explicitly saved `rp1-gpclk` GPIO4 or GPIO20 selection through the provider's managed route transaction, with transmission disabled.

## Lifecycle ownership

WsprryPi authenticates the selected provider source, requests a public provider plan, waits for its result, and validates its contract and postconditions. RP1-GPCLK-DKMS owns provider identity, version transitions, package/source operations, runtime preparation, rollback, and removal. Its provider-owned receipt is `/var/lib/rp1-gpclk-dkms/provider-installation.json`. The receipt identifies WsprryPi as the invoking client. Application-owned provider receipts are unsupported and block installation; they are never adopted or relabeled.

The consumer requires canonical UAPI hashes, runtime/lifecycle interfaces, and capabilities from `config/rp1-provider-requirements.json`. Product versions are derived by the provider from its canonical header. Identical inputs are repeat installations; changed inputs at the same version are replacements. Compatible newer versions are upgrades. Downgrades require owning removal and reinstall. The application does not parse provider Python files. Interface acceptance is independent of the selected product version.

Provider effects use opaque, digest-bound plans. Unexpected receipt or plan changes stop the operation. Errors preserve recovery inputs and stop application teardown when provider cleanup has not completed. A successful managed uninstall requires provider absence and disabled transmission postconditions.

Application file ownership is recorded separately. Uninstall retires unchanged owned companions, generated default sidecars, and backups, and completed startup file receipts. Pre-existing or modified operator data, configured fleet records, shared APT packages, and the shared `picotool` dependency are retained. Unknown or modified application code is preserved and causes a reported cleanup failure. Completed provider recovery evidence is retired by the provider after terminal removal verifies native absence. Unknown files, active locks, or unresolved recovery stop cleanup and retain evidence.

## Startup integration

On positively identified Raspberry Pi 5 and Compute Module 5 systems, the selected application checkout installs `runtime_reconcile.py`, its application-owned installer support, `wsprrypi-rp1-reconcile.service`, and the `92-rp1-reconcile.conf` application drop-in through `scripts/install_runtime_reconcile.py install`. The normal installer and `scripts/copy_exe.py` invoke that helper. It records a fixed file inventory under `/var/lib/wsprrypi/rp1-startup-files.json`, preserves foreign files, and permits exact interrupted-installation retries. `remove` removes only that recorded inventory; neither operation starts a service or selects a route.

On recognized earlier Pi models, the installer keeps the shared Insights adapter and omits the RP1 route companion, reconciliation hooks, and bundled qualification helper and evidence. Upgrades check ownership before retiring earlier copies. Conflicting hardware or binding evidence, modified files, and incomplete recovery require resolution before the installer can continue. If another systemd search directory supplies the reconciliation unit or its same-named backend drop-in, the installer reports that path and retains the existing integration. Operator backups and collected measurements are preserved.

On an RP1-capable Pi 5 installation, initial Setup, ordinary saves, and Restore from stock store onboard output as `rp1-gpclk`. The first validated daemon startup converts an older saved `gpio` selection and retains GPIO4 or GPIO20 and the saved transmission setting. Repair preserves compatible settings, including an explicit Si5351 selection. Restore from stock selects the installed default, GPIO4 with transmission off. Provider availability governs whether the selected route can operate.

If runtime preparation refuses an update, the installer reports the observed systemd state of `wsprrypi.service`. An unavailable status query is reported as unknown. The provider’s preceding diagnostic describes the refusal.

Startup recovery applies only when the saved transmit backend is `rp1-gpclk`. Other backends, including Si5351, do not require RP1 restoration support in the application executable or depend on provider recovery records. Their startup clears the dedicated RP1 idle override without changing saved settings.

Normal RP1 reboot recovery requires a provider supporting current post-reboot activation plans and an application binary with the separate reboot-idle flag. A provider-only update does not supply this orchestration. See the [runtime workflow](runtime-route-workflow.md) for route and idle policy. Provider updates and rollback still use exact source/bundle provenance and the existing installation workflow; historical session values in installation provenance do not assert current-boot ownership.

## Selection

Automatic provider installation on supported Pi 5/CM5 systems is independent of the selected transmit backend. Selecting Si5351 leaves the RP1 provider available for later use. An explicit `false` still omits provider installation.

`INSTALL_RP1_GPCLK_DKMS` accepts exactly:

- `auto` (default): install only on a positively identified Raspberry Pi 5 or Compute Module 5 with BCM2712 compatibility;
- `true`: request installation on any platform, without bypassing provider hardware, resource, ownership, or build checks; or
- `false`: deliberately omit provider installation.

`RP1_GPCLK_DKMS_SOURCE` accepts exactly:

- `auto` (default) selects [v2.0.3](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.3) at commit `4120fa3509ecf6cd048f02c3075384f18a7dc3ea`. CI reads the same installer pin from the selected WsprryPi revision.
- `release`: select the latest eligible published release, including prereleases;
- `release:TAG`: select an exact published release, including prereleases;
- `devel`: resolve upstream `origin/devel` once to a full commit;
- `commit:FULL_40_CHARACTER_SHA`: select an exact upstream commit; or
- `checkout:/absolute/path`: select the clean HEAD of an authoritative local checkout.

The installer checks both the stored and effective Git origin against `WsprryPi/RP1-GPCLK-DKMS`. Use the owning repository directly. Bootstrap refuses Git rewrites to another repository, rewrites of a selected local path, Git HTTP redirects, and redirects from the GitHub metadata API.

Abbreviated commits, relative or symlinked checkout paths, dirty or unrelated repositories, unavailable branches or commits, and ambiguous WsprryPi source channels are refused. An explicit source selector can resolve an otherwise ambiguous WsprryPi source channel, but never weakens source verification.

When provider installation is selected, package handling adds `dkms`, `kmod`, `device-tree-compiler`, and the exact running-kernel package `linux-headers-$(uname -r)`. Before provider apply, the installer requires that package to be installed, requires `/lib/modules/$(uname -r)/build` to resolve to the matching `/usr/src/linux-headers-$(uname -r)` tree, and verifies the DKMS, compiler, module, checksum, and Device Tree tools used by the reviewed runtime profile. Missing or mismatched prerequisites fail before provider mutation. These kernel-development packages are not added for automatic installations on non-Pi-5 systems or when `INSTALL_RP1_GPCLK_DKMS=false`. `build-essential` and `python3` remain ordinary WsprryPi installer prerequisites on every supported platform.

The installer reports the environment, build resources, and Apache mode before running its normal APT dependency handler. These packages, including Git, are installed before RP1 source planning. RP1 planning and runtime recovery must then succeed before provider installation or application replacement. A planning failure can leave updated dependency packages installed; it does not replace the application or install the RP1 provider.

Examples:

```sh
sudo INSTALL_RP1_GPCLK_DKMS=false ./scripts/install.sh

sudo INSTALL_RP1_GPCLK_DKMS=true \
  RP1_GPCLK_DKMS_SOURCE=commit:0123456789abcdef0123456789abcdef01234567 \
  ./scripts/install.sh
```

## Published releases

Automatic selection requires the pinned tag to resolve to the exact source commit. Explicit `release` selection uses the highest semantic version among eligible published releases, including prereleases, from `WsprryPi/RP1-GPCLK-DKMS`. The application authenticates the source and selects a release; the provider verifies its manifest, checksums, package, compatibility, and native installation identity. Failed selection or verification stops the installation without falling back to development source.

Installer tooling is resolved from the selected release's exact tag. The package, recovery adapter, and runtime source remain bound to that release and its manifest commit. Release installation does not depend on the provider's moving development branch.

Use a clean provider installation for RP1-GPCLK-DKMS 2.x or later. If an earlier provider is present, keep transmission disabled and use its original lifecycle tools to recover and remove it. Verify removal before installing the new provider. Stop if ownership or recovery inputs are uncertain. Never rename or edit receipts. Preserve application settings, both SQLite databases, History, credentials and unrelated station files.

## Development sources

Only full history descending from the integration merge with a matching repository ID, runtime contract and product major version 2 or higher is eligible. Neither historical lineage qualifies on its own. Development selection resolves a branch once to a complete commit. An explicit local checkout must be clean, have the canonical repository origin, and have attributable source history. The provider snapshots and revalidates its inputs, builds for the exact running kernel, and retains the native removal authority. A changed incoming payload can replace the same product version during testing. Neither an unpublished commit nor a successful build is a release or hardware qualification.

## Plan, record, and safety boundary

The public provider lifecycle owns its plans, installation receipt, retained source, and package recovery inputs, and native operations. WsprryPi preserves the acknowledged opaque plan digest and rejects unexpected changes before the next operation. A failed or interrupted effect stops the installer and preserves its recovery inputs. Repeating installation revalidates actual ownership and recoverable state before proceeding.

Only the provider compares incoming and installed versions. Identical inputs repeat an installation, changed equal-precedence inputs replace it, and an increasing compatible version upgrades it. Native package ordering is checked independently. A downgrade requires explicit owning removal and reinstall. Unknown or modified installed files remain protected regardless of the incoming version.

Runtime activation is route-neutral. A Pi awaiting initial transmitter setup keeps the provider neutral and output disabled until Setup saves the station settings. An initial RP1 selection restores the saved route with Transmit off before the application opens the endpoint. On a configured Pi, the saved route is restored through the provider's managed route transaction with transmission disabled. Successful installation does not authorize GPIO clocks, DMA, or RF.

## Ownership-aware uninstall

`REMOVE_RP1_GPCLK_DKMS=auto` removes the attributable provider installed for WsprryPi; `true` explicitly requests owning removal; `false` preserves it. Unknown, foreign, modified, or incomplete ownership stops required removal. WsprryPi requests provider runtime preparation before application teardown and requires verified provider absence afterward. It does not reconstruct a native rollback or call DKMS directly.

Application-owned installed files have a separate receipt. Unchanged generated sidecars, companions, caches, and fresh empty directories are retired. Existing or modified operator data and configured fleet records are retained. Shared APT packages and `picotool` remain available to other consumers. Modified application code produces a cleanup failure. The provider retires its terminal journals, verified facade closures, predecessor recovery inputs, empty runtime directory, and unused provider-created route group. Predecessor removal during upgrade retains recovery inputs. An authenticated current facade can remove the provider without another tooling fetch; older facades are verified before maintained removal tooling is fetched.

## RP1-GPCLK-DKMS source selection

Use `auto` for the pinned release, `release` for eligible published artifacts, or an exact development selector for testing. The application requires supported UAPI, lifecycle, and runtime interfaces rather than one provider product version. Independent schema and protocol version identifiers remain fixed compatibility contracts.
