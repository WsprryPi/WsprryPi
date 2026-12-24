# Sourced only by guest_test.sh after installation of the signed predecessor.
if grep -qw finishedslot /proc/cmdline;then
 grep -qw scheduled /proc/cmdline
 grep -qw slotcheck /proc/cmdline
fi
if grep -qw operatorstop /proc/cmdline;then
 if grep -qw slotcheck /proc/cmdline;then exit 1;fi
fi
units=(wsprrypi-maintenance wsprrypi)
web=disabled
if [[ $target == wsprrypi ]];then web=enabled;units+=(wsprrypi-web);fi
boot=Never
if grep -qw always /proc/cmdline;then boot=Always;fi
wait_reconcile(){
 local unit=wsprrypi-rp1-reconcile.service end=$((SECONDS+185)) jobs
 while (( SECONDS < end ));do
  jobs=$(systemctl list-jobs --no-legend --no-pager --plain)
  if [[ $jobs != *"$unit"* ]];then
   case $(systemctl show --value -p ActiveState "$unit") in
    failed) break ;;
    inactive)
     journalctl -b -u "$unit" --no-pager
     echo PASS-reconcile-idle
     return 0 ;;
   esac
  fi
  sleep 1
 done
 journalctl -b -u "$unit" --no-pager
 return 1
}
wait_reconcile
for u in "${units[@]}";do systemctl is-active "$u";systemctl show -p ExecStart "$u";done
systemctl stop "${units[@]}"
mv /var/lib/wsprrypi /var/lib/fresh
mv /var/lib/wsprrypi-maintenance /var/lib/first-maint
mkdir -m700 /var/lib/wsprrypi
sed "s/Grid Square = EM18/Grid Square = EM19/;s/Enable on Boot = Never/Enable on Boot = $boot/"  /input/station.ini >/root/station.ini
if grep -qw slotcheck /proc/cmdline;then
 occurrence=$(($(date +%s)+36))
 second=$((occurrence%60))
 sed -i -e 's/^Mode = WSPR/Mode = QRSS/' -e 's/^Message = HELLO/Message = E/' -e 's/^Dot Seconds = .*/Dot Seconds = 1/' -e 's/^Repeat Minutes = .*/Repeat Minutes = 1/' -e "s/^Start Second = .*/Start Second = $second/" /root/station.ini
 # Cross one real UTC boundary while dpkg holds the station offline.
 echo SLOT "$occurrence"
fi
chmod 600 /root/station.ini
wsprrypi --migrate-state --state-directory /var/lib/wsprrypi/application-state --ini-source /root/station.ini
python3 -EsB /usr/lib/wsprrypi/provision.py core
mkdir -p /run/systemd/system/wsprrypi.service.d
expected=false
if grep -qw scheduled /proc/cmdline;then expected=true;fi
extra=; if [[ $web == disabled && $expected == false ]];then extra=--no-web;fi
if grep -qw wal /proc/cmdline;then
 groupadd --system wsprry-history-observe
 useradd -r -U -M -s /usr/sbin/nologin -G wsprry-history-observe wsprry-history-reader
 useradd -r -U -M -s /usr/sbin/nologin wsprry-history-forwarder
 extra="--history-observation $extra"
fi
printf '[Service]\nExecStartPre=\nExecStartPost=\nExecStart=\nExecStart=/usr/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state --backend simulated %s\n' "$extra" >/run/systemd/system/wsprrypi.service.d/99-test.conf
systemctl disable wsprrypi
echo '# preserved' >/etc/wsprrypi/operator.conf
if [[ $web == enabled ]];then echo '# local policy' >> /etc/wsprrypi/apache-network-policy.conf;fi
systemctl daemon-reload
systemctl start "${units[@]}"
sleep 5
if [[ $expected == true ]];then
 if [[ $web == disabled ]];then
  systemd-run --unit=seed-only -p User=www-data -p Group=www-data -p StateDirectory=wsprrypi-web -p StateDirectoryMode=0700 /usr/bin/wsprrypi --web-service
  sleep 4
 fi
tr '\000' ' ' </proc/$(systemctl show --value -p MainPID wsprrypi)/cmdline |grep -F -- '--backend simulated'
cat >/root/guest-control.py <<'PY'
import http.client,json,sys
def req(method,path,data=None):
 c=http.client.HTTPConnection('127.0.0.1',31415,timeout=10)
 c.request(method,'/api/control/v1/host/'+path,None if data is None else json.dumps(data),headers)
 r=c.getresponse();d=r.read()
 assert r.status==200,(r.status,d[:180])
 return r.headers,json.loads(d)
