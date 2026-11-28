#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run as root inside a disposable Linux fixture. Creates no host accounts."""
import contextlib
import json
import os
from pathlib import Path
import selectors
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
import unittest

READER, FORWARDER, WEB, OTHER = 62001, 62002, 62003, 62004
GROUP = 62010
CONTRACT = "wsprrypi.history-observation"
FIXTURES = Path(__file__).resolve().parents[2] / "docs/development/history-observation/fixtures.json"

def frame(body):
    return struct.pack(">I", len(body)) + body

def request(op, **fields):
    return frame(json.dumps({"contract": CONTRACT, "major": 1, "op": op, **fields}).encode())

def receive(sock, count):
    result = bytearray()
    while len(result) < count:
        chunk = sock.recv(count - len(result))
        if not chunk:
            break
        result.extend(chunk)
    return bytes(result)

def connection(path):
    endpoint = Path(path)
    for directory in reversed(endpoint.parent.parents):
        info = directory.lstat()
        assert stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022
    directory = endpoint.parent.lstat()
    assert stat.S_ISDIR(directory.st_mode) and (directory.st_uid, directory.st_gid) == (0, GROUP)
    assert stat.S_IMODE(directory.st_mode) == 0o750
    info = endpoint.lstat()
    assert stat.S_ISSOCK(info.st_mode) and (info.st_uid, info.st_gid) == (0, GROUP)
    assert stat.S_IMODE(info.st_mode) == 0o660
    sock = socket.socket(socket.AF_UNIX)
    sock.settimeout(8)
    sock.connect(path)
    peer = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    assert struct.unpack("3i", peer)[1] == 0, "Wrong producer peer UID"
    return sock

def exchange(sock, wire):
    try:
        sock.sendall(wire)
        sock.shutdown(socket.SHUT_WR)
        header = receive(sock, 4)
        if not header:
            return None
        size, = struct.unpack(">I", header)
        assert 0 < size <= 128 * 1024 - 4
        body = receive(sock, size)
    except (BrokenPipeError, ConnectionResetError):
        return None
    assert len(body) == size
    return json.loads(body)

def client(path, action, data):
    wire = bytes.fromhex(data)
    if action == "stall":
        with connection(path) as sock:
            sock.sendall(wire[:1])
            print("stalling", flush=True)
            assert not sock.recv(1)
        return
    try:
        with connection(path) as sock:
            result = exchange(sock, wire)
    except (PermissionError, ConnectionRefusedError, ConnectionResetError):
        result = None
    print(json.dumps(result), flush=True)

