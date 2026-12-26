#!/usr/bin/env python3
from pathlib import Path

root = Path(__file__).resolve().parents[2]
collector = (root / "scripts/collect-support-bundle.sh").read_text()
runtime = (root / "src/scheduling.cpp").read_text()
websocket = (root / "src/web_socket_commands.cpp").read_text()
admin_probe = (root / "src/WSPR-Transmitter/src/rp1_gpclk_admin_probe.cpp").read_text()

for retired in ("runtime_provider.py", "rp1-gpclk-route-manager", "provider-installation.json"):
    assert retired not in collector
for field in ("rp1_gpclk_dkms", "rp1_route_controller", "rp1_gpclk_device_state", "rp1_gpclk_loaded_modules"):
    assert field in collector
assert "Qualification: not established" in collector

# Retained static policy for hardware-facing production sources: passive diagnostics only.
for identity in ("source_commit=", "module=rp1-gpclk-dkms/",
                 "package=unreleased", "development-candidate"):
    assert identity not in collector and identity not in runtime, identity
assert "rp1_route_configured" in runtime and "rp1_route_configured" in websocket
for field in ("rp1_journal_state", "query_rp1_route_status"):
    assert field not in runtime and field not in websocket
assert "provider.passiveSnapshot" in admin_probe
for prohibited in ("provider.acquire", "provider.release", "provider.submit", "O_RDWR"):
    assert prohibited not in admin_probe, prohibited
for evidence in ("read_only=true", "lease_token_exposed=false",
                 "indeterminate safety observation", "provider route mismatch"):
    assert evidence in admin_probe, evidence
print("rp1_gpclk_diagnostics_test passed")
