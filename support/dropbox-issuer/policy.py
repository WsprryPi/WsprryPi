"""Standalone policy verification. Uses the packaged producer version, never the station."""
import datetime
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import stat
import subprocess

import manifest_contract as contract
from support_upload import DIRECT_ORIGIN, unique

STATE = Path("/var/lib/wsprrypi-support-ssh")
PATH = "/WsprryPi/support-intake/main/wsprrypi/intake.json"


def fetch(suffix, limit):
    conn = http.client.HTTPSConnection("raw.githubusercontent.com", timeout=15)
    try:
        conn.request("GET", PATH + suffix, headers={"Cache-Control": "no-cache"})
        response = conn.getresponse()
        data = response.read(limit + 1)
        if response.status != 200 or not 0 < len(data) <= limit:
            raise ValueError("Policy unavailable")
        return data
    finally:
        conn.close()


def precedence(version):
    match = contract.SEMVER.fullmatch(version)
    if not match or len(version) > 128:
        raise ValueError("Invalid producer version")
    pre = match[4]
    return (int(match[1]), int(match[2]), int(match[3]), pre is None,
            tuple((0, int(x)) if x.isdigit() else (1, x) for x in pre.split(".")) if pre else ())


def remember(generation, digest):
    STATE.mkdir(mode=0o700, exist_ok=True)
    info = STATE.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("Unsafe policy directory")
    current = STATE / "generation"
    with (STATE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            previous, fingerprint = json.loads(current.read_bytes())
        except FileNotFoundError:
            previous, fingerprint = 0, ""
        if type(previous) is not int or previous < 0 or not isinstance(fingerprint, str):
            raise ValueError("Invalid policy state")
        if generation < previous or (generation == previous and fingerprint != digest):
            raise ValueError("Policy rollback")
        pending = STATE / "pending"
        with pending.open("w") as stream:
            json.dump([generation, digest], stream)
            stream.flush()
            os.fsync(stream.fileno())
        pending.replace(current)
        directory = os.open(STATE, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def authorize(app, work):
    for name in ("signing.json", "key.json"):
        (work / name).write_bytes(app.read(name))
    signing, public = contract.signing_metadata(work / "signing.json")
    bundle, recipient = contract.bundle_metadata(work / "key.json")
    raw = fetch("", contract.MAX_MANIFEST_BYTES)
    envelope = json.loads(fetch(".sig", contract.MAX_ENVELOPE_BYTES), object_pairs_hook=unique)
    contract.exact_keys(envelope, {"schema_version", "key_id", "algorithm", "signature"})
    if (type(envelope["schema_version"]) is not int or envelope["schema_version"] != 1
            or envelope["algorithm"] != "Ed25519" or envelope["key_id"] != signing):
        raise ValueError("Wrong signing identity")
    (work / "signature").write_bytes(contract.canonical_base64url(envelope["signature"], 64))
    (work / "key.der").write_bytes(contract.ED25519_SPKI_PREFIX + public)
    (work / "policy").write_bytes(raw)
    subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", "key.der", "-keyform", "DER",
                    "-rawin", "-in", "policy", "-sigfile", "signature"], cwd=work, check=True,
                   capture_output=True, timeout=10)
    value = json.loads(raw, object_pairs_hook=unique)
    active = value["status"] == "active"
    expected = contract.build_manifest(
        generation=value["generation"], published_at=value["published_at"], expires_at=value["expires_at"],
        status=value["status"], minimum_client_protocol=value["minimum_client_protocol"],
        minimum_upload_version=value["minimum_upload_version"], request_url=None,
        release_url=value["release_url"], user_message=value["user_message"],
        bundle_key_id=bundle, direct_issue_upload=active)
    now = datetime.datetime.now(datetime.timezone.utc)
    if (expected != raw or not contract.parse_utc(value["published_at"]) <= now < contract.parse_utc(value["expires_at"])):
        raise ValueError("Invalid or expired policy")
    digest = hashlib.sha256(raw).hexdigest()
    remember(value["generation"], digest)
    if (not active or value["issue_upload_origin"] != DIRECT_ORIGIN or
            precedence(app.read("producer-version").decode()) < precedence(value["minimum_upload_version"])):
        raise ValueError("Submission disabled or upgrade required")
    return digest, bundle, recipient