class TestSocket(unittest.TestCase):
    def setUp(self):
        self.parent = tempfile.TemporaryDirectory(prefix="history-test-", dir="/run")
        self.addCleanup(self.parent.cleanup)
        self.root = Path(self.parent.name)
        self.root.chmod(0o755)
        self.run_dir = self.root / "run"
        self.etc = self.root / "accounts"
        self.run_dir.mkdir(mode=0o755)
        self.etc.mkdir(mode=0o755)
        self.directory = self.run_dir / "wsprrypi-observation"
        self.endpoint = self.directory / "producer.sock"
        self.passwd = (
            f"wsprry-history-reader:x:{READER}:{READER}::/nonexistent:/usr/sbin/nologin\n"
            f"wsprry-history-forwarder:x:{FORWARDER}:{FORWARDER}::/nonexistent:/usr/sbin/nologin\n"
            f"www-data:x:{WEB}:{WEB}::/nonexistent:/usr/sbin/nologin\n"
            f"observer-group-only:x:{OTHER}:{OTHER}::/nonexistent:/usr/sbin/nologin\n"
        )
        self.groups = (
            f"wsprry-history-reader:x:{READER}:\n"
            f"wsprry-history-forwarder:x:{FORWARDER}:\n"
            f"wsprry-history-observe:x:{GROUP}:wsprry-history-reader,observer-group-only\n"
            f"www-data:x:{WEB}:\n"
        )
        self.accounts()

    def accounts(self, passwd=None, groups=None):
        (self.etc / "passwd").write_text(self.passwd if passwd is None else passwd)
        (self.etc / "group").write_text(self.groups if groups is None else groups)

    def make_directory(self):
        self.directory.mkdir(mode=0o750)
        os.chown(self.directory, 0, GROUP)

    def await_line(self, process):
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            self.assertTrue(selector.select(8), "Child did not start")
            return process.stdout.readline().strip()

    @contextlib.contextmanager
    def server(self, reason="ready", mask=0o077):
        with subprocess.Popen([BINARY, "--serve", self.run_dir, self.etc],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              text=True, umask=mask) as process:
            try:
                self.assertEqual(self.await_line(process), reason)
                yield process
            finally:
                if process.poll() is None:
                    process.stdin.close()
                try:
                    self.assertEqual(process.wait(4), 0 if reason == "ready" else 2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise

    def run_client(self, wire, uid=READER, groups=(GROUP,), action="exchange"):
        return subprocess.Popen([sys.executable, __file__, "--client", str(self.endpoint), action, wire.hex()],
                                user=uid, group=uid, extra_groups=groups,
                                stdout=subprocess.PIPE, text=True)

    def exchange(self, wire, uid=READER, groups=(GROUP,)):
        with self.run_client(wire, uid, groups) as process:
            out, _ = process.communicate(timeout=9)
            self.assertEqual(process.returncode, 0)
            return json.loads(out)

    def test_authorized_reads_schema_and_restart(self):
        with self.server():
            describe = self.exchange(request("describe"))
            self.assertEqual(describe["kind"], "descriptor")
            oldest, head = (describe["window"][key] for key in ("oldest_start", "head"))
            self.assertEqual(int(head[-16:], 16), 270)
            self.assertEqual(int(oldest[-16:], 16), 14)
            page = self.exchange(request("read", position=oldest))
            self.assertEqual(page["records"][0]["seq"], "15")
            self.assertEqual(len(page["records"]), 32)
            self.assertEqual(self.exchange(request("read", position=oldest)), page)
            self.assertEqual(page["records"][0]["terminal"]["context"]["trust"], "software_fixture")
            self.assertEqual(self.exchange(request("snapshot"))["window"]["head"], head)
            self.assertEqual(self.exchange(request("read", position=head))["records"], [])
            expired = self.exchange(request("read", position=head[:-16] + "0" * 16))
            self.assertEqual(expired["reason"], "position_expired")
            self.assertNotIn("next", expired)
            for uid, groups in ((0, ()), (WEB, ()), (FORWARDER, ()), (OTHER, (GROUP,))):
                self.assertIsNone(self.exchange(request("describe"), uid, groups))
            with self.server("active_listener"):
                pass
        self.assertFalse(self.endpoint.exists())
        with self.server():
            changed = self.exchange(request("read", position=head))
            self.assertEqual(changed["reason"], "boot_changed")
            self.assertNotIn("next", changed)

    def test_framing_and_closed_requests(self):
        with self.server():
            for case in json.loads(FIXTURES.read_text())["request_frames"]:
                with self.subTest(case["case"]):
                    if "hex" in case:
                        wire = bytes.fromhex(case["hex"])
                    else:
                        body = case["body"].encode().ljust(case["pad_body_spaces_to_wire_bytes"] - 4)
                        wire = frame(body)
                    response = self.exchange(wire)
                    self.assertEqual(response["kind"] if case["result"] == "valid" else response["reason"],
                                     "descriptor" if case["result"] == "valid" else case["result"])
                    self.assertNotIn("next", response)
            self.assertEqual(self.exchange(request("query", uid=READER))["reason"], "invalid_request")
            self.assertEqual(self.exchange(request("query"))["reason"], "unsupported_operation")
            self.assertEqual(self.exchange(request("read", position="wrong"))["reason"], "invalid_position")

    def test_deadline_and_shutdown_with_stalled_reader(self):
        with self.server():
            started = time.monotonic()
            with self.run_client(request("describe"), action="stall") as first:
                self.assertEqual(self.await_line(first), "stalling")
                time.sleep(0.05)
                self.assertIsNone(self.exchange(request("describe")))
                self.assertEqual(first.wait(7), 0)
            self.assertGreaterEqual(time.monotonic() - started, 4.8)
            self.assertEqual(self.exchange(request("describe"))["kind"], "descriptor")
            last = self.run_client(request("describe"), action="stall")
            self.assertEqual(self.await_line(last), "stalling")
            stopping = time.monotonic()
        with last:
            self.assertEqual(last.wait(2), 0)
        self.assertLess(time.monotonic() - stopping, 2)

    def test_refuses_unsafe_paths_and_retains_replacement(self):
        self.make_directory()
        self.endpoint.symlink_to("/dev/null")
        with self.server("unsafe_path"):
            pass
        self.assertTrue(self.endpoint.is_symlink())
        self.endpoint.unlink()
        self.directory.chmod(0o775)
        with self.server("unsafe_path"):
            pass
        self.directory.chmod(0o750)
        with self.server():
            self.endpoint.unlink()
            self.endpoint.write_text("replacement")
        self.assertEqual(self.endpoint.read_text(), "replacement")

    def test_active_external_and_safe_stale_socket(self):
        self.make_directory()
        with socket.socket(socket.AF_UNIX) as legacy:
            legacy.bind(str(self.endpoint))
            os.chown(self.endpoint, 0, GROUP)
            self.endpoint.chmod(0o660)
            legacy.listen(1)
            before = self.endpoint.stat().st_ino
            with self.server("active_listener"):
                pass
            self.assertEqual(self.endpoint.stat().st_ino, before)
        with self.server():
            self.assertEqual(self.exchange(request("describe"))["kind"], "descriptor")
        self.assertFalse(self.endpoint.exists())

    def test_helper_refuses_wrong_backend_uid(self):
        self.make_directory()
        foreign = self.root / "foreign"
        foreign.mkdir(mode=0o700)
        os.chown(foreign, WEB, WEB)
        foreign_socket = foreign / "foreign.sock"
        code = ("import socket, sys; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1]); "
                "s.listen(1); print('ready', flush=True); sys.stdin.read()")
        with subprocess.Popen([sys.executable, "-c", code, str(foreign_socket)], user=WEB, group=WEB,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as server:
            try:
                self.assertEqual(self.await_line(server), "ready")
                foreign_socket.rename(self.endpoint)
                os.chown(self.endpoint, 0, GROUP)
                self.endpoint.chmod(0o660)
                refused = subprocess.run(
                    [sys.executable, __file__, "--client", str(self.endpoint), "exchange", request("describe").hex()],
                    user=READER, group=READER, extra_groups=(GROUP,), capture_output=True, text=True, timeout=5)
                self.assertNotEqual(refused.returncode, 0)
                self.assertIn("Wrong producer peer UID", refused.stderr)
            finally:
                server.stdin.close()
                server.wait(3)

    def test_refuses_missing_and_conflicting_principals(self):
        self.accounts(passwd="")
        with self.server("missing_identity"):
            pass
        self.accounts(passwd=self.passwd + f"operator:x:{READER}:900::/:/bin/sh\n")
        with self.server("principal_conflict"):
            pass
        self.accounts(groups=self.groups + f"hardware:x:999:wsprry-history-reader\n")
        with self.server("principal_conflict"):
            pass
        self.accounts(groups=self.groups.replace("reader,observer", "reader,wsprry-history-forwarder,observer"))
        with self.server("principal_conflict"):
            pass
        journal_group = "systemd-journal:x:999:wsprry-history-reader"
        self.accounts(groups=self.groups + journal_group + ",wsprry-history-forwarder\n")
        with self.server("principal_conflict"):
            pass
        self.accounts(
            passwd=self.passwd.replace(f":{FORWARDER}:{FORWARDER}:", f":{FORWARDER}:999:"),
            groups=self.groups + journal_group + "\n",
        )
        with self.server("principal_conflict"):
            pass
        self.accounts(groups=self.groups + journal_group + "\n")
        with self.server():
            self.assertEqual(self.exchange(request("describe"))["kind"], "descriptor")
        self.accounts()
        with self.server("unsafe_path", mask=0o022):
            pass
        self.assertFalse(self.endpoint.exists())

if __name__ == "__main__":
    argument = sys.argv.pop(1) if len(sys.argv) > 1 else None
    if argument == "--client":
        client(*sys.argv[1:])
    elif argument and sys.platform.startswith("linux") and os.geteuid() == 0:
        BINARY = Path(argument).resolve()
        unittest.main()
    else:
        raise SystemExit("Run the separate-UID test as root in a disposable Linux fixture")
