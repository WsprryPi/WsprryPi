#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail
cd "$(dirname "$0")/../.."
bash -n scripts/install.sh
bash scripts/tests/apache_proxy_config_test.sh
for test in ini_upgrade_schema precompiled_binary picotool_install picotool_build history_install; do
    python3 -B "scripts/tests/${test}_test.py"
done
