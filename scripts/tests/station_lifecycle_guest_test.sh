#!/bin/bash
# SPDX-License-Identifier: MIT
# Run only inside a disposable, disconnected station qualification guest.
set -euo pipefail
[[ $(cat /proc/1/comm) == systemd && -e /input/station.ini && -e /input/apt_enrollment.py ]]
grep -qw systemd.unit=check.target /proc/cmdline
[[ $WSPRRYPI_DISABLE_HARDWARE_ACCESS == 1 && $(ls /sys/class/net) == lo ]]
[[ $(findmnt -no SOURCE /input) == /dev/vdb && ! -e /dev/gpiomem && ! -e /dev/i2c-1 ]]
[[ $1 == wsprrypi || $1 == wsprrypi-core ]]
trap 'echo "lifecycle failure at $LINENO"' ERR
target=$1
apt=(apt-get -y --no-install-recommends)
owner=/usr/local/lib/wsprrypi-apt/enrollment.py
root=/var/lib/wsprrypi
transaction=/var/lib/wsprrypi-apt/transaction.json
test -f "$root/application-state/authority.json"
fingerprint(){
    python3 /input/state |grep -v 'apache-'
}
fingerprint >/run/seed
grep -q CUSTOM /run/seed
if grep -qw diagnostics /proc/cmdline;then
 if [[ $target == wsprrypi ]];then
  python3 -IB "$owner" remove-web
  test ! -e /usr/share/wsprrypi/web
 fi
 systemctl is-active wsprrypi wsprrypi-maintenance
