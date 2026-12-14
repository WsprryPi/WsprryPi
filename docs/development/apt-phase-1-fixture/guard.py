#!/usr/bin/python3
"""Synthetic Phase 1 APT hook. No production authorization."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

base=Path("/fixture/station")
files={}
for line in sys.stdin:
    archive=Path(line.strip())
    name=subprocess.check_output(["dpkg-deb","-f",archive,"Package"],text=True).strip()
    if name in ("rp1-gpclk-dkms","wsprrypi"):
        files[archive.name]=hashlib.sha256(archive.read_bytes()).hexdigest()
if files:
    grant=json.loads((base/"grant").read_text())
    observed=json.loads((base/"observed").read_text())
    permitted=bool(grant==observed and observed["maintenance"]=="idle" and observed["inhibition"]=="held" and observed["ownership"]=="attributed" and observed["identity"]=="fixture-pi" and all(grant["artifacts"].get(k)==v for k,v in files.items()))
    for name,expected in grant["installed"].items():
        result=subprocess.run(["dpkg-query","-W","-f=${db:Status-Status} ${Version}",name],text=True,capture_output=True)
        permitted &= (result.stdout if result.returncode==0 else "absent")==expected
    print("GUARD", "permit" if permitted else "refuse",files,flush=True)
    sys.exit(0 if permitted else 1)
