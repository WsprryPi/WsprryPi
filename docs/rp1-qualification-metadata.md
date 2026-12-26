<!-- SPDX-License-Identifier: MIT -->

# RP1 qualification evidence and status

The checkout retains historical route evidence for offline review. Its digests identify the measured inputs and do not constrain installation or upgrades.

## Evidence identity and scope

The [bundle](../release_tools/rp1-qualification/) contains `rp1-qualification.json`, `rp1-qualification.schema.json`, `qualification_status.py`, and `SHA256SUMS`. The bundle and maintained reference contain its recorded source identity, artifact digests, and evidence attribution. The helper verifies those values before interpreting the evidence; documentation does not duplicate its version numbers or relabel the recorded software.

The current consumer contract determines runtime compatibility. Evidence for a different provider source remains unattributed, while structural compatibility and readiness are reported independently. No evidence files or hashes are relabeled when the selected provider changes.

GPIO4 and GPIO20 have independent finite conducted TONE evidence at 14,097,100 Hz, 2 mA, and nominal 200 MHz `pll_sys`: seven cases per route, including completion, four STOP timings, owner close, and service stop. Evidence retains its source/build, physical-path, receiver, cleanup, and integrity references. Attribution requires the exact released package/source, UAPIs, runtime inventory, loaded module build notes, and active route to match. A development provider does not inherit release evidence from a version string.

The maintained [application band table](https://wsprry-pi.readthedocs.io/en/devel/About_Wsprry_Pi/index.html#band-qualification) is the application qualification authority, maintained and explicitly accepted by Lee Bussy, who holds the evidence provenance. The finite TONE cases do not establish every band, mode, board, kernel, or RF setup. Structural `Compatible-unqualified` remains the module's resource state. Bundled evidence neither changes application band/mode policy nor grants transmission permission.

## Offline verification

Run `python3 -B scripts/tests/rp1_qualification_test.py` from the repository root to check the retained bundle and its attribution against recorded provider reports. These checks cannot qualify another driver, station, or RF path.