json_field() { python3 -c 'import json,sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
wait_job() {
    for i in {1..120}; do
        wsprrypi --maintenance status --job-id "$1" > /run/job || return 1
        status=$(json_field state </run/job)
        if [[ $status == "$2" ]];then echo "PASS $2";return 0;fi
        if [[ $status == failed ]];then json_field error </run/job;return 1;fi
        sleep 0.5
    done
    return 1
}
# At four retained jobs, maintenance prunes asynchronously and refuses
# admission. Never replay a request after an ambiguous transport failure.
admit_job() {
    local reply rc retry err=/run/maintenance-admission.err
    for retry in {1..20}; do
        if reply=$(wsprrypi --maintenance "$@" 3<<<"$phrase" 4<<<"$phrase" 2>"$err"); then
            json_field job_id <<<"$reply"
            return
        else
            rc=$?
        fi
        cat "$err" >&2
        if [[ $rc != 2 || -n $reply || $(head -n 1 "$err") != '{"error":"busy","ok":false}' ]]; then
            return "$rc"
        fi
        sleep 0.5
    done
    return 1
}
phrase=$(openssl rand -hex 24)
for attempt in 1 2 3 4 5; do
    id=$(admit_job backup --passphrase-fd 3 --confirmation-fd 4)
    if wait_job "$id" ready; then break; fi
    [[ $(json_field state </run/job) == failed && $(json_field error </run/job) == capture_busy && $attempt -lt 5 ]]
    sleep 0.5
done
wsprrypi --maintenance download --job-id "$id" --output /root/test.age
restore=$(admit_job upload --file /root/test.age)
wait_job "$restore" uploaded
for attempt in 1 2 3 4 5;do
 wsprrypi --maintenance validate --job-id "$restore" --purpose recover --passphrase-fd 3 3<<<"$phrase" >/dev/null
 if wait_job "$restore" preview;then break;fi
 python3 - "$restore" <<'PY'
import sys,json,re,pathlib
job=sys.argv[1]
assert re.fullmatch('[0-9a-f]{32}',job)
base=pathlib.Path('/var/lib/wsprrypi-maintenance/jobs')/job
saved=json.loads((base/'job.json').read_bytes())
proof=json.loads((base/'validation-result.json').read_bytes())
assert saved['confirmation_sha256'] is None and saved['job_id']==job
assert saved['state']=='failed' and saved['error']=='validation_failed'
assert re.fullmatch('[0-9a-f]{32}',saved['backend']['boot'])
assert proof==dict(schema='recovery-validation-result/1',job_id=job,backend_boot=saved['backend']['boot'],state='failed',preview_digest=None,error='busy')
print('PROVEN-BUSY')
PY
 test "$attempt" -lt 5
 sleep 0.5
done
wsprrypi --maintenance cancel --job-id "$restore" >/dev/null
echo PASS-recovery
mkdir -m700 /tmp/bundle
env -u HOME timeout 150 /usr/lib/wsprrypi/collect-support-bundle.sh --output-dir /tmp/bundle --no-configs > /tmp/col 2>&1
(cd /tmp/bundle && sha256sum -c *.sha256 && tar tzf *.tar.gz > /tmp/list)
echo PASS-bundle
 if [[ $target == wsprrypi ]];then
  "${apt[@]}" install wsprrypi
  systemctl is-active wsprrypi-web
 fi
 echo PASS-diagnostics
 exit 0
fi
# Exercise the historical installer path. The RC bootstrap itself is idempotent.
args=(--binary-source release --release-tag v4.0.0-rc.2.3)
for cmd in install.sh install.sh update_local.sh; do
    if bash "/input/$cmd" "${args[@]}" >/run/refusal 2>&1; then exit 1; fi
    grep -q 'managed by APT' /run/refusal
    args=(--uninstall)
done
# A failed check must precede all stops and package-selection changes.
draft=/var/lib/wsprrypi-apt/driver-preparation.json
test ! -e "$draft"
echo '{}' >"$draft"
apt-mark showmanual >/run/marks
if python3 -IB "$owner" remove-station;then exit 1;fi
apt-mark showmanual |cmp /run/marks -
unlink "$draft"
systemctl is-active --quiet wsprrypi
fingerprint |cmp /run/seed -
echo PASS-recovery-refusal
# No automatic dependency sweep. A removable web profile must leave core manual.
if [[ $target = wsprrypi ]]; then
    proxy=/etc/wsprrypi/apache-proxy.conf
    cp -p "$proxy" /run/managed-proxy
    echo '# foreign' >> "$proxy"
    if python3 -IB "$owner" remove-web >/run/foreign 2>&1; then exit 1; fi
    grep -q 'foreign proxy' /run/foreign
    test ! -e "$transaction"
    apt-mark showmanual |cmp /run/marks -
    systemctl is-active wsprrypi-web
    cp -p /run/managed-proxy "$proxy"
    "${apt[@]}" remove wsprrypi
    systemctl is-active wsprrypi-web
    "${apt[@]}" install wsprrypi
    python3 -IB "$owner" remove-web
    apt-mark showmanual |grep -x wsprrypi-core
    apt-get -s autoremove >/run/plan
    ! grep -Eq '^Remv wsprrypi-core ' /run/plan || exit 1
    systemctl is-active wsprrypi wsprrypi-maintenance
    test ! -e /etc/apache2/conf-enabled/wsprrypi.conf
    wsprrypi --maintenance jobs >/dev/null
    "${apt[@]}" install wsprrypi
    systemctl is-active wsprrypi-web
    apache2ctl configtest
    echo PASS-web-return
fi
for action in remove purge; do
    python3 -IB "$owner" remove-station
    test ! -e /usr/bin/wsprrypi
    if [[ $action = purge ]]; then
        "${apt[@]}" purge wsprrypi-core wsprrypi-web wsprrypi
        test ! -e /etc/wsprrypi/apache-proxy.conf
    fi
    fingerprint |cmp /run/seed -
    "${apt[@]}" install "$target"
    systemctl is-active wsprrypi wsprrypi-maintenance
    test "$(systemctl is-enabled wsprrypi)" = disabled
    if [[ $target = wsprrypi ]]; then systemctl is-active wsprrypi-web; fi
    test -z "$(dpkg --audit)"
    test ! -e "$transaction"
    fingerprint |cmp /run/seed -
    echo "PASS-$action-return"
done
# The standalone reset has no package imports and must not need the daemon.
python3 -IB "$owner" remove-station
if [[ $target = wsprrypi ]]; then
    "${apt[@]}" purge wsprrypi-core wsprrypi-web wsprrypi
fi
reset=(python3 -IB /input/station_factory_reset.py)
bundle=$root/support-bundles/00000000000000000000000000000001
mkdir -pm700 "$bundle" "$root/backups"
echo foreign >"$bundle/unrelated"
echo preserved >"$root/backups/WsprryPi-support-backup.tar.gz"
echo export >/root/export.tar.gz
archive=WsprryPi-support-test.tar.gz
echo managed >"$bundle/$archive"
(cd "$bundle" && sha256sum "$archive" >"$archive.sha256")
printf '{"schema_version":1,"status":"success","archive_filename":"%s","sha256_filename":"%s.sha256","sha256":"%s"}\n' "$archive" "$archive" "$(cut -d' ' -f1 "$bundle/$archive.sha256")" >"$bundle/$archive.result.json"
sha256sum "$root/backups/"* "$bundle/unrelated" /root/export.tar.gz /var/lib/wsprrypi-apt/enrollment.json >/run/keep
"${reset[@]}"
echo NO | "${reset[@]}" --apply
fingerprint |cmp /run/seed -
ln -s /root/export.tar.gz "$bundle/WsprryPi-support-escape.tar.gz.result.json"
if "${reset[@]}"; then exit 1; fi
unlink "$bundle/WsprryPi-support-escape.tar.gz.result.json"
echo 'RESET WsprryPi' | "${reset[@]}" --apply --backup /root/reset.tar
tar tf /root/reset.tar |grep 'state.sqlite3$'
test ! -e "$root/application-state"
if grep -qw wal /proc/cmdline;then
 tar tf /root/reset.tar |grep 'history-receipts.sqlite3$'
 test ! -e /var/lib/wsprrypi-history
fi
test ! -e "$bundle/$archive"
sha256sum -c /run/keep
"${reset[@]}" --apply </dev/null
echo PASS-reset
# Enrollment survives reset. A new admission must not silently resurrect EM19.
"${apt[@]}" install "$target"
test -s "$root/application-state/authority.json"
python3 /input/state >/run/clean-state
if grep -q CUSTOM /run/clean-state;then exit 1;fi
test ! -e "$transaction"
# A newly started service can be active before its local socket accepts requests.
deadline=$((SECONDS + 30))
until observation=$(timeout 5 wsprrypi --route-observation 2>/run/observe-error); do
    cat /run/observe-error >&2
    [[ -z $observation && $(cat /run/observe-error) == 'Local backend is unavailable' && $SECONDS -lt $deadline ]]
    systemctl is-active --quiet wsprrypi
    sleep 0.25
done
test "$(systemctl show --value -p NRestarts wsprrypi)" = 0
printf '%s\n' "$observation" |python3 -c 'import json,sys; assert json.load(sys.stdin)["transmit"] is False'
sha256sum -c /run/keep
echo PASS-reset-install
