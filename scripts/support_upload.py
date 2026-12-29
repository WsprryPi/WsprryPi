"""Shared WsprryPi HTTPS transport. The installed entry point reads only backend input."""
import datetime
import hashlib
import http.client
import io
import json
import os
import re
import signal
import stat
import sys
from pathlib import Path
from urllib.parse import urlsplit

DIRECT_ORIGIN = "https://support.wsprrypi.net"
MAX_ENCRYPTED = 25 * 1024 * 1024
MAX_ARCHIVE = 64 * 1024 * 1024
REDEEM = DIRECT_ORIGIN + "/v1/invitations/redeem"
BLOCK = 4 * 1024 * 1024


def hashes(path):
    """Return ordinary SHA-256 and Dropbox's hash of 4 MiB block hashes."""
    normal, dropbox = hashlib.sha256(), hashlib.sha256()
    with (io.BytesIO(path) if isinstance(path, bytes) else path.open("rb")) as stream:
        while chunk := stream.read(BLOCK):
            normal.update(chunk)
            dropbox.update(hashlib.sha256(chunk).digest())
    return normal.hexdigest(), dropbox.hexdigest()


class AllowanceUnavailable(Exception):
    """Submission stopped before sending files to Dropbox."""


def valid_link(url):
    prefix = "https://content.dropboxapi.com/apitul/"
    if not isinstance(url, str) or not url.startswith(prefix) or len(url) > 8192:
        return False
    path, separator, query = url[len(prefix):].partition("?")
    # Temporary links can contain a version segment before the opaque token.
    return (all(re.fullmatch(r"[A-Za-z0-9_~+=-][A-Za-z0-9_.~+=-]*", part)
                for part in path.split("/"))
            and (not separator or bool(re.fullmatch(r"[A-Za-z0-9_~.%=&+/-]+", query))))


def snapshot(path, maximum):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o077
                or not 0 < info.st_size <= maximum):
            raise AllowanceUnavailable("Unsafe file or invalid upload size. Keep local files.")
        data = stream.read(maximum + 1)
        if len(data) != info.st_size:
            raise ValueError("File changed")
        return data


def upload_pair(origin, issue, encrypted, receipt, cipher_hashes, expected_receipt, pin=None):
    cipher = snapshot(encrypted, MAX_ENCRYPTED if origin == DIRECT_ORIGIN else MAX_ARCHIVE + BLOCK)
    sidecar = snapshot(receipt, 16384)
    if sidecar != expected_receipt or hashes(cipher) != cipher_hashes:
        raise ValueError("Files changed after approval")
    previous = signal.signal(signal.SIGALRM, transfer_timeout)
    signal.alarm(180)
    try:
        transfer(origin, issue, cipher, sidecar, pin)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def transfer_timeout(*_):
    raise TimeoutError("Transfer deadline reached")


def transfer(origin, issue, cipher, sidecar, pin=None):
    if issue is None:
        if origin != DIRECT_ORIGIN or not isinstance(pin, str) or not re.fullmatch("[0-9]{6}", pin):
            raise ValueError("Invalid invitation")
        meta = json.loads(sidecar, object_pairs_hook=unique)
        if (meta["issue_url"] is not None or meta["project_id"] != "wsprrypi"
                or type(meta["schema_version"]) is not int or meta["schema_version"] != 1
                or not re.fullmatch("[a-f0-9]{32}", meta["artifact_id"])
                or not re.fullmatch("[0-9A-HJKMNP-TV-Z]{4}(-[0-9A-HJKMNP-TV-Z]{4}){2}", meta["case_id"])
                or meta["encrypted_sha256"] != hashes(cipher)[0]):
            raise ValueError("Wrong invitation pair")
        links = post(REDEEM, json.dumps({"pin": pin, "case_id": meta["case_id"],
                                         "artifact_id": meta["artifact_id"]}).encode())
    else:
        if (pin is not None or not re.fullmatch(r"https://[a-z0-9.-]+", origin)
                or not re.fullmatch(r"[1-9][0-9]{0,9}", issue)):
            raise ValueError("Invalid issuer or issue")
        links = post(f"{origin}/v1/issues/{issue}/uploads")
    if (not isinstance(links, dict) or set(links) != {"bundle", "receipt"}
            or not all(valid_link(link) for link in links.values())
            or links["bundle"] == links["receipt"]):
        raise ValueError("Invalid upload links")
    for label, data in (("bundle", cipher), ("receipt", sidecar)):
        result = post(links[label], data)
        if not isinstance(result, dict) or result.get("content-hash") != hashes(data)[1]:
            raise ValueError("Dropbox content hash mismatch")


def unique(items):
    fields = dict(items)
    if len(fields) != len(items):
        raise ValueError("Duplicate field")
    return fields


