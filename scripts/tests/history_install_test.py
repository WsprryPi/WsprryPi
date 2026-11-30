"""Review the backend command independently of a running transmitter."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import history_install as history

BASE = "/usr/local/bin/wsprrypi -J --state-directory /var/lib/custom --no-web"


class HistoryCommand(unittest.TestCase):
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
            self.assertEqual(argv, ["/usr/local/bin/wsprrypi","-J","--state-directory","/var/lib/custom","--no-web",history.FLAG])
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
