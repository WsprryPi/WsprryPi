"""Private WsprryPi support intake for a terminal on a Raspberry Pi."""
import datetime
import hashlib
import http.client
import json
import os
import re
import secrets
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

DIRECT_ORIGIN = "https://support.wsprrypi.net"
MAX_ENCRYPTED = 25 * 1024 * 1024
MAX_ARCHIVE = 64 * 1024 * 1024
BLOCK = 4 * 1024 * 1024


def hashes(path):
    """Return ordinary SHA-256 and Dropbox's hash of 4 MiB block hashes."""
    normal, dropbox = hashlib.sha256(), hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(BLOCK):
            normal.update(chunk)
            dropbox.update(hashlib.sha256(chunk).digest())
    return normal.hexdigest(), dropbox.hexdigest()


class AllowanceUnavailable(Exception):
    """The issuer cannot grant this issue another upload attempt."""


def valid_link(url):
    return isinstance(url, str) and re.fullmatch(
        r"https://content[.]dropboxapi[.]com/apitul/[^\s#\\]+", url) is not None


def upload_pair(origin, issue, encrypted, receipt, cipher_dropbox):
    if origin == DIRECT_ORIGIN and not 0 < encrypted.stat().st_size <= MAX_ENCRYPTED:
        raise AllowanceUnavailable("Encrypted bundle exceeds 25 MiB or is empty. Keep the local files.")
    if not 0 < receipt.stat().st_size <= 16384:
        raise AllowanceUnavailable("Invalid receipt size. Keep the local files.")
    links = post(f"{origin}/v1/issues/{issue}/uploads")
    if (not isinstance(links, dict) or set(links) != {"bundle", "receipt"}
            or not all(valid_link(link) for link in links.values())
            or links["bundle"] == links["receipt"]):
        raise ValueError("Invalid upload links")
    for label, path, expected in (("bundle", encrypted, cipher_dropbox), ("receipt", receipt, hashes(receipt)[1])):
        result = post(links[label], path)
        if not isinstance(result, dict) or result.get("content-hash") != expected:
            raise ValueError("Dropbox content hash mismatch")


def post(url, path=None):
    dest = urlsplit(url)
    if dest.scheme != "https" or dest.username or dest.password or dest.fragment:
        raise ValueError("Invalid HTTPS destination")
    if path and (dest.netloc != "content.dropboxapi.com" or not dest.path.startswith("/apitul/")):
        raise ValueError("Unexpected Dropbox destination")
    conn = http.client.HTTPSConnection(dest.hostname, timeout=90)
    target = dest.path + ("?" + dest.query if dest.query else "")
    try:
        if path:
            with path.open("rb") as body:
                conn.request("POST", target, body, {"Content-Type": "application/octet-stream",
                                                    "Content-Length": str(path.stat().st_size)})
        else:
            conn.request("POST", target, b"")
        result = conn.getresponse()
        if path is None and result.status in (403, 429):
            reason = "closed or expired" if result.status == 403 else "exhausted"
            raise AllowanceUnavailable(f"Upload allowance {reason}. Ask the maintainer in the issue for another attempt. Local files are retained.")
        if result.status != 200:
            raise ValueError(f"{dest.hostname} returned HTTP {result.status}")
        data = result.read(16385)
        if len(data) > 16384:
            raise ValueError("Oversized response")
        return json.loads(data)
    finally:
        conn.close()


def packaged_age(work):
    executable = Path("/usr/bin/age")
    if executable.is_file():
        return executable
    print("Fetching the distribution's age package for this run.")
    subprocess.run(["apt-get", "-o", "APT::Get::AllowUnauthenticated=false", "download", "age"], cwd=work, check=True)
    package, = work.glob("age_*.deb")
    subprocess.run(["dpkg-deb", "-x", package, work / "age-package"], check=True)
    return work / "age-package/usr/bin/age"


def confirm(prompt):
    with open("/dev/tty", "w", encoding="utf-8") as output:
        print(prompt + " [y/N] ", file=output, end="", flush=True)
    with open("/dev/tty", encoding="utf-8") as tty:
        return tty.readline().strip().lower() in ("y", "yes")


