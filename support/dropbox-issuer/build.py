"""Build the immutable Pi download and print a digest-pinned submission command."""
import argparse
import hashlib
import io
import re
import shlex
import subprocess
import zipfile
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
repo = here.parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("origin", help="HTTPS package origin, also the default legacy issuer")
parser.add_argument("issue", nargs="?")
parser.add_argument("--invitation", action="store_true", help="Prompt privately at final send")
parser.add_argument("--release-version", help="Offline Support Inbox candidate SemVer, with commit attribution added by the build")
parser.add_argument("--verify-hosted", action="store_true", help="Verify deployed bytes before printing the command")
parser.add_argument("--support-inbox", action="store_true",
                    help="Pin issue uploads to support.wsprrypi.net independently of the package host")
parser.add_argument("--output-dir", type=Path, default=here / "public")
args = parser.parse_args()
inbox_origin = "https://support.wsprrypi.net"
if args.origin == inbox_origin and not args.support_inbox:
    parser.error("The Support Inbox issuer requires --support-inbox")
if args.release_version is not None and (not args.support_inbox or args.verify_hosted):
    parser.error("--release-version is only for local Support Inbox candidate builds")
if args.support_inbox and args.output_dir.resolve().is_relative_to(repo.resolve()):
    parser.error("Use --output-dir outside the checkout for a Support Inbox test package")
if args.invitation and (args.issue is not None or not args.support_inbox):
    parser.error("--invitation requires --support-inbox and no issue number")
if not re.fullmatch(r"https://[a-z0-9.-]+", args.origin) or not (args.invitation or re.fullmatch(r"[1-9][0-9]{0,9}", args.issue or "")):
    parser.error("Expected an HTTPS hostname and a positive issue number")
files = {
    "support_upload.py": repo / "scripts/support_upload.py",
    "__main__.py": here / "client.py",
    "collector.sh": repo / "scripts/collect-support-bundle.sh",
    "key.json": repo / "config/support-bundle-intake/wsprrypi-bundle-2026-01.public.json",
}
if args.support_inbox:
    files.update({
        "policy.py": here / "policy.py",
        "manifest_contract.py": repo / "scripts/maintainer/prepare_support_bundle_intake_manifest.py",
        "signing.json": repo / "config/support-bundle-intake/wsprrypi-intake-2026-01.public.json",
    })
    with tempfile.TemporaryDirectory() as tmp:
        header = Path(tmp) / "build_metadata.hpp"
        subprocess.run([sys.executable, repo / "scripts/generate_build_metadata.py", "--repo-root", repo,
                        "--output", header, "--project", "WsprryPi", "--executable", "wsprrypi",
                        *(["--release-version", args.release_version] if args.release_version is not None else [])],
                       stdout=subprocess.DEVNULL, check=True)
        version = re.search(r'^#define MAKE_TAG "([^"]+)"', header.read_text(), re.M).group(1)
        # policy.precedence checks the entire version, including the Git suffix.
        if len(version) > 128:
            parser.error("Support Inbox producer version exceeds 128 characters including build metadata")
buffer = io.BytesIO()
with zipfile.ZipFile(buffer, "w") as archive:
    if args.support_inbox:
        archive.writestr(zipfile.ZipInfo("support-inbox"), b"v2")
        archive.writestr(zipfile.ZipInfo("producer-version"), version.encode())
    for name, path in files.items():
        archive.writestr(zipfile.ZipInfo(name), path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
payload = buffer.getvalue()
digest = hashlib.sha256(payload).hexdigest()
filename = f"support-{digest}.pyz"
args.output_dir.mkdir(exist_ok=True)
(args.output_dir / filename).write_bytes(payload)
issuer = inbox_origin if args.support_inbox else args.origin
if args.verify_hosted:
    response = subprocess.run(["curl", "-fsS", "--proto", "=https", "--max-time", "20",
                               "--max-filesize", str(len(payload)), f"{args.origin}/{filename}"],
                              stdout=subprocess.PIPE)
    if response.returncode or response.stdout != payload:
        parser.exit(1, "Could not verify the hosted download against the local build.\n")
mode = "--invitation" if args.invitation else args.issue
command = (
    'set -eu; f=$(mktemp); trap \'rm -f "$f"\' EXIT; '
    f'curl -fsS --proto "=https" {args.origin}/{filename} -o "$f"; '
    f'echo "{digest}  $f" | sha256sum -c -; '
    f'sudo python3 -I "$f" {issuer} {mode}'
)
print("bash -c " + shlex.quote(command))
