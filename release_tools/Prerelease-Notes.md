## Install or update

APT selects the candidate for the subscribed channel. The testing release is `v4.0.0-rc.3` with these package versions.

- Bookworm — `4.0.0~rc.3-1+bookworm.1`
- Trixie — `4.0.0~rc.3-1+trixie.1`

**Stop if RP1 is managed by an earlier installation or ownership is uncertain.** This includes RC.2.7 nodes with both the managed driver and APT admission hooks. Do not upgrade either package, remove hooks, or run the installer. Keep the existing client, driver, receipts, and recovery tools together. A managed retirement procedure exists, but it has not been qualified for existing production stations. Contact the maintainer before attempting migration.

Use Raspberry Pi OS Bookworm or Trixie on armhf or arm64. If silence is required, turn off **Transmit enabled** on the intended node before maintenance. Allow active work to finish and save changes. Services may restart and saved schedules may resume during ordinary APT upgrades.

**RC.3 requires Chrony.** Replacing `systemd-timesyncd` can briefly interrupt time synchronization. The installer checks that this is the only removal. Stop if APT proposes other removals. Confirm that the clock is synchronized before resuming transmission.

On a new node, the command enrolls APT in testing and installs the full node with the web interface. It converts eligible v1–v4 script installations in place without another prompt. RC.2.2 can convert directly. Conversion stops services and retains valid settings and scheduling intent. It uses established SQLite settings first. Invalid established state stops conversion. Without that state it uses `/usr/local/etc/wsprrypi.ini`, then `/usr/local/etc/wspr.ini`, then defaults. After a successful import, conversion removes the imported INI and obsolete files without an automatic backup. Conversion sets `Transmit = False` and `Enable on Boot = Never`.

On an eligible RC.2.7 node with admission hooks, finish recovery and review holds first. Run the command below directly in a shell before using APT to update the node. It retires old hooks during the upgrade. It does not retire managed RP1. Existing subscriptions and profiles are preserved. Conflicting selections are refused.

New nodes enroll in testing by default. Existing nodes keep their channel. Stable does not offer this release candidate.

**Pi 5 and Compute Module 5** — On a supported new station, the installer uses APT to install the [RP1 GPCLK driver](https://pidocs.wsprrypi.net/devel/Advanced_Operations/rp1_gpclk.html) and its build requirements. Restart the Pi before using GPIO output. Existing stations and conversions keep their driver setup. Si5351 does not need RP1 and works with the driver installed and idle. To skip driver setup, replace `sudo bash` with `sudo bash -s -- --no-rp1` below.

```bash
curl -fsSL https://raw.githubusercontent.com/WsprryPi/WsprryPi/refs/heads/devel/scripts/install.sh | sudo bash
```

APT selects the package version. The handbook provides separate commands for [core-only installation](https://pidocs.wsprrypi.net/devel/Install/index.html#core-only) and [repository-only enrollment](https://pidocs.wsprrypi.net/devel/Install/index.html#repository-only-enrollment). RP1 is optional and installed separately.

Existing subscriptions without node components keep their installed node and driver versions. Run the installer once on eligible nodes, including those without old hooks, to enable updates on the same channel. Do not add components by hand.

Once the node is enrolled and the old hooks are gone, use `sudo apt update && sudo apt upgrade`. Check proposed changes and respect holds. Saved policy persists. A normal node update does not initiate a reboot. A standalone RP1 upgrade leaves the running modules in place. Schedule a maintenance reboot to load the new modules. Verify both modules and route readiness afterward.

If APT holds back the station packages because Chrony would replace `systemd-timesyncd`, request the installed profile explicitly. Use `sudo apt install wsprrypi` for a full node, `sudo apt install wsprrypi-core` for a headless node, or `sudo apt install wsprrypi-web` for web and core without the metapackage. Review the proposed changes before confirming.

On the controller, select the intended node under **Device** when available. Keep transmission off while checking identity, settings, schedule, backend, readiness, and the active route under **Setup → Transmitter** and **Operation**. Once ready to transmit, deliberately switch on **Transmit enabled** in **Operation**. Choose **Reboot behavior** separately. Leave **Disable transmission on (re)boot** selected to prevent automatic startup.

If interrupted, keep output off, retain recovery files, and inspect APT and service errors. Resolve ownership, signature, or hold conflicts before retrying. Never bypass a failed check.

## Changes in RC.3

- Advanced Scheduling uses the station grid locator, the saved signal mode, and the station WSPR frequency profile. Morning and evening Gray Line periods have separate labels.
- Setup shows RP1 driver status before GPIO pin selection. For Si5351, use the discovery retry after connecting a device. Station packages now load the I²C device interface on installation and at boot.
- Band selection saves automatically. Apply I²C changes explicitly. Amplifier controls are under Pi Controls.
- Update checks use signed local APT indexes. Run `sudo apt update` to refresh them.
- Support Bundles can be sent privately after consent. A local download is optional.

## Package verification and recovery

See the [installation guide](https://pidocs.wsprrypi.net/devel/Install/index.html), [updates and recovery](https://pidocs.wsprrypi.net/devel/Install/station_updates.html), and [archive signing fingerprints](https://pidocs.wsprrypi.net/devel/Install/package_signing.html). The [signed archive’s package set](https://github.com/WsprryPi/apt/releases/tag/apt-20261229.1) includes the core, web interface, and full installation package. Use APT to verify and install packages. For Pi 5 GPIO output, review the [RP1 installation and ownership warning](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v3.0.0) first.
