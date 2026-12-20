"""Run in a disposable Debian container with the distribution age package installed."""
import contextlib
import hashlib
import io
import http.client
import http.server
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import support_upload
import client

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


class IntakeTest(unittest.TestCase):
    def test_invalid_pin_and_cancellation(self):
        for value in ("", "１２３４５６", "12345", "1234567", "12 345", "123456\\n"):
            with patch.object(client.getpass, "getpass", return_value=value), self.assertRaises(client.AllowanceUnavailable):
                client.read_pin()

    def test_denial_guidance(self):
        issue = client.DIRECT_ORIGIN + "/v1/issues/490/uploads"
        for status in (400, 403, 429, 503):
            for url, body in ((issue, None), (support_upload.REDEEM, b"{}"),
                              ("https://content.dropboxapi.com/apitul/bundle", b"test")):
                with self.subTest(status=status, url=url), patch.object(http.client, "HTTPSConnection") as conn:
                    conn.return_value.getresponse.return_value.status = status
                    if status == 503 or body == b"test":
                        error, message = ValueError, "returned HTTP"
                    elif url == issue and status == 400:
                        error, message = client.AllowanceUnavailable, "Incompatible issue upload protocol"
                    elif url == issue:
                        error, message = client.AllowanceUnavailable, "Issue upload unavailable.*private PIN.*--invitation"
                    else:
                        error, message = client.AllowanceUnavailable, "Invitation unavailable.*privately.*Never post"
                    with self.assertRaisesRegex(error, message) as failure:
                        support_upload.post(url, body)
                    self.assertNotRegex(str(failure.exception), "exhausted|closed|another attempt|incorrect")
                    conn.return_value.request.assert_called_once()

    def test_direct_package_and_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            command = subprocess.check_output([sys.executable, str(HERE / "build.py"),
                "https://packages.invalid", "490", "--support-inbox", "--output-dir", tmp], text=True)
            package, = root.glob("*.pyz")
            self.assertIn("https://packages.invalid/" + package.name, command)
            self.assertIn(client.hashes(package)[0], command)
            self.assertIn(client.DIRECT_ORIGIN + " 490", command)
            with zipfile.ZipFile(package) as z:
                self.assertEqual(z.read("support-inbox"), b"v2")
                self.assertEqual(z.read("support_upload.py"), (REPO / "scripts/support_upload.py").read_bytes())
                self.assertEqual(z.read("__main__.py"), (HERE / "client.py").read_bytes())
            self.assertEqual(subprocess.check_output([sys.executable, str(HERE / "build.py"),
                "https://packages.invalid", "490", "--support-inbox", "--output-dir", tmp], text=True), command)
            bundle, receipt = root / "bundle", root / "receipt"
            bundle.write_bytes(b"x" * client.MAX_ENCRYPTED)
            receipt.write_bytes(b"synthetic")
            bundle.chmod(0o600)
            receipt.chmod(0o600)
            expected = client.hashes(bundle)
            links = {k: "https://content.dropboxapi.com/apitul/" + k for k in ("bundle", "receipt")}
            def send():
                client.upload_pair(client.DIRECT_ORIGIN, "490", bundle, receipt, expected, b"synthetic")
            with patch.object(support_upload, "post", side_effect=[links, {"content-hash": expected[1]},
                    {"content-hash": client.hashes(receipt)[1]}]) as post:
                send()
                self.assertEqual(post.call_args_list[0].args, (client.DIRECT_ORIGIN + "/v1/issues/490/uploads",))
            for invalid in [dict(links, extra="bad"), dict(links, receipt=links["bundle"]),
                            dict(links, receipt="https://content.dropboxapi.com/apitul/../other"), dict(links, receipt="https://other.invalid/apitul/x")]:
                with patch.object(support_upload, "post", return_value=invalid) as post, self.assertRaises(ValueError):
                    send()
                self.assertEqual(post.call_count, 1)
            receipt.write_bytes(b"tampered!")
            with patch.object(support_upload, "post", side_effect=AssertionError()), self.assertRaises(ValueError):
                send()
            receipt.write_bytes(b"synthetic")
            with bundle.open("ab") as stream:
                stream.write(b"x")
            with patch.object(support_upload, "post", side_effect=AssertionError()), self.assertRaises(client.AllowanceUnavailable):
                send()

    def test_isolated_zip_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.check_output([sys.executable, str(HERE / "build.py"),
                "https://packages.invalid", "490", "--support-inbox", "--output-dir", tmp])
            app, = root.glob("*.pyz")
            for args, status in [(["--help"], 0), ([client.DIRECT_ORIGIN, "490", "--invitation"], 1)]:
                result = subprocess.run([sys.executable, "-I", str(app), *args], capture_output=True, text=True)
                self.assertEqual(result.returncode, status)
                self.assertIn("follow-up, even with an existing issue", result.stdout + result.stderr)
            # Isolated Python must use the packaged transport even next to a broken copy.
            (root / "support_upload.py").write_text("raise AssertionError()")
            result = subprocess.run([sys.executable, "-I", str(app), "invalid", "490"],
                                    cwd=root, capture_output=True, text=True)
            self.assertIn("Support collection or transfer failed", result.stderr)
            self.assertNotEqual(result.returncode, 0)

    def test_collect_encrypt_and_inspect_without_installation(self):
        # Exercise the production collector, age, HTTP request bodies, and maintainer
        # inspector. Only credentials, Dropbox, and the terminal answer are fixtures.
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            identity = work / "wsprrypi-bundle-2026-01.age-identity.txt"
            subprocess.run(["age-keygen", "-o", identity], check=True)
            identity.chmod(0o600)
            recipient = subprocess.check_output(["age-keygen", "-y", identity], text=True).strip()
            app = work / "package.pyz"
            with zipfile.ZipFile(app, "w") as archive:
                archive.write(REPO / "scripts/collect-support-bundle.sh", "collector.sh")
                archive.writestr("key.json", json.dumps(dict(recipient=recipient, key_id="wsprrypi-bundle-2026-01")))
            # Keep this run's private output directories inside the fixture.
            make_directory = tempfile.mkdtemp
            outputs = []

            def fixture_directory(*args, **kwargs):
                if kwargs.get("dir") == "/var/tmp":
                    kwargs["dir"] = work
                    path = make_directory(*args, **kwargs)
                    outputs.append(Path(path))
                    return path
                return make_directory(*args, **kwargs)

            self.enterContext(patch.object(tempfile, "mkdtemp", side_effect=fixture_directory))
            calls = []
            received = {"bundle": [], "receipt": []}
            issuer_status = 200
            mismatch = False

            class Endpoint(http.server.BaseHTTPRequestHandler):
                def do_POST(self):
                    size = int(self.headers["Content-Length"])
                    data = self.rfile.read(size)
                    calls.append(self.path)
                    status = 200
                    if self.path == "/v1/issues/490/uploads":
                        if self.server.direct:
                            self.server.test.assertEqual(self.headers.get_all("Content-Type"), ["application/json"])
                            self.server.test.assertEqual(self.headers.get_all("Content-Length"), ["21"])
                            self.server.test.assertEqual(data, b'{"client_protocol":2}')
                        else:
                            self.server.test.assertEqual(data, b"")
                        status = issuer_status
                        reply = {k: "https://content.dropboxapi.com/apitul/1/" + k for k in ("bundle", "receipt")}
                    else:
                        self.server.test.assertEqual(self.headers["Content-Type"], "application/octet-stream")
                        name = self.path.split("/")[-1]
                        received[name].append(hashlib.sha256(data).hexdigest())
                        (work / name).write_bytes(data)
                        digest = hashlib.sha256()
                        for i in range(0, len(data), 4194304):
                            digest.update(hashlib.sha256(data[i:i+4194304]).digest())
                        reply = {"content-hash": digest.hexdigest()}
                        if mismatch and name == "receipt":
                            reply["content-hash"] = "0" * 64
                        if name == "receipt" and len(received[name]) == 1:
                            status = 503
                    self.send_response(status)
                    self.end_headers()
                    self.wfile.write(json.dumps(reply).encode())

            with http.server.HTTPServer(("127.0.0.1", 0), Endpoint) as server:
                server.test = self
                server.direct = False
                threading.Thread(target=server.serve_forever, daemon=True).start()
                def local_connection(host, timeout):
                    self.assertIn(host, ("issuer.test", "content.dropboxapi.com", "support.wsprrypi.net"))
                    return http.client.HTTPConnection(*server.server_address, timeout=timeout)
                with patch.object(sys, "argv", [str(app)]), patch.object(client, "confirm", return_value=True), \
                        patch.object(http.client, "HTTPSConnection", side_effect=local_connection):
                    client.main("https://issuer.test", "490")
                expected = ["/v1/issues/490/uploads", "/apitul/1/bundle", "/apitul/1/receipt"]
                self.assertEqual(calls, expected * 2)
                for attempts in received.values():
                    self.assertEqual(len(attempts), 2)
                    self.assertEqual(attempts[0], attempts[1])
                receipt = json.loads((work / "receipt").read_bytes())
                self.assertEqual(receipt["issue_url"], "https://github.com/WsprryPi/WsprryPi/issues/490")
                self.assertEqual(receipt["encrypted_sha256"], received["bundle"][0])
                candidate = outputs[0] / receipt["archive_filename"]
                self.assertEqual(client.hashes(candidate)[0], receipt["archive_sha256"])
                collection = json.loads((candidate.parent / (candidate.name + ".result.json")).read_bytes())
                self.assertEqual(receipt["case_id"], collection["case_id"])
                # The maintainer inspector decrypts and validates this exact pair, including the case binding.
                for name in received:
                    (work / name).chmod(0o600)
                subprocess.run([sys.executable, str(REPO / "scripts/maintainer/inspect_received_support_bundle.py"),
                                "--ciphertext", work / "bundle", "--receipt", work / "receipt",
                                "--identity", identity, "--work-directory", work], check=True)
                with patch.object(sys, "argv", [str(app)]), patch.object(http.client, "HTTPSConnection", side_effect=local_connection):
                    for issuer_status in (403, 429):
                        calls.clear()
                        with patch.object(client, "confirm", side_effect=[True, True]), self.assertRaises(client.AllowanceUnavailable):
                            client.main("https://issuer.test", "490")
                        self.assertEqual(calls, expected[:1])
                    calls.clear()
                    issuer_status = 200
                    mismatch = True
                    output = io.StringIO()
                    with patch.object(client, "confirm", side_effect=[True, True, False]), contextlib.redirect_stdout(output), self.assertRaises(SystemExit):
                        client.main("https://issuer.test", "490")
                    self.assertEqual(calls, expected)
                    self.assertNotIn("Dropbox accepted", output.getvalue())
                calls.clear()
                server.direct = True
                with patch.object(sys, "argv", [str(app)]), patch.object(client, "confirm", side_effect=[True, True]), \
                        patch.object(http.client, "HTTPSConnection", side_effect=local_connection), \
                        self.assertRaisesRegex(client.AllowanceUnavailable, "unconfirmed"):
                    with zipfile.ZipFile(app, "a") as archive:
                        archive.writestr("support-inbox", b"v2")
                    with patch.object(client, "check_policy", return_value=("digest", "wsprrypi-bundle-2026-01", recipient)):
                        client.main(client.DIRECT_ORIGIN, "490")
                self.assertEqual(calls, expected)
                server.shutdown()
            with patch.object(sys, "argv", [str(app)]), patch.object(client, "confirm", return_value=False), \
                    patch.object(support_upload, "post", side_effect=AssertionError("Unexpected network request")):
                client.main(client.DIRECT_ORIGIN, "490")
            retained = outputs[-1]
            self.assertEqual(len(list(retained.glob("*.tar.gz"))), 1)
            self.assertFalse(list(retained.glob("*.age")))


if __name__ == "__main__":
    unittest.main()
