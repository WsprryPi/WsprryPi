#!/usr/bin/env bash
set -euo pipefail

binary=${1:?binary path required}
audit_bus=2147483646
expected_i2c_path="/dev/i2c-${audit_bus}"
trace_file=$(mktemp)
output_file=$(mktemp)
worker_trace_file=$(mktemp)
worker_output_file=$(mktemp)
trap 'rm -f "$trace_file" "$output_file" "$worker_trace_file" "$worker_output_file"' EXIT

if [ "$(id -u)" -eq 0 ]; then
    echo "strict I2C file-access audit must run as a non-root account" >&2
    exit 1
fi

if [ -e "$expected_i2c_path" ] || [ -L "$expected_i2c_path" ]; then
    echo "audit requires a nonexistent I2C path: $expected_i2c_path" >&2
    exit 1
fi

if strace -f -e trace=open,openat,ioctl,read,write \
    -o "$trace_file" \
    "$binary" --no-web --backend si5351 \
        --si5351-i2c-bus "$audit_bus" AA0NT EM18 20 20m \
        >"$output_file" 2>&1
then
    echo "strict I2C audit invocation unexpectedly succeeded" >&2
    exit 1
fi

# Application validation rejects an unavailable bus before opening any adapter.
grep -F "Si5351 transmission is unavailable" "$output_file" >/dev/null || {
    echo "missing selected-bus validation diagnostic" >&2
    cat "$output_file" >&2
    exit 1
}
if grep -E '/dev/i2c-[0-9]+' "$trace_file" >/dev/null; then
    echo "unavailable-bus validation unexpectedly reached an I2C open" >&2
    exit 1
fi
if grep -F "must be run as root" "$output_file" >/dev/null; then
    echo "strict I2C audit was rejected by the legacy root gate" >&2
    cat "$output_file" >&2
    exit 1
fi

# The isolated worker must also reject missing adapter metadata before opening
# any device, even without the independent test hardware guard.
strace -f -e trace=open,openat,ioctl,read,write -o "$worker_trace_file" \
    env -u WSPRRYPI_DISABLE_HARDWARE_ACCESS \
    "$binary" --internal-si5351-inventory "$audit_bus" 27000000 96 \
    >"$worker_output_file" 2>&1
cat "$worker_trace_file" >>"$trace_file"
python3 - "$worker_output_file" "$audit_bus" <<'PY'
import json, pathlib, sys
reply = json.loads(pathlib.Path(sys.argv[1]).read_text())
assert reply['bus'] == int(sys.argv[2])
assert reply['addresses'] == []
assert "no matching adapter" in reply['error'], reply
PY

if grep -E '/dev/i2c-[0-9]+' "$worker_trace_file" >/dev/null; then
    echo "isolated inventory worker accessed an I2C device without resolved metadata" >&2
    exit 1
fi

if grep -E \
    '/dev/(mem|gpiomem|vcio|gpiochip[0-9]*|rp1-gpclk[0-9]*)|/sys/bus/platform/devices/[^ ]*/resource[0-9]*' \
    "$trace_file" >/dev/null
then
    echo "trace contained a forbidden GPIO, mailbox, MMIO, or RP1 path" >&2
    grep -E \
        '/dev/(mem|gpiomem|vcio|gpiochip[0-9]*|rp1-gpclk[0-9]*)|/sys/bus/platform/devices/[^ ]*/resource[0-9]*' \
        "$trace_file" >&2
    exit 1
fi

if grep -E 'ioctl\([^,]+, (I2C_|0x070)' "$trace_file" >/dev/null; then
    echo "audit unexpectedly reached an I2C ioctl" >&2
    grep -E 'ioctl\([^,]+, (I2C_|0x070)' "$trace_file" >&2
    exit 1
fi

echo "strict I2C file-access audit passed: no I2C device access"