def post(url, payload=None):
    dest = urlsplit(url)
    if dest.scheme != "https" or dest.username or dest.password or dest.fragment:
        raise ValueError("Invalid HTTPS destination")
    if payload and url != REDEEM and (dest.netloc != "content.dropboxapi.com" or not dest.path.startswith("/apitul/")):
        raise ValueError("Unexpected Dropbox destination")
    direct_issue = payload is None and re.fullmatch(
        re.escape(DIRECT_ORIGIN) + r"/v1/issues/[1-9][0-9]{0,9}/uploads", url) is not None
    conn = http.client.HTTPSConnection(dest.hostname, timeout=90)
    target = dest.path + ("?" + dest.query if dest.query else "")
    try:
        if direct_issue:
            # Exact Option B bytes. Never retry with the legacy empty request.
            conn.request("POST", target, b'{"client_protocol":2}',
                         {"Content-Type": "application/json", "Cache-Control": "no-store"})
        elif url == REDEEM:
            conn.request("POST", target, payload, {"Content-Type": "application/json", "Cache-Control": "no-store"})
        elif payload:
            conn.request("POST", target, payload, {"Content-Type": "application/octet-stream"})
        else:
            conn.request("POST", target, b"")
        result = conn.getresponse()
        if direct_issue and result.status == 400:
            raise AllowanceUnavailable("Incompatible issue upload protocol. No files sent. Keep both files and ask the maintainer for an updated command.")
        if url == REDEEM and result.status in (400, 403, 429):
            raise AllowanceUnavailable("Invitation unavailable. Keep both files and contact the maintainer privately. Never post your PIN on GitHub.")
        if payload is None and result.status in (403, 429):
            raise AllowanceUnavailable("Issue upload unavailable. Keep both files and contact the maintainer. "
                                       "For another submission, request a private PIN and collect a new bundle with --invitation.")
        if result.status != 200:
            raise ValueError(f"{dest.hostname} returned HTTP {result.status}")
        data = result.read(16385)
        if len(data) > 16384:
            raise ValueError("Oversized response")
        return json.loads(data, object_pairs_hook=unique)
    finally:
        conn.close()


def approved_pair(request):
    # The exact serialized receipt is retained by the manager at creation.
    expected = request["receipt"].encode()
    meta = json.loads(expected, object_pairs_hook=unique)
    pin = request.get("invitation_pin")
    if (request["issue"] is None) != ("invitation_pin" in request):
        raise ValueError("Conflicting destination")
    if request["issue"] is None and (not isinstance(pin, str) or not re.fullmatch("[0-9]{6}", pin)):
        raise ValueError("Invalid invitation")
    issue = None if request["issue"] is None else re.fullmatch(r"https://github[.]com/WsprryPi/WsprryPi/issues/([1-9][0-9]{0,9})",
                         request["issue"]).group(1)
    case, job = request["case"], request["job"]
    stem = f"wsprrypi-support-{case}-{job}"
    root = Path(request["directory"])
    fields = {"schema_version", "project_id", "case_id", "artifact_id", "created_at_utc",
              "archive_filename", "archive_size", "archive_sha256", "encrypted_filename",
              "encrypted_size", "encrypted_sha256", "bundle_encryption_key_id", "issue_url", "upload_state"}
    directory = root.lstat()
    if (not stat.S_ISDIR(directory.st_mode) or directory.st_uid != os.geteuid()
            or stat.S_IMODE(directory.st_mode) != 0o700 or not root.is_absolute()
            or set(meta) != fields or type(meta["schema_version"]) is not int
            or type(meta["archive_size"]) is not int or type(meta["encrypted_size"]) is not int
            or root.name != job or not re.fullmatch("[a-f0-9]{32}", job)
            or not re.fullmatch("[0-9A-HJKMNP-TV-Z]{4}(-[0-9A-HJKMNP-TV-Z]{4}){2}", case)
            or meta["case_id"] != case or meta["artifact_id"] != job
            or meta["issue_url"] != request["issue"] or meta["project_id"] != "wsprrypi"
            or meta["schema_version"] != 1 or meta["upload_state"] != "encrypted_artifact_downloaded"
            or meta["bundle_encryption_key_id"] != request["key"]
            or meta["encrypted_filename"] != stem + ".tar.gz.age"
            or Path(meta["archive_filename"]).name != meta["archive_filename"]):
        raise ValueError("Wrong identity")
    sidecar = snapshot(root / (stem + ".receipt.json"), 16384)
    if expected != sidecar:
        raise ValueError("Changed receipt")
    for kind in ("archive", "encrypted"):
        path = root / meta[kind + "_filename"]
        if stat.S_IMODE(path.lstat().st_mode) != 0o400:
            raise ValueError("Unsealed file")
        data = snapshot(path, MAX_ENCRYPTED)
        if len(data) != meta[kind + "_size"] or hashes(data)[0] != meta[kind + "_sha256"]:
            raise ValueError("Changed artifact")
        if kind == "archive":
            del data
    expiry = datetime.datetime.strptime(request["expires"], "%Y-%m-%dT%H:%M:%SZ")
    if expiry.replace(tzinfo=datetime.timezone.utc) <= datetime.datetime.now(datetime.timezone.utc):
        raise ValueError("Expired")
    return issue, data, sidecar, pin


def main():
    signal.alarm(180)
    try:
        pair = approved_pair(json.loads(sys.stdin.buffer.read(32769), object_pairs_hook=unique))
    except Exception:
        return 2
    try:
        transfer(DIRECT_ORIGIN, *pair)
    except AllowanceUnavailable:
        return 2
    except Exception:
        return 3
    return 10  # Explicit confirmation. An empty or truncated helper cannot report delivery.


if __name__ == "__main__":
    sys.exit(main())
