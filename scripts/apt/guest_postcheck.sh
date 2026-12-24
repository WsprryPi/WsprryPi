# SPDX-License-Identifier: MIT
# Sourced after the final transaction in either guest profile.
if grep -qw servicepolicy /proc/cmdline;then
 test "$(systemctl is-active wsprrypi)" = inactive
 if [[ $target == wsprrypi ]];then
  test "$(systemctl is-enabled wsprrypi-web)" = masked
  test "$(systemctl is-active wsprrypi-web)" = inactive
 fi
 systemctl is-active wsprrypi-maintenance
 echo PASS-stopped-policy
fi
if grep -qw workerchecks /proc/cmdline;then
 # Import the actual installed worker before the tests add their own paths.
 python3 -IB - <<'WORKER'
from pathlib import Path
import sys, unittest
sys.path[:0] = ['/usr/lib/wsprrypi', '/input']
import runtime_reconcile, apt_enrollment
assert Path(runtime_reconcile.__file__) == Path('/usr/lib/wsprrypi/runtime_reconcile.py')
assert Path(apt_enrollment.__file__).read_bytes() == Path('/usr/local/lib/wsprrypi-apt/enrollment.py').read_bytes()
import apt_retry_test, apt_reboot_test
suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m)
                           for m in (apt_retry_test, apt_reboot_test))
if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
    sys.exit(1)
WORKER
 echo PASS-installed-worker
fi
