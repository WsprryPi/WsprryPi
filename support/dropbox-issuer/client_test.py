"""Run in a disposable Debian container with the distribution age package installed."""
import hashlib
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
            calls = []
            fail_first_receipt = True

            class Endpoint(http.server.BaseHTTPRequestHandler):
                def do_POST(self):
                    nonlocal fail_first_receipt
                    size = int(self.headers["Content-Length"])
                    data = self.rfile.read(size)
                    calls.append(self.path)
                    status = 200
                    if self.path == "/v1/issues/490/uploads":
                        reply = {k: "https://content.dropboxapi.com/apitul/" + k for k in ("bundle", "receipt")}
                    else:
                        self.server.test.assertEqual(self.headers["Content-Type"], "application/octet-stream")
                        name = self.path.split("/")[-1]
                        (work / name).write_bytes(data)
                        digest = hashlib.sha256()
                        for i in range(0, len(data), 4194304):
                            digest.update(hashlib.sha256(data[i:i+4194304]).digest())
                        reply = {"content-hash": digest.hexdigest()}
                        if name == "receipt" and fail_first_receipt:
                            fail_first_receipt = False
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
                server.shutdown()
            expected = ["/v1/issues/490/uploads", "/apitul/bundle", "/apitul/receipt"]
            self.assertEqual(calls, expected * 2)
            for name in ("bundle", "receipt"):
                (work / name).chmod(0o600)
            subprocess.run([sys.executable, str(REPO / "scripts/maintainer/inspect_received_support_bundle.py"),
                            "--ciphertext", work / "bundle", "--receipt", work / "receipt",
                            "--identity", identity, "--work-directory", work], check=True)
            with patch.object(sys, "argv", [str(app)]), patch.object(client, "confirm", return_value=False), \
                    patch.object(client, "post", side_effect=AssertionError("Unexpected network request")):
                client.main("https://issuer.test", "490")


if __name__ == "__main__":
    unittest.main()
