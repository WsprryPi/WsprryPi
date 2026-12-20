"""Offline wire checks for the installed helper or an explicitly supplied trusted zipapp."""
import hashlib
import http.client
import json
from pathlib import Path
import sys
from unittest.mock import patch
import zipfile

if not __debug__:
    sys.exit("Assertions required")
sys.path.insert(0, sys.argv[1] if len(sys.argv) == 2 else str(Path(__file__).resolve().parents[1]))
import support_upload as upload

rc24 = False
if len(sys.argv) == 2:
    rc24 = hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest() == (
        "09d27759f5c030a383e2a7a3fe83aa92991a8d8c2257ff188a4ef48469439a99")
    assert zipfile.is_zipfile(sys.argv[1]) and upload.__file__.startswith(sys.argv[1] + "/")

cipher = b"reviewed synthetic ciphertext"
identity = dict(case_id="7K3M-9QFX-2DPB", artifact_id="a"*32)
links = {part: "https://content.dropboxapi.com/apitul/" + part for part in ("bundle", "receipt")}


class Admission:
    def __init__(self, automatic):
        self.automatic = automatic
        self.used = set()

    def grant(self, issue):
        if issue in {"closed", "invalid", "pull"} or not (self.automatic or issue == "enabled"):
            return 403
        if issue in self.used:
            return 429
        self.used.add(issue)
        return 200


def check(status, invitation=False, failure=None):
    receipt = json.dumps(dict(identity, schema_version=1, project_id="wsprrypi",
        issue_url=None if invitation else "https://github.com/WsprryPi/WsprryPi/issues/414",
        encrypted_sha256=hashlib.sha256(cipher).hexdigest())).encode()
    sent = []

    class Connection:
        def __init__(self, host, timeout):
            self.host = host

        def request(self, method, path, body, headers):
            assert method == "POST"
            sent.append(path)
            self.status = 200
            if len(sent) == 1:
                assert self.host == "support.wsprrypi.net"
                assert headers == {"Content-Type": "application/json", "Cache-Control": "no-store"}
                if invitation:
                    assert path == "/v1/invitations/redeem"
                    assert json.loads(body, object_pairs_hook=upload.unique) == dict(identity, pin="012345")
                else:
                    assert path == "/v1/issues/414/uploads" and body == b'{"client_protocol":2}'
                self.status = status
                self.data = links
            else:
                assert self.host == "content.dropboxapi.com"
                assert (path, body) == [("/apitul/bundle", cipher), ("/apitul/receipt", receipt)][len(sent)-2]
                digest = hashlib.sha256(hashlib.sha256(body).digest()).hexdigest()
                self.data = {"content-hash": "0"*64 if failure == "hash" else digest}

        def getresponse(self):
            if failure == len(sent):
                raise ConnectionError()
            return self

        def read(self, limit):
            return b"{" if failure == "malformed" else json.dumps(self.data).encode()

        def close(self):
            pass

    expected = "denied" if status in (400, 403, 429) else "uncertain" if status != 200 or failure else "ok"
    if rc24 and invitation and status == 400:
        expected = "uncertain"  # Original package stopped without categorizing this rejection.
    with patch.object(http.client, "HTTPSConnection", Connection):
        try:
            upload.transfer(upload.DIRECT_ORIGIN, None if invitation else "414", cipher, receipt,
                            "012345" if invitation else None)
            actual = "ok"
        except upload.AllowanceUnavailable:
            actual = "denied"
        except (ConnectionError, ValueError):
            actual = "uncertain"
    assert actual == expected
    assert len(sent) == (1 if status != 200 or failure == "malformed" else 2 if failure == "hash" else failure or 3)


for automatic in (False, True):
    policy = Admission(automatic)
    for issue, expected in (("enabled", 200), ("enabled", 429), ("open", 200 if automatic else 403),
                            ("closed", 403), ("invalid", 403), ("pull", 403)):
        result = policy.grant(issue)
        assert result == expected
        check(result)
for invitation in (False, True):
    for code in (200, 400, 403, 429, 503):
        check(code, invitation)
    for fault in (1, 2, 3, "malformed", "hash"):
        check(200, invitation, fault)
print("32 admission and transfer checks passed")
