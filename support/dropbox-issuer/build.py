"""Build the immutable Pi download and print the issue command."""
import argparse
import hashlib
import io
import re
import shlex
import subprocess
import zipfile
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("origin", help="Worker HTTPS origin")
parser.add_argument("issue")
parser.add_argument("--verify-hosted", action="store_true", help="Verify deployed bytes before printing the command")
args = parser.parse_args()
if not re.fullmatch(r"https://[a-z0-9.-]+", args.origin) or not re.fullmatch(r"[1-9][0-9]{0,9}", args.issue):
    parser.error("Expected an HTTPS hostname and a positive issue number")
files = {
    "__main__.py": here / "client.py",
    "collector.sh": repo / "scripts/collect-support-bundle.sh",
    "key.json": repo / "config/support-bundle-intake/wsprrypi-bundle-2026-01.public.json",
}
buffer = io.BytesIO()
with zipfile.ZipFile(buffer, "w") as archive:
    for name, path in files.items():
        archive.writestr(zipfile.ZipInfo(name), path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
payload = buffer.getvalue()
digest = hashlib.sha256(payload).hexdigest()
filename = f"support-{digest}.pyz"
(here / "public").mkdir(exist_ok=True)
(here / "public" / filename).write_bytes(payload)
if args.verify_hosted:
    response = subprocess.run(["curl", "-fsS", "--proto", "=https", "--max-time", "20",
                               "--max-filesize", str(len(payload)), f"{args.origin}/{filename}"],
                              stdout=subprocess.PIPE)
    if response.returncode or response.stdout != payload:
        parser.exit(1, "Could not verify the hosted download against the local build.\n")
command = (
    'set -eu; f=$(mktemp); trap \'rm -f "$f"\' EXIT; '
    f'curl -fsS --proto "=https" {args.origin}/{filename} -o "$f"; '
    f'echo "{digest}  $f" | sha256sum -c -; '
    f'sudo python3 -I "$f" {args.origin} {args.issue}'
)
print("bash -c " + shlex.quote(command))
