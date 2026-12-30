# Wsprry Pi

Wsprry Pi (pronounced “Whispery Pi”) transmits WSPR, QRSS, FSKCW, and DFCW using a Raspberry Pi. It supports local schedules, test tones, connected Pico transmitters, and fleets of independent transmitters controlled from its web interface.

[![Documentation Status](https://readthedocs.org/projects/wsprry-pi/badge/?version=stable)](https://pidocs.wsprrypi.net/stable/?badge=stable)

[Documentation nexus](https://docs.wsprrypi.net/) · [WsprryPi operator manual](https://pidocs.wsprrypi.net/)

## Transmitters and operation

Local output uses the supported Raspberry Pi GPIO backend or a Si5351 clock generator. Pi 5-family GPIO output uses the separately maintained RP1-GPCLK-DKMS provider. Available modes and frequencies depend on the selected backend and its admission policy. Software support does not establish RF power, frequency accuracy, spectral performance, or suitability of a physical setup. Use suitable filtering, attenuation, and a load for the selected output path.

WsprryPico connects over USB or a supported network connection. Complete jobs execute on the transmitter, so symbol timing does not depend on continuous host delivery. Supporting Pico firmware also provides settings management, independent station-field saves, firmware installation, and retained recovery. Firmware erase is a separate explicit action. Saving settings and applying saved station progress remain separate from transmit readiness.

A Pi can also serve as a network transmitter while running its own schedule. The controller supports up to 32 independent remote output schedules. Select Fleet in Setup to manage remote transmitters. Ownership, output capabilities, and recovery state govern whether a job can start.

## Installation and use

For Raspberry Pi OS Bookworm and Trixie, follow [Install or update](https://pidocs.wsprrypi.net/devel/Install/index.html) for [RC.3](https://github.com/WsprryPi/WsprryPi/releases/tag/v4.0.0-rc.3). Review conversion and service interruptions before running the installer. For existing APT nodes, see [updates and recovery](https://pidocs.wsprrypi.net/devel/Install/station_updates.html).

**Stop if WsprryPi manages your RP1 driver or ownership is uncertain.** Do not upgrade either package, remove admission hooks, or run the installer. Keep the existing client, driver, receipts, and recovery tools together. A managed retirement procedure exists, but it has not been qualified for existing production stations. Contact the maintainer before attempting migration. See the [driver warning](https://github.com/WsprryPi/RP1-GPCLK-DKMS/releases/tag/v3.0.0).

Local settings and coordinated application state use backend-owned SQLite. HTTP and browser WebSockets run in a separate WsprryPi process behind the existing web hosting. Use the Maintenance page or the local maintenance command to create an encrypted backup, download it, or review it for restoration. Use the local settings command to validate changes to advanced settings. See the [storage and process contract](docs/development/sqlite-storage-contract.md), [local commands](src/application_control/README.md), and [recovery guide](src/application_recovery/README.md) for ownership, migration, recovery holds, and current qualification limits.

## Development and testing

The [development guide](docs/development/README.md) covers builds, components, contracts, and hardware-free validation. The explicit [simulated backend](docs/simulated-backend.md) exercises planning, scheduling, cancellation, status, and failure handling on Debian without hardware access. Simulation does not qualify timing, GPIO, installation, services, or RF output.

[Container builds](docs/container-builds.md) target Raspberry Pi OS Bookworm and Trixie on ARMv6 and AArch64, including 32-bit Pi 1/A+ and Pi Zero.

Selected work and release gates are maintained in the [release punchlist](release_tools/Release%20Punchlist.md).

## License and provenance

Versions 2.x and later use the [MIT License](LICENSE.md). Earlier WsprryPi versions used GPLv3. The original PiFM source is retained in [historical/pifm.tar.gz](historical/pifm.tar.gz) for source provenance. Component licenses and attribution remain with their respective sources.
