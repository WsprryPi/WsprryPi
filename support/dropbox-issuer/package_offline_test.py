"""Exercise both pinned commands only in a fresh Debian container with --network none."""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import pty
import runpy
import select
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def encode(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def isolated_entry():
    # The shell has verified the real zip. Substitute only public signing trust
    # and external connections, then run its actual entry point.
    sys.argv = sys.argv[2:]
    sys.path.insert(0, sys.argv[0])
    import policy
    import support_upload
    import manifest_contract as contract
    read = zipfile.ZipFile.read
    trust = json.loads(read(zipfile.ZipFile(sys.argv[0]), "signing.json"))
    public = Path("public").read_bytes()[-32:]
    trust["public_key"]["value"] = encode(public)
    trust["fingerprint"]["value"] = hashlib.sha256(public).hexdigest()
    zipfile.ZipFile.read = lambda z, name: json.dumps(trust).encode() if name == "signing.json" else read(z, name)
    # Each command must reach the signed version checks independently of
    # earlier commands' rollback high-water marks.
    policy.STATE = Path(tempfile.mkdtemp(dir=Path.cwd()))
    invitation = sys.argv[-1] == "--invitation"
    directory = Path.cwd()
    events = []
    binding = {}

    class Connection:
        status = 200

        def __init__(self, host, timeout):
            self.host = host

        def request(self, method, path, body=None, headers=None):
            if method == "GET":
                assert self.host == "raw.githubusercontent.com"
                self.data = (directory / path.split("/")[-1]).read_bytes()
                return
            assert method == "POST"
            events.append(path)
            if self.host == "support.wsprrypi.net":
                if invitation:
                    assert path == "/v1/invitations/redeem"
                    binding.update(json.loads(body))
                    assert set(binding) == {"case_id", "artifact_id", "pin"} and binding.pop("pin") == "012345"
                else:
                    assert path == "/v1/issues/414/uploads"
                    assert body == b'{"client_protocol":2}'
                    assert headers == {"Content-Type": "application/json", "Cache-Control": "no-store"}
                    if os.environ.get("TEST_OLD_ISSUER"):
                        assert events == [path]
                        self.status = 400
                result = {k: "https://content.dropboxapi.com/apitul/" + k for k in ("bundle", "receipt")}
            else:
                assert self.host == "content.dropboxapi.com"
                if path.endswith("receipt"):
                    meta = json.loads(body)
                    assert meta["issue_url"] == (None if invitation else "https://github.com/WsprryPi/WsprryPi/issues/414")
                    assert meta["schema_version"] == 1 and all(meta[k] == v for k, v in binding.items())
                    assert b"012345" not in body
                result = {"content-hash": support_upload.hashes(body)[1]}
            self.data = json.dumps(result).encode()

        def getresponse(self):
            return self

        def read(self, limit):
            return self.data[:limit]

        def close(self):
            pass

    http.client.HTTPSConnection = Connection
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(sys.argv[0]) as app:
        def signed(**changes):
            values = dict(generation=3, published_at="2020-01-01T00:00:00Z", expires_at="2099-01-01T00:00:00Z",
                          status="active", minimum_client_protocol=2, minimum_upload_version=os.environ["TEST_MINIMUM_UPLOAD_VERSION"],
                          release_url="https://github.com/WsprryPi/WsprryPi/releases/latest", user_message=None,
                          bundle_key_id="wsprrypi-bundle-2026-01", direct_issue_upload=True, request_url=None)
            values.update(changes)
            Path("intake.json").write_bytes(contract.build_manifest(**values))
            signature = subprocess.check_output(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", "private",
                                                 "-in", "intake.json"])
            Path("intake.json.sig").write_text(json.dumps(dict(schema_version=1, algorithm="Ed25519",
                                                              key_id=trust["key_id"], signature=encode(signature))))

        def denied():
            try:
                policy.authorize(app, Path(tmp))
            except (ValueError, subprocess.CalledProcessError, contract.PreparationError):
                return
            raise AssertionError("Policy should be refused")

        signed(generation=1, status="disabled", direct_issue_upload=False, minimum_client_protocol=1)
        denied()
        major = int(app.read("producer-version").split(b".", 1)[0])
        signed(generation=2, minimum_upload_version=f"{major + 1}.0.0")
        denied()
        signed(expires_at="2021-01-01T00:00:00Z")
        denied()
        signed()
        Path("intake.json").write_bytes(Path("intake.json").read_bytes() + b" ")
        denied()
        signed()
        policy.authorize(app, Path(tmp))
        signed(user_message="mutation")
        denied()
        signed(generation=1)
        denied()
        signed()
    try:
        runpy.run_path(sys.argv[0], run_name="__main__")
    finally:
        if os.environ.get("TEST_OLD_ISSUER"):
            assert events == ["/v1/issues/414/uploads"]
    issuer = "/v1/invitations/redeem" if invitation else "/v1/issues/414/uploads"
    assert events == [issuer, "/apitul/bundle", "/apitul/receipt"]


