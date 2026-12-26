"""Review the backend command independently of a running transmitter."""

import fcntl
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import history_install as history

BASE = "/usr/bin/wsprrypi -J --state-directory /var/lib/custom --no-web"


class HistoryCommand(unittest.TestCase):
    def test_station_presence_without_service_or_collector_reads(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            state, lock, live = root / "etc", root / "lock", root / "live"
            revision = "a" * 40
            release = root / ("station-" + revision)
            # Stand in for the root-owned directory checks in this user-owned fixture.
            with patch.object(history, "STATE", state), patch.object(history, "safe", side_effect=lambda p, **kw: p.lstat()), patch.object(history, "output", side_effect=AssertionError):
                def presence():
                    return history.package_presence(lock, live, root)
                self.assertEqual(presence(), "missing")
                state.mkdir()
                pending = state / "station-pending.hold"
                pending.touch()
                self.assertEqual(presence(), "unknown")
                pending.unlink()
                record = state / "station-install.json"
                record.write_text("{}")
                self.assertEqual(presence(), "unknown")
                record.write_text(json.dumps(dict(role="station", units={}, commit=revision)))
                release.mkdir()
                live.symlink_to(release)
                self.assertEqual(presence(), "unknown")
                (release / ".complete").write_text(revision)
                self.assertEqual(presence(), "installed")
                with lock.open("wb") as installing:
                    fcntl.flock(installing, fcntl.LOCK_EX)
                    self.assertEqual(presence(), "unknown")

    def test_producer_support_requires_supported_arm64_os_and_backend_capability(self):
        for arch, codename, supported in (("arm64", "bookworm", True), ("arm64", "trixie", True),
                                          ("armhf", "trixie", False), ("amd64", "bookworm", False),
                                          ("arm64", "bullseye", False), ("arm64", "trixie-preview", False)):
            with self.subTest(arch=arch, codename=codename), patch.object(history, "output", return_value=arch), \
                    patch.object(Path, "read_text", return_value=f"VERSION_CODENAME={codename}\n"), \
                    patch.object(history.subprocess, "run") as run:
                if supported:
                    run.return_value.stdout = "  --history-observation  Publish observations\n"
                    run.return_value.stderr = ""
                    history.check_producer_support("/usr/bin/wsprrypi")
                    run.return_value.stdout = ""
                    with self.assertRaisesRegex(ValueError, "lacks the required observation capability"):
                        history.check_producer_support("/usr/bin/wsprrypi")
                else:
                    with self.assertRaisesRegex(ValueError, "arm64 Bookworm or Trixie"):
                        history.check_producer_support("/usr/bin/wsprrypi")
                    run.assert_not_called()

    def test_owned_override_and_interrupted_disable(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            record = root / "backend-activation.json"
            drop = root / "service.d" / history.DROP.name
            unit = root / history.SERVICE
            unit.write_text("[Service]\nExecStart=" + BASE + "\n")
            with patch.multiple(history, STATE=root, RECORD=record, DROP=drop, FRAGMENT=unit), \
                    patch.object(history, "safe"), patch.object(history, "output", return_value=""), \
                    patch.object(history, "check_station_contract"), patch.object(history, "check_producer_support"):
                history.configure_observation(True, check_only=True)
                self.assertFalse(record.exists() or drop.exists())
                history.configure_observation(True)
                self.assertEqual(json.loads(record.read_text())["drop"], drop.read_text())
                self.assertIn(BASE + " " + history.FLAG, drop.read_text())
                drop.unlink()
                history.configure_observation(False)
                self.assertEqual(json.loads(record.read_text())["argv"], history.arguments(BASE))
                self.assertFalse(drop.exists())

    def test_repeated_interruption_keeps_the_actual_owned_override(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            record, drop, unit = root / "receipt", root / history.DROP.name, root / history.SERVICE
            unit.write_text("[Service]\nExecStart=" + BASE + "\n")
            old = "[Service]\nExecStart=\nExecStart=" + BASE.replace("/usr/bin/", "/usr/local/bin/") + " " + history.FLAG + "\n"
            drop.write_text(old)
            record.write_text(json.dumps({"drop": old}))
            write = history.write

            def interrupt(path, data):
                if path == drop:
                    raise OSError("interrupted")
                write(path, data)

            with patch.multiple(history, STATE=root, RECORD=record, DROP=drop, FRAGMENT=unit), \
                    patch.object(history, "safe"), patch.object(history, "output", return_value=""), \
                    patch.object(history, "check_station_contract"), patch.object(history, "check_producer_support"):
                with patch.object(history, "write", side_effect=interrupt):
                    for _ in range(2):
                        with self.assertRaisesRegex(OSError, "interrupted"):
                            history.configure_observation(True)
                        self.assertEqual(json.loads(record.read_text())["prior_drop"], old)
                history.configure_observation(True)
                self.assertEqual(json.loads(record.read_text())["drop"], drop.read_text())
                self.assertNotIn("/usr/local/", drop.read_text())
                record.write_text(json.dumps({"prior_drop": drop.read_text()}))
                with self.assertRaisesRegex(ValueError, "unrecognized observation override"):
                    history.configure_observation(False)
                record.write_text(json.dumps({"drop": drop.read_text()}))
                drop.write_text("foreign")
                with self.assertRaises(ValueError):
                    history.configure_observation(False)
                self.assertEqual(drop.read_text(), "foreign")

    def test_station_schema_matches_producer_before_activation(self):
        schema = Path(__file__).resolve().parents[2] / "docs/development/history-observation/contract-1.schema.json"
        current = hashlib.sha256(schema.read_bytes()).hexdigest()
        with patch.object(history, "output", return_value=current):
            history.check_station_contract()
        with patch.object(history, "output", return_value="0" * 64), self.assertRaisesRegex(ValueError, "drain"):
            history.check_station_contract()

    def test_collector_address_accepts_only_an_https_ingestion_origin(self):
        self.assertEqual(history.collector_address("https://EXAMPLE.org:443/v1/batches"), "https://example.org")
        self.assertEqual(history.collector_address("https://[::1]:8443/"), "https://[::1]:8443")
        for item in ("http://example.org", "https://a@b", "https://a/token", "https://a?secret",
                     "https://a/#fragment", "https://a:0", "https://a:65536", "https://a:", "https://a%2fb"):
            with self.subTest(item=item), self.assertRaises(ValueError):
                history.collector_address(item)

    def test_destination_readback_keeps_pending_origin_and_previous_acknowledgment(self):
        pi = "a"*32
        old, new = "https://old.example", "https://new.example"
        revision, ticket = "b"*64, "c"*32
        public = dict(version=1, ok=True, pi=pi, active=old, pending=new, revision=revision,
                      enrollment="pending", missing=["destination_credential"], forwarding=True,
                      forwarder="active", upload_permitted=False, remote=None,
                      last_acceptance_unix=1234, last_acceptance_origin=old)
        actual = history.route_status(public, pi)
        self.assertEqual((actual["pending"], actual["ack_origin"], actual["upload"]), (new, old, False))
        for changes in ({"pi":"e"*32},{"revision":"old"},{"pending":"http://example.org"},
                        {"upload_permitted":True},{"remote":"unexpected"},{"last_acceptance_unix":True},
                        {"private":"unexpected"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                history.route_status(dict(public, **changes), pi)
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root/"station-install.json").touch()
            with patch.object(history,"STATE",root), patch.object(history,"SETUP_LOCK",root/"lock"), \
                    patch.object(history,"producer_state",return_value=(True,True)), \
                    patch.object(history,"output",return_value="active"), \
                    patch.object(history,"station_document",return_value=public) as invoke:
                route = history.setup("reassign",pi,new,revision,ticket)
                invoke.assert_called_once_with("request-destination",pi,revision,new,ticket)
                self.assertTrue(route["requested"])
                self.assertEqual(route["pending"],new)
            (root/"station-install.json").unlink()
            with patch.object(history,"STATE",root):
                self.assertEqual(history.setup("status","d"*32)["package"],"missing")

    def test_restart_uses_reviewed_direction_and_defers_unknown_state(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(history, "SETUP_LOCK", Path(tmp)/"lock"), \
                patch.object(history, "producer_state") as state, patch.object(history.subprocess, "run") as run:
            for snapshot, direction, expected in (
                    ((None, True), "on", "deferred"), ((False, True), "off", "current"),
                    ((True, True), "on", "current"), ((False, True), "on", "queued")):
                state.return_value = snapshot
                self.assertEqual(history.setup("restart", "a"*32, direction), {"restart": expected})
            run.assert_called_once_with(["/usr/bin/systemctl", "--no-block", "restart", history.SERVICE], check=True, timeout=3)

    def test_opt_out_retries_after_unlink_before_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            removed = Path(tmp) / history.DROP.name
            with patch.object(history, "DROP", removed):
                command, argv = history.select_command(BASE, [removed], None, enabling=False)
            self.assertEqual(command, BASE)
            self.assertNotIn(history.FLAG, argv)

    def test_arguments_and_custom_override(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(history, "safe"):
            drop = Path(tmp) / history.DROP.name
            drop.write_text("[Service]\nExecStart=\nExecStart=" + BASE + " " + history.FLAG + "\n")
            command, argv = history.select_command(BASE, [drop], False)
            self.assertEqual(argv, ["/usr/bin/wsprrypi","-J","--state-directory","/var/lib/custom","--no-web",history.FLAG])
            drop.write_text("[Service]\nPrivateTmp=yes\n")
            self.assertEqual(history.select_command(BASE, [drop], False)[0], BASE)
            drop.write_text("[Service]\nExecStart=" + BASE + "\n")
            self.assertEqual(history.select_command(BASE, [drop], False, enabling=False)[0], BASE)
            with self.assertRaises(ValueError):
                history.select_command(BASE, [drop], False)
        for suffix in (" --history-observation=false"," --history-observation --history-observation"):
            with self.assertRaises(ValueError):
                history.arguments(BASE + suffix)


if __name__ == "__main__":
    unittest.main()
