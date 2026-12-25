# Installation paths outside the Pi station cutover

The [RC.2.6 publication manifest](https://github.com/WsprryPi/WsprryPi/releases/download/v4.0.0-rc.2.6/publication-manifest.json) lists only Bookworm and Trixie station binaries for ARMv6 and AArch64. Its SHA-256 is `d76bdad214ba700fbfb6e2e439f367dc84533486780e9b03408049bb29288a16`. The release also contains the manifest and SHA256SUMS. No controller archive is offered by that release. Require the matching controller bundle and its independently supplied SHA-256 from the bundle provider. Do not turn a station asset into a controller download.

## Entry points

Use the matching WsprryPi checkout. Paths below are relative to its root. The installer dispatches controller-only mode before Pi station selection. The Unix wrapper delegates to the named platform helper. On Debian-family controller hosts keep controller dispatch separate from the Pi feed. The documented Linux controller profile is Ubuntu 26.04 arm64.

- [Ubuntu and Apple silicon macOS](https://pidocs.wsprrypi.net/devel/Install/controller.html#ubuntu-and-macos) use `bash scripts/install.sh --controller-only install --dry-run --bundle "$bundle" --sha256 "$digest"` followed by `sudo ./scripts/install.sh --controller-only install --bundle "$bundle" --sha256 "$digest"` after verification. Use `sudo ./scripts/install.sh --controller-only uninstall` for removal.
- [Windows x64](https://pidocs.wsprrypi.net/devel/Install/controller.html) uses PowerShell in `scripts`. Set the documented Bundle, Sha256, and Python options. Run `.\controller_windows.ps1 install @options -DryRun` before `.\controller_windows.ps1 install @options`.
- [Linux USB I²C](https://pidocs.wsprrypi.net/devel/Install/linux_si5351.html) uses `make release BACKENDS=si5351 ANCILLARY_GPIO=0 SUDO=` in `src`. [macOS USB I²C](https://pidocs.wsprrypi.net/devel/Install/macos_si5351.html) adds `SI5351_TRANSPORT=mcp2221a-hid`. Both are source builds.
- [Pico USB firmware](https://pidocs.wsprrypi.net/devel/User_Interface/Setup/Transmitter/index.html#install-or-update-pico-firmware-over-usb) uses [install_usb.sh](https://raw.githubusercontent.com/WsprryPi/WsprryPico/devel/scripts/install_usb.sh) from WsprryPico as an ordinary user. The documented RC3 to RC4 invocation passes `bash -s -- upgrade --board pico2_w --version 1.0.0-rc.4 --initialize-history-storage --yes` only for first migration of the old layout. Follow the [Pico manual](https://wsprrypico.readthedocs.io/en/devel/install.html) for other layouts. Never execute the firmware command for an availability check.

## Content checks

For each WsprryPi file below, append its path to `https://raw.githubusercontent.com/WsprryPi/WsprryPi/refs/heads/devel/` after the approved branch update. Compare the response body against this local draft inventory. The shared install.sh digest includes the pending Pi bootstrap. Recompute for the approved release revision if edited. For the Pico URL the retrieved bytes matched the local script. Reject missing files, login or HTML responses, an unexpected final repository or filename, or any digest mismatch. Verify the rendered entry page also contains the matching command. A successful HTTP status alone is insufficient.

| File | SHA-256 |
| --- | --- |
| `scripts/install.sh` | `fc69609cbf29ec84adcac4c226debe61cad4c7992e3aaa5a82934feba2c64e6c` |
| `scripts/controller_linux.py` | `e76458ac94d5fb5c5a60e45babb7b2dcb8ea475268956fc8dda9833a32bd95db` |
| `scripts/controller_macos.py` | `f7491d789d83105e458dee8b9669a4b7e2bd79529b5ad4d4553f3c2449acb155` |
| `scripts/controller_windows.ps1` | `dbd8acf8b0754b467a12bc6605be36a484651d450f17c432541efa77610150c5` |
| `src/Makefile` | `47ab80256661abdf75c603e6d0bbf8c20268ee886b93107a6ed318e1fcf998ed` |
| `WsprryPico/scripts/install_usb.sh` | `14e9bd4741525cec3e9038ba8242623c982aa829ffa58c984e729b6289843de6` |