def command_test(command, invitation, *, age_failure=False, old_issuer=False):
    pid, fd = pty.fork()
    if not pid:
        if old_issuer:
            os.environ["TEST_OLD_ISSUER"] = "1"
        os.execl("/bin/bash", "bash", "-c", command)
    prompts = [(b"Problem description", b"fixture"), (b"Private follow-up", b"private@example.invalid")] if invitation else []
    prompts += [(b"[y/N]", b"y"), (b"[y/N]", b"y")]
    if invitation:
        prompts.append((b"empty cancels", b"012345"))
    output = b""
    offset = 0
    while True:
        assert select.select([fd], [], [], 40)[0], "Terminal stalled"
        try:
            chunk = os.read(fd, 8192)
        except OSError:
            break
        if not chunk:
            break
        output += chunk
        if prompts and prompts[0][0] in output[offset:]:
            offset = len(output)
            os.write(fd, prompts.pop(0)[1] + b"\n")
    os.close(fd)
    assert b"unsandboxed" not in output.lower()
    assert b"012345" not in output and b"012345" not in command.encode()
    status = os.waitpid(pid, 0)[1]
    if old_issuer:
        assert status != 0 and not prompts and b"Incompatible issue upload protocol" in output, output[-1200:]
        assert b"Keep both files" in output and b"Both content hashes matched" not in output
        return
    if age_failure:
        assert status != 0 and len(prompts) == 2 and b"empty cancels" not in output
        assert b"Support collection or transfer failed" in output
        assert b"Both content hashes matched" not in output
        return
    assert status == 0 and not prompts and b"Both content hashes matched" in output, output[-1200:]


def check_candidate_options(revision):
    result = subprocess.run([sys.executable, HERE / "build.py", "https://support.wsprrypi.net",
                             "414", "--output-dir", "boundary"], capture_output=True, text=True)
    assert result.returncode and "requires --support-inbox" in result.stderr and not result.stdout
    assert not Path("boundary").exists()
    base = [sys.executable, HERE / "build.py", "https://packages.invalid", "414",
            "--output-dir", "boundary", "--release-version"]
    prefix = "4.0.0-"
    longest = prefix + "a" * (128 - len(prefix) - len(revision) - 1)
    for version, options, reason in [
        (longest, [], "only for local"),
        (longest, ["--support-inbox", "--verify-hosted"], "only for local"),
        ("4.0.0-rc.02", ["--support-inbox"], "leading zeros"),
        ("v4.0.0", ["--support-inbox"], "must be SemVer"),
        (longest + "a", ["--support-inbox"], "exceeds 128"),
    ]:
        result = subprocess.run([*base, version, *options], capture_output=True, text=True)
        assert result.returncode and reason in result.stderr and not result.stdout
        assert not Path("boundary").exists()
    subprocess.check_output([*base, longest, "--support-inbox"])
    package, = Path("boundary").glob("*.pyz")
    with zipfile.ZipFile(package) as app:
        assert app.read("producer-version").decode() == longest + "+" + revision


def main(before_commands=None, *, release_version=None):
    if not __debug__:
        raise SystemExit("Offline checks require Python assertions")
    assert Path("/.dockerenv").exists() and not any(int(p.read_text(), 16) & 1
        for p in Path("/sys/class/net").glob("*/flags") if p.parent.name != "lo")
    exe = Path("/usr/local/bin/wsprrypi")
    assert not exe.exists()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        revision = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
        check_candidate_options(revision)
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", "private"], check=True)
        subprocess.run(["openssl", "pkey", "-in", "private", "-pubout", "-outform", "DER", "-out", "public"], check=True)
        commands = []
        for mode in ("414", "--invitation"):
            commands.append(subprocess.check_output([sys.executable, HERE / "build.py", "https://packages.invalid",
                mode, "--support-inbox", "--output-dir", mode.strip("-"),
                *(["--release-version", release_version] if release_version is not None else [])], text=True))
        first, = Path("414").glob("*.pyz")
        assert first.read_bytes() == (Path("invitation") / first.name).read_bytes()
        with zipfile.ZipFile(first) as app:
            assert app.testzip() is None
            if release_version is not None:
                assert app.read("producer-version").decode() == release_version + "+" + revision
            for name, path in (("collector.sh", "collect-support-bundle.sh"), ("support_upload.py", "support_upload.py")):
                assert app.read(name) == (ROOT / "scripts" / path).read_bytes()
        os.environ["PATH"] = tmp + ":" + os.environ["PATH"]
        os.environ["TEST_MINIMUM_UPLOAD_VERSION"] = release_version or "3.2.0"
        for name, body in [("curl", 'cp "414/${4##*/}" "$6"'),
                           ("sudo", f'exec python3 -I {__file__} entry "$3" "$4" "$5"')]:
            Path(name).write_text("#!/bin/sh\n" + body + "\n")
            Path(name).chmod(0o700)
        if before_commands:
            before_commands(commands)
        command_test(commands[0], False, old_issuer=True)
        print("incompatible issue issuer PASS", flush=True)
        for state in ("absent", "broken", "stopped", "running"):
            if state != "absent":
                exe.write_text("#!/bin/sh\n" + ("exit 1" if state == "broken" else "echo fixture"))
                exe.chmod(0o700)
                Path("systemctl").write_text("#!/bin/sh\necho " + ("active" if state == "running" else "inactive"))
                Path("systemctl").chmod(0o700)
            for index, command in enumerate(commands):
                command_test(command, bool(index))
            print(state, "both commands PASS", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["entry"]:
        isolated_entry()
    elif len(sys.argv) == 3 and sys.argv[1] == "--release-version":
        main(release_version=sys.argv[2])
    elif len(sys.argv) == 1:
        main()
    else:
        raise SystemExit("usage: package_offline_test.py [--release-version VERSION]")
