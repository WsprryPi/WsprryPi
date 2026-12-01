# TODO

Status: ▧ not started · ⏳ in progress · ✅ complete.

Remaining feature items:

1. ▧ Implement I²C band selection for [issue #470](https://github.com/WsprryPi/WsprryPi/issues/470).

   - **1a.** ▧ Implement Pi-local I²C band selection for [issue #470](https://github.com/WsprryPi/WsprryPi/issues/470). Follow [Prompt 1a for WsprryPi](release_tools/Issue%20470%20I2C%20Band%20Selection%20Implementation%20Prompt.md).
   - **1b.** ✅ Implemented Pico-local I²C band selection for [issue #470](https://github.com/WsprryPi/WsprryPi/issues/470). [Prompt 1b for WsprryPico](release_tools/Issue%20470%20Prompt%201b%20Pico%20I2C%20Band%20Selection%20Implementation.md).

2. ✅ Implemented rolling SQLite retention for native Pi and Pico History, including gap reporting to Wsprry Insights and safe Pico retries after expiry. [Validation results](docs/development/history-observation/validation.md#integrated-sources-and-final-checks)

3. ▧ Sign and distribute controller releases for Ubuntu, macOS, and Windows, including macOS notarization. Track [issue #486](https://github.com/WsprryPi/WsprryPi/issues/486), the distribution follow-up to [#475](https://github.com/WsprryPi/WsprryPi/issues/475).

4. ▧ Review HTTP worker sizing for `wsprrypi-web`. Measure page latency, CPU use, resident memory, and backend capacity refusals with concurrent browser clients on a Raspberry Pi. Use the four-worker default as the baseline and assess whether a configurable worker count would help.