def main(origin, issue):
    if not re.fullmatch(r"https://[a-z0-9.-]+", origin) or not re.fullmatch(r"[1-9][0-9]{0,9}", issue):
        raise ValueError("Expected an HTTPS Worker origin and issue number")
    os.umask(0o077)
    os.chdir("/")
    case = "-".join("".join(secrets.choice("0123456789ABCDEFGHJKMNPQRSTVWXYZ") for _ in range(4)) for _ in range(3))
    artifact = secrets.token_hex(16)
    issue_url = "https://github.com/WsprryPi/WsprryPi/issues/" + issue
    out = Path(tempfile.mkdtemp(prefix="wsprrypi-support-", dir="/var/tmp"))
    print(f"Keeping private support files in {out}", flush=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work = Path(tmp)
        with zipfile.ZipFile(sys.argv[0]) as app:
            if "support-inbox" in app.namelist() and origin != DIRECT_ORIGIN:
                raise ValueError("Wrong Support Inbox issuer")
            key = json.loads(app.read("key.json"))
            collector = work / "collector.sh"
            collector.write_bytes(app.read("collector.sh"))
        # The installed version may be unknowable after a broken installation.
        subprocess.run(["bash", str(collector), "--case-id", case, "--github-issue", issue_url,
                        "--project-version", "0.0.0-unknown", "--output-dir", str(out)], check=True)
        result_path, = out.glob("*.result.json")
        result = json.loads(result_path.read_bytes())
        archive = out / result["archive_filename"]
        archive_size = archive.stat().st_size
        if not 0 < archive_size <= MAX_ARCHIVE:
            raise ValueError("Archive exceeds intake size limit or is empty")
        digest, _ = hashes(archive)
        if not result["manifest_included"] or result["case_id"] != case or digest != result["sha256"]:
            raise ValueError("Archive verification failed")
        with tarfile.open(archive, "r:gz") as bundle:
            manifest = json.load(bundle.extractfile("bundle/manifest.json"))
        print(f"Case {case} for issue #{issue}: {archive} ({archive_size} bytes)")
        print("Includes:", ", ".join(manifest["privacy_categories"]))
        for warning in manifest["collection_warnings"]:
            print("Collection warning:", warning)
        print(f"Inspect from another SSH session with: sudo tar -tzf {archive}")
        print(f"Read a listed text file with: sudo tar -xOzf {archive} bundle/README.txt")
        print("The readable .tar.gz stays on the Pi. The receipt includes the original filename (which can contain the hostname), sizes, hashes, and issue number.")
        if not confirm("Encrypt the reviewed archive and send the .tar.gz.age and JSON receipt to Dropbox?"):
            print("Cancelled. The readable archive is available locally.")
            return
        name = f"wsprrypi-support-{case}-{artifact}.tar.gz.age"
        encrypted = out / name
        subprocess.run([str(packaged_age(work)), "-r", key["recipient"], "-o", str(encrypted), str(archive)], check=True)
        if hashes(archive)[0] != digest:
            raise ValueError("Archive changed after review")
        cipher_sha, cipher_dropbox = hashes(encrypted)
        receipt = out / (name + ".receipt.json")
        receipt.write_text(json.dumps(dict(
            schema_version=1, project_id="wsprrypi", case_id=case, artifact_id=artifact,
            created_at_utc=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            archive_filename=archive.name, archive_size=archive_size, archive_sha256=digest,
            encrypted_filename=name, encrypted_size=encrypted.stat().st_size, encrypted_sha256=cipher_sha,
            bundle_encryption_key_id=key["key_id"], issue_url=issue_url,
            upload_state="encrypted_artifact_downloaded",
        )) + "\n")
        while True:
            try:
                upload_pair(origin, issue, encrypted, receipt, cipher_dropbox)
                break
            except (OSError, http.client.HTTPException, KeyError, ValueError) as error:
                if origin == DIRECT_ORIGIN:
                    raise AllowanceUnavailable("Upload unconfirmed. Keep both files and ask the maintainer to check before retrying.") from None
                print(f"Upload incomplete: {error}. Local files are retained.", file=sys.stderr)
                if not confirm("Request fresh links and retry the same files?"):
                    raise SystemExit(1)
    print(f"Dropbox accepted the encrypted bundle and receipt. Both content hashes matched. Maintainer review is pending. Post only case ID {case} in issue #{issue}.")


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (AllowanceUnavailable, OSError, ValueError, subprocess.CalledProcessError, http.client.HTTPException) as exc:
        sys.exit(f"Support collection or transfer failed: {exc}")
