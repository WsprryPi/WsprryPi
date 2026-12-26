# RP1 provider acceptance

Record the station commit and tree, driver source, package SHA-256, kernel, resident pair identity, and reboot state for each qualification run. Verify the independent [installation](rp1-gpclk-dkms-installation.md), both routes, exclusive ownership, refusal while busy, output inhibition, and neutral cleanup.

For GPIO4 and GPIO20, record the selected and observed drive at 2, 4, 8, and 12 mA through Setup, CLI, and the provider. Verify refusal of unsupported values. Record actual measurements separately from settings and simulated results. Historical [qualification evidence](rp1-qualification-metadata.md) covers only its recorded combinations.

Run `make -C src rp1-drive-cli-test rp1-gpclk-route-service-test rp1-gpclk-linux-provider-test SUDO=` for offline checks. Physical output, timing, and RF require independent authorization and evidence.
