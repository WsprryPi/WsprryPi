# Pico network management

Certificate-authenticated engineering HTTPS retains TLS certificate, hostname/IP identity, mutual authentication, qualified certificate time, and `http/1.1` ALPN. Consumer-Radio retains its separately authenticated encrypted HTTP management and commissioning.

DNS-SD management discovery uses `_http._tcp` with the exact current management TXT descriptor. An observation is a candidate locator, not authentication. Preserve explicit saved hostnames, ports, identities, and credentials. Never replace an explicit port with a default or fall back to an older carrier. New manual Consumer-Radio profiles default to port 80.

The [non-hardware workflow](../.github/workflows/debian-non-hardware.yml) runs `pico-network-management-pair` and `pico-usb-management-pair` against the selected source pair. The HTTPS and Control/1 interop targets exercise the production management handlers. The parallel `linux-pi-network-contracts` job owns the Pi-only native HTTPS/TLS and Consumer Wi-Fi TCP adapter checks. Run them locally with `make -C src pi-network-runtime-regression-test BACKENDS=simulated ANCILLARY_GPIO=0 SUDO=`. Select the candidate Pico and pinned Mbed TLS sources explicitly for the Linux interop suites.
