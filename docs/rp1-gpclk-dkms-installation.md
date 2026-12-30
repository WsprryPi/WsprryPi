# Optional RP1 driver

**Stop if WsprryPi manages your RP1 driver or ownership is uncertain.** Do not upgrade either package, remove admission hooks, or run the installer. Keep the existing client, driver, receipts, and recovery tools together. A managed retirement procedure exists, but it has not been qualified for existing production stations. Contact the maintainer before attempting migration.

Install [RP1-GPCLK-DKMS](https://github.com/WsprryPi/RP1-GPCLK-DKMS) separately when using the RP1 clock on a supported Raspberry Pi. Follow the driver's package and reboot instructions. Other backends need no driver. Station installation, upgrades, and removal leave driver administration to its owner.

## Published releases

Use a compatible release providing `/usr/sbin/rp1-route` and the resident controller and clock interfaces. Verify package provenance before installation. Check `rp1-route status` after boot. A pending reboot leaves the previous pair resident until reboot. Keep transmission disabled while changing the installation.

## Selection

Select RP1 and GPIO4 or GPIO20 in Setup. On startup the station requests the saved route. A missing driver, conflicting route, or inhibited output keeps transmission off. Settings remain available. Check driver status and restart after correcting the fault, or select another backend. Never load a second overlay to force a route.

Stop Test Tone before changing pins. A change stops scheduling, releases the previous route, and requests the selected pin before saving. Transmission stays off. If selection fails, the saved pin remains unchanged and the old route may already be released. Verify status before retrying. See [runtime operation](runtime-route-workflow.md).