headers={'Origin':'http://127.0.0.1:31415','Content-Type':'application/json','X-WsprryPico-Request':'1'}
s,_=req('POST','management-session',{'contract':'Wsprry-Control/1','schema':'controller-browser-session'})
h,b=req('GET','config')
headers.update({'Cookie':s['Set-Cookie'].split(';')[0],'X-WsprryPi-CSRF':s['X-WsprryPi-CSRF'],'If-Match':h['ETag']})
if sys.argv[1]=='stop':
 assert b['config']['Operation']['Transmit'] is True
 req('PUT','config',{'Operation':{'Transmit':False}})
 assert req('GET','config')[1]['config']['Operation']['Transmit'] is False
 open('/run/accepted-stop','x').close()
 print('PASS-accepted-stop')
 sys.exit(0)
_,d=req('POST','local-output/enable',{})
assert d['local_effective']
PY
python3 -IB /root/guest-control.py enable
wsprrypi --route-observation --scheduling-intent
 if [[ $web == disabled ]];then systemctl stop seed-only;fi
fi
observe(){
 local pid
 pid=$(systemctl show --value -p MainPID wsprrypi)
 tr '\000' ' ' <"/proc/$pid/cmdline" |grep -F -- '--backend simulated'
 wsprrypi --route-observation --scheduling-intent |tee "/run/$1.json"
 grep -F '"effective":'$expected "/run/$1.json"
 grep -F '"transmit":'$expected "/run/$1.json"
 test "$(systemctl is-enabled wsprrypi)" = disabled
 test -z "$(dpkg --audit)"
}
payloads(){
 # Suppression and handback advance revision counters. Compare all actual
 # settings, scheduling, and station data without exposing private values.
 python3 - <<'END'
import hashlib, json, pathlib, sqlite3
db, = pathlib.Path('/var/lib/wsprrypi/application-state').glob('generation-*/state.sqlite3')
with sqlite3.connect(f'file:{db}?mode=ro', uri=True) as con:
    assert con.execute('pragma integrity_check').fetchone() == ('ok',)
    rows = dict(con.execute('select * from records'))
    record = json.loads(rows['managed-settings'])
    assert record['schema'] == 'pi-managed-settings/1'
    del record['configuration_generation'], record['revision']
    rows['managed-settings'] = json.dumps(record, sort_keys=True)
    for name, value in sorted(rows.items()):
        print(name, hashlib.sha256(value if isinstance(value, bytes) else value.encode()).hexdigest())
END
}
observe before
payloads >/run/initial
pid=$(systemctl show --value -p MainPID wsprrypi)
apt-get -y --reinstall install "$target=$old" "wsprrypi-core=$old"
test "$pid" = "$(systemctl show --value -p MainPID wsprrypi)"
observe identical
cp /input/new /run/snapshot
refresh
if grep -qw finishedslot /proc/cmdline;then
 test "$expected" = true
 pid=$(systemctl show --value -p MainPID wsprrypi)
 test "$pid" -gt 1
 tr '\0' ' ' <"/proc/$pid/cmdline" |grep -F -- '--backend simulated'
 # Align systemd's stop with the compressed simulator event without blocking
 # the daemon's pre-stop owner checks. Only the old PID waits for this slot.
 echo "$occurrence" >/run/first-slot
 cat >/run/reservation.py <<'CHECK'
import json, pathlib, sys
root=pathlib.Path('/var/lib/wsprrypi/application-state')
path,=root.glob('generation-*/configuration.recurrence-progress.json')
record=json.loads(path.read_bytes())['record']
slot=int(pathlib.Path('/run/first-slot').read_text())+60
through=int(record['consumed_through_utc_ns'])
flight=record['in_flight']
print('reservation',sys.argv[1],slot,through,flight is not None,flush=True)
assert through==slot*10**9
if sys.argv[1]=='before':
 assert flight and int(flight['first_start_ns'])==through
else:
 assert flight is None
CHECK
 cat >/root/slot-stop <<'ENDSTOP'
#!/bin/bash
set -eu
test "$1" = "$(cat /run/old-pid)" || exit 0
tr '\0' ' ' <"/proc/$1/cmdline" |grep -F -- '--backend simulated'
timeout 50 python3 - "$1" <<'PYTHON'
import subprocess,sys
p=subprocess.Popen(['journalctl','-f','-n0','-o','cat','_PID='+sys.argv[1]],stdout=subprocess.PIPE)
for line in p.stdout:
 if b'Completed transmission' in line:
  p.terminate()
  p.wait()
  break
