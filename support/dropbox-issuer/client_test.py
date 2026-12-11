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

import client

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


class IntakeTest(unittest.TestCase):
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
                        self.server.test.assertEqual(data, b"")
                        status = issuer_status
                        reply = {k: "https://content.dropboxapi.com/apitul/" + k for k in ("bundle", "receipt")}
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
                threading.Thread(target=server.serve_forever, daemon=True).start()
                def local_connection(host, timeout):
                    self.assertIn(host, ("issuer.test", "content.dropboxapi.com"))
                    return http.client.HTTPConnection(*server.server_address, timeout=timeout)
                with patch.object(sys, "argv", [str(app)]), patch.object(client, "confirm", return_value=True), \
                        patch.object(http.client, "HTTPSConnection", side_effect=local_connection):
                    client.main("https://issuer.test", "490")
                expected = ["/v1/issues/490/uploads", "/apitul/bundle", "/apitul/receipt"]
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
                        with patch.object(client, "confirm", side_effect=[True]), self.assertRaises(client.AllowanceUnavailable):
                            client.main("https://issuer.test", "490")
                        self.assertEqual(calls, expected[:1])
                    calls.clear()
                    issuer_status = 200
                    mismatch = True
                    output = io.StringIO()
                    with patch.object(client, "confirm", side_effect=[True, False]), contextlib.redirect_stdout(output), self.assertRaises(SystemExit):
                        client.main("https://issuer.test", "490")
                    self.assertEqual(calls, expected)
                    self.assertNotIn("Dropbox accepted", output.getvalue())
                server.shutdown()
            with patch.object(sys, "argv", [str(app)]), patch.object(client, "confirm", return_value=False), \
                    patch.object(client, "post", side_effect=AssertionError("Unexpected network request")):
                client.main("https://issuer.test", "490")
            retained = outputs[-1]
            self.assertEqual(len(list(retained.glob("*.tar.gz"))), 1)
            self.assertFalse(list(retained.glob("*.age")))


if __name__ == "__main__":
    unittest.main()
