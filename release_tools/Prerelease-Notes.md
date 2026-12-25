## Install or update

**Raspberry Pi OS only.** WsprryPi v4.0.0-rc.2.7 is a release candidate. Running the command enrolls new stations in WsprryPi’s `testing` channel and converts eligible script installations to APT in place without another prompt. Settings and scheduling intent are retained. Services may restart and enabled schedules can resume after validation. Disable transmission first if the station must stay silent.

**Before conversion**, finish pending recovery and save an encrypted backup off the Pi. Check the installed provider with `dpkg-query -W rp1-gpclk-dkms`. For RP1 1.x, follow the [provider-only removal instructions](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v2.0.0) for the original owner. An absent package needs no removal.

Script-managed RC.2.3 through RC.2.6 stations can convert after validation. On a script-managed RC.2.2 station only, install the [pinned RC.2.3 bridge](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-rc.2.3) first and verify your settings. Never run the bridge on an APT station. For older releases or unclear ownership, stop and request migration help.

For a new headless station, append `--no-web` to this command.

```bash
curl -fsSL https://raw.githubusercontent.com/WsprryPi/WsprryPi/refs/heads/devel/scripts/install.sh | sudo env REPO_BRANCH=devel bash -s -- --binary-source release --release-tag v4.0.0-rc.2.7
```

The installer follows `devel`. It detects Bookworm or Trixie and 32-bit or 64-bit userspace, verifies the archive keyring, and refreshes signed indexes. Check the [signing fingerprints](https://pidocs.wsprrypi.net/devel/Install/package_signing.html) independently. The primary fingerprint is `4AF5999703D84086E3881119F1FC18BB1890DC46`. APT limits trust to the WsprryPi source with `Signed-By`.

On an existing APT station, rerunning the installer preserves the channel, profile, and holds. Use APT to update.

```bash
sudo apt update && sudo apt upgrade
```

For RC.2.7, use the [installation guide](https://pidocs.wsprrypi.net/devel/Install/index.html), [conversion prerequisites](https://pidocs.wsprrypi.net/devel/Install/index.html#before-conversion), and [station updates and recovery](https://pidocs.wsprrypi.net/devel/Install/station_updates.html) on the `devel` documentation branch. The handbook home page defaults to the stable release. If conversion stops, preserve the station and recovery records. Do not run the old installer on a package-managed station. Check Setup and Maintenance for readiness before enabling transmission.

## Raspberry Pi OS packages

This RC moves station updates to APT across all four supported userspaces. The full package includes the web interface. Core-only stations retain command-line management. Revision 7 uses RP1 2.0.6 and project picotool 2.3.1. Stable subscriptions exclude this RC.

After enrollment and initial prerequisite preparation, use `sudo apt install wsprrypi` for a full station or `sudo apt install wsprrypi-core` for core only. For an exact full installation on Bookworm use the following command.

```bash
sudo apt install wsprrypi=4.0.0~rc.2.7-1+bookworm.7
```

On Trixie use the matching version.

```bash
sudo apt install wsprrypi=4.0.0~rc.2.7-1+trixie.7
```

For headless installations replace `wsprrypi=` with `wsprrypi-core=`. Keep installed components at matching versions. Stop if APT proposes a downgrade or unexpected removal. Controller-only hosts and Pico firmware retain their separate installation procedures.