PYTHON
python3 -IB /run/reservation.py before
ENDSTOP
 echo "$pid" >/run/old-pid
 printf '[Service]\nTimeoutStopSec=55s\nExecStop=/bin/bash /root/slot-stop $MAINPID\n' >/run/systemd/system/wsprrypi.service.d/98-interrupt.conf
 systemctl daemon-reload
 apt-get -y --only-upgrade install "$target" rp1-gpclk-dkms
 journalctl -b --no-pager -o cat "_PID=$pid" >/run/old-slot
 grep -Ei 'Started QRSS|SIGTERM|cancel|Completed transmission' /run/old-slot
 python3 - <<'PY'
from pathlib import Path
s=Path('/run/old-slot').read_text()
assert s.index('Started QRSS transmission') < s.index('Completed transmission') < s.index('received SIGTERM')
assert s.count('Completed transmission')==s.count('Started QRSS transmission')==1
assert 'Transmission canceled' not in s
PY
 journalctl -b -u wsprrypi --no-pager -o cat |grep '^reservation before '
 python3 -IB /run/reservation.py after
 # The old process already reserved the next minute. Recovery must not reuse it.
 occurrence=$((occurrence+60))
 echo PASS-finished-slot
elif grep -qw operatorstop /proc/cmdline;then
 test "$expected" = true
 test "$web" = enabled
 # Run the versioned operator request inside APT before admission stops the daemon.
 apt-get -y -o 'DPkg::Pre-Invoke::=python3 -IB /root/guest-control.py stop' --only-upgrade install "$target" rp1-gpclk-dkms
 expected=false
elif grep -qw slotcheck /proc/cmdline;then
 test "$(date +%s)" -lt "$occurrence"
 cat >/root/miss <<'HOOK'
#!/bin/bash
set -eu
cat >/dev/null
test -f /var/lib/wsprrypi-apt/transaction.json
test "$(systemctl is-active wsprrypi)" = inactive
now=$(date +%s)
until=$(cat /run/slot)
test "$now" -lt "$until"
sleep "$((until-now+3))"
echo PASS-missed
HOOK
 echo "$occurrence" >/run/slot
 chmod 700 /root/miss
 apt-get -y -o DPkg::Pre-Install-Pkgs::=/root/miss --only-upgrade install "$target" rp1-gpclk-dkms
else
 apt-get -y --only-upgrade install "$target" rp1-gpclk-dkms
fi

test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.6-1
verify_provider_bytes 2.0.6-1
test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" != "$old"
observe after
python3 - <<'PY'
import json
a,b = [json.load(open('/run/'+name+'.json')) for name in ('before','after')]
assert all(a[k] == b[k] for k in ('station','route','backend'))
PY
if grep -qw operatorstop /proc/cmdline;then
 test -f /run/accepted-stop
 echo PASS-stop-preserved
else
 payloads |diff /run/initial -
fi
echo PASS-scheduling "$boot" "$expected"
if grep -qw slotcheck /proc/cmdline;then
 first_slot=$occurrence
 if grep -qw finishedslot /proc/cmdline;then first_slot=$(cat /run/first-slot);fi
 now=$(date +%s)
 test "$now" -lt "$((occurrence+60))"
 sleep "$((occurrence+66-now))"
 journalctl -b -u wsprrypi -o short-unix --no-pager --since "@$((first_slot-4))" >/run/unit-log
 if grep -qw finishedslot /proc/cmdline;then
  grep -E "Started QRSS|Completed transmission|received SIGTERM|canceled" /run/unit-log
  awk '/received SIGTERM/ {seen=1; next} seen' /run/unit-log >/run/out
 else
  cp /run/unit-log /run/out
 fi
 test -s /run/out
 systemctl is-active wsprrypi
 grep -E "Started QRSS|Completed transmission|canceled|Scheduling path" /run/out || true
 awk -v at="$((occurrence+60))" -v enabled="$expected" '
  /Started QRSS transmission/ {n++; if ($1<at || $1>at+2) bad=1}
  /Completed transmission/ {done++}
  /Transmission canceled/ {bad=1}
  END {exit bad || n+0!=(enabled=="true") || done+0!=n+0}
 ' /run/out
 echo PASS-next-slot "$expected" "$boot"
fi
