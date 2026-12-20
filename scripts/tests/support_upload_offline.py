"""Run only inside a disposable, network-disabled Debian build container."""
import hashlib
import http.client
import json
from pathlib import Path
import runpy
import subprocess
import sys

ROOT = Path("/work")
HELPER = Path("/usr/local/lib/wsprrypi/support_upload.py")
MODE = Path("/tmp/wsprrypi-isolated-upload-fixture")
TRACE = Path("/tmp/wsprrypi-upload-events")


def provider():
    # Execute the exact staged module with only HTTPSConnection replaced.
    mode = MODE.read_text()
    links = {name: "https://content.dropboxapi.com/apitul/1/" + name for name in ("bundle", "receipt")}

    invitation = mode.startswith("invite-")
    mode = mode.removeprefix("invite-")

    class Local:
        def __init__(self, host, timeout):
            self.host = host
            self.status = 200

        def request(self, method, path, body, headers=None):
            assert method == "POST"
            with TRACE.open("a") as log:
                print(path, file=log)
            if self.host == "support.wsprrypi.net":
                if invitation:
                    assert path == "/v1/invitations/redeem" and headers["Content-Type"] == "application/json"
                    self.binding = json.loads(body)
                    assert set(self.binding) == {"case_id", "artifact_id", "pin"}
                    assert self.binding["pin"] == "012345" and self.binding["case_id"] == "7K3M-9QFX-2DPB"
                    Local.artifact = self.binding["artifact_id"]
                    if mode in ("expired-pin", "revoked", "rejected", "consumed"):
                        self.status = 403
                else:
                    assert path == "/v1/issues/414/uploads"
                    assert body == b'{"client_protocol":2}'
                    assert headers == {"Content-Type": "application/json", "Cache-Control": "no-store"}
                    if mode in ("incompatible", "closed"):
                        self.status = 400 if mode == "incompatible" else 403
                if mode == "cancel":
                    import time
                    Path("/tmp/wsprrypi-upload-started").touch()
                    time.sleep(30)
                if mode == "timeout":
                    raise TimeoutError()
                if mode == "quota":
                    self.status = 429
                if mode == "down":
                    self.status = 503
                if mode == "redirect":
                    self.status = 302
                self.reply = links
            else:
                assert self.host == "content.dropboxapi.com"
                assert headers == {"Content-Type": "application/octet-stream"}
                if path == "/apitul/1/bundle":
                    assert body == (b"encrypted:def" if invitation else b"encrypted:abc")
                    if mode == "partial":
                        raise ConnectionError()
                else:
                    assert path == "/apitul/1/receipt"
                    receipt = json.loads(body)
                    if invitation:
                        assert receipt["issue_url"] is None and receipt["artifact_id"] == Local.artifact
                        assert b"012345" not in body
                    else:
                        assert receipt["issue_url"].endswith("/414")
                    assert receipt["encrypted_sha256"] == hashlib.sha256(b"encrypted:def" if invitation else b"encrypted:abc").hexdigest()
                digest = hashlib.sha256(hashlib.sha256(body).digest()).hexdigest()
                self.reply = {"content-hash": "0"*64 if mode == "mismatch" and path.endswith("receipt") else digest}

        def getresponse(self):
            return self

        def read(self, limit):
            return json.dumps(self.reply).encode()

        def close(self):
            pass

    if mode in ("receipt", "cipher", "archive", "expired", "job", "case"):
        import io
        request = json.load(sys.stdin)
        meta = json.loads(request["receipt"])
        root = Path(request["directory"])
        if mode in ("job", "case"):
            request[mode] = "a"*32 if mode == "job" else "ABCD-ABCD-ABCD"
        elif mode == "expired":
            request["expires"] = "2000-01-01T00:00:00Z"
        else:
            paths = {"receipt": next(root.glob("*.receipt.json")), "cipher": root / meta["encrypted_filename"],
                     "archive": root / meta["archive_filename"]}
            path = paths[mode]
            path.write_bytes(b"x" * path.stat().st_size)
        sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(request).encode()))
    http.client.HTTPSConnection = Local
    runpy.run_path(str(ROOT / "scripts/support_upload.py"), run_name="__main__")


def fixture(mode):
    MODE.write_text(mode)
    TRACE.write_text("")
    if mode != "missing" and not HELPER.exists():
        HELPER.parent.mkdir(parents=True, exist_ok=True)
        HELPER.write_bytes(Path(__file__).read_bytes())
    return subprocess.Popen([ROOT / "src/build/bin/support_bundle_http_test", "--offline-invitation" if mode.startswith("invite-") else "--offline-upload"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def main():
    if not __debug__:
        raise SystemExit("Offline checks require Python assertions")
    external = any(int(flags.read_text(), 16) & 1 for flags in Path("/sys/class/net").glob("*/flags")
                   if flags.parent.name != "lo")
    if not Path("/.dockerenv").exists() or external or HELPER.exists():
        raise SystemExit("Requires a fresh network-disabled container without an installed helper")
    for mode, expected, count in [
        ("missing", "unavailable", 0), ("receipt", "unavailable", 0), ("cipher", "unavailable", 0),
        ("archive", "unavailable", 0), ("expired", "unavailable", 0),
        ("cancel", "cancel", 1), ("stale", "stale", 0), ("quota", "unavailable", 1),
        ("incompatible", "unavailable", 1), ("closed", "unavailable", 1),
        ("redirect", "uncertain", 1), ("timeout", "uncertain", 1), ("partial", "uncertain", 2),
        ("mismatch", "uncertain", 3), ("success", "delivered", 3),
        ("invite-success", "delivered", 3), ("invite-timeout", "uncertain", 1), ("invite-down", "uncertain", 1),
        ("invite-partial", "uncertain", 2), ("invite-mismatch", "uncertain", 3),
        ("invite-job", "unavailable", 0), ("invite-case", "unavailable", 0),
        *(("invite-" + reason, "unavailable", 1)
          for reason in ("expired-pin", "revoked", "rejected", "consumed", "quota"))
    ]:
        child = fixture(mode)
        output, _ = child.communicate(expected + "\n", timeout=25)
        assert child.returncode == 0 and output.startswith("READY "), mode
        assert len(TRACE.read_text().splitlines()) == count, mode
        print(mode, "PASS", flush=True)


if __name__ == "__main__":
    if Path(__file__) == HELPER:
        provider()
    else:
        main()
