#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPOSITORY_ROOT=$(cd "${SCRIPT_DIR}/../.." && pwd)
CONFIG="${REPOSITORY_ROOT}/config/wsprrypi.conf"

mapping='ProxyPass        /wsprrypi/api/support-bundles http://127.0.0.1:31415/api/support-bundles'
reverse_mapping='ProxyPassReverse /wsprrypi/api/support-bundles http://127.0.0.1:31415/api/support-bundles'
intake_mapping='ProxyPass        /wsprrypi/api/support-intake http://127.0.0.1:31415/api/support-intake'
intake_reverse_mapping='ProxyPassReverse /wsprrypi/api/support-intake http://127.0.0.1:31415/api/support-intake'
network_safety_mapping='ProxyPass        /wsprrypi/api/network-safety http://127.0.0.1:31415/api/network-safety'
network_safety_reverse_mapping='ProxyPassReverse /wsprrypi/api/network-safety http://127.0.0.1:31415/api/network-safety'

grep -Fqx '    ProxyPreserveHost On' "$CONFIG"
grep -Fqx '    Include /usr/local/etc/wsprrypi-apache-network-policy.conf' "$CONFIG"
grep -Fqx "    ${mapping}" "$CONFIG"
grep -Fqx "    ${reverse_mapping}" "$CONFIG"
grep -Fqx "    ${intake_mapping}" "$CONFIG"
grep -Fqx "    ${intake_reverse_mapping}" "$CONFIG"
grep -Fqx "    ${network_safety_mapping}" "$CONFIG"
grep -Fqx "    ${network_safety_reverse_mapping}" "$CONFIG"
grep -Fq 'Support bundle API family and signed private-intake availability.' "$CONFIG"

grep -Eq 'ProxyPass[[:space:]]+/wsprrypi/api/?[[:space:]]' "$CONFIG" && exit 1
grep -Eq 'RequestHeader[[:space:]].*(Host|Origin)' "$CONFIG" && exit 1
grep -Eq 'Access-Control-Allow-Origin[[:space:]]+\*|Header[[:space:]]+set[[:space:]]+Access-Control-Allow-Origin' "$CONFIG" && exit 1


echo "apache proxy configuration tests: PASS"
