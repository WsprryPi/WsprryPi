#!/usr/bin/env bash

set -euo pipefail

if [[ -e /usr/lib/wsprrypi/provision.py || -e /var/lib/wsprrypi-apt/removed-services.json ]] ||
   { command -v dpkg-query >/dev/null &&
     { dpkg-query -W -f='${db:Status-Status}\n' wsprrypi-core wsprrypi-web 2>/dev/null || :; } |
       grep -E '^(installed|unpacked|half-installed|half-configured|triggers-awaited|triggers-pending|config-files)$' >/dev/null; }; then
    printf '%s\n' 'This station is managed by APT. Use APT for changes to WsprryPi.' >&2
    exit 1
fi

WSPRRYP_PI_DIR="${HOME}/WsprryPi"
SRC_DIR="${WSPRRYP_PI_DIR}/src"
COPY_UI="${WSPRRYP_PI_DIR}/scripts/copy_ui.py"

start_time="$(date +%s)"

clear

cd "$SRC_DIR"

make clean
make release
make install
sudo "$COPY_UI"

end_time="$(date +%s)"
elapsed="$((end_time - start_time))"

printf "%s\n" "Build, install, and UI copy complete"
printf "Elapsed time: %02d:%02d:%02d\n" \
    "$((elapsed / 3600))" \
    "$(((elapsed % 3600) / 60))" \
    "$((elapsed % 60))"
