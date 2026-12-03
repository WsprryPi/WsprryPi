# TODO

Status: ▧ not started · ⏳ in progress · ✅ complete.

Remaining feature items:

1. ▧ Sign and distribute controller releases for Ubuntu, macOS, and Windows, including macOS notarization. Track [issue #486](https://github.com/WsprryPi/WsprryPi/issues/486), the distribution follow-up to [#475](https://github.com/WsprryPi/WsprryPi/issues/475).

2. ▧ Review HTTP worker sizing for `wsprrypi-web`. Measure page latency, CPU use, resident memory, and backend capacity refusals with concurrent browser clients on a Raspberry Pi. Use the four-worker default as the baseline and assess whether a configurable worker count would help.

3. ▧ Update `install.sh` to automatically fetch, verify, and install the pinned Insights station package when forwarding is enabled and the installed package is incompatible. Preserve all queued observations through the upgrade.

4. ▧ Add an “Output and Band Limits” page to the WsprryPi operator documentation and list it in the table of contents, following the WsprryPico example.
