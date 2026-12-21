# Sourced only by guest_test.sh after installation of the signed predecessor.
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
python3 - <<'PY'
import http.client,json
def req(method,path,data=None):
 c=http.client.HTTPConnection('127.0.0.1',31415,timeout=10)
 c.request(method,'/api/control/v1/host/'+path,None if data is None else json.dumps(data),headers)
 r=c.getresponse();d=r.read()
 assert r.status==200,r.status
 return r.headers,json.loads(d)
headers={'Origin':'http://127.0.0.1:31415','Content-Type':'application/json','X-WsprryPico-Request':'1'}
s,_=req('POST','management-session',{'contract':'Wsprry-Control/1','schema':'controller-browser-session'})
h,b=req('GET','config')
headers.update({'Cookie':s['Set-Cookie'].split(';')[0],'X-WsprryPi-CSRF':s['X-WsprryPi-CSRF'],'If-Match':h['ETag']})
_,d=req('POST','local-output/enable',{})
assert d['local_effective']
PY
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
apt-get -y --only-upgrade install "$target" rp1-gpclk-dkms
test "$(dpkg-query -W -f='${Version}' rp1-gpclk-dkms)" = 2.0.4-1
test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" != "$old"
observe after
python3 - <<'PY'
import json
a,b = [json.load(open('/run/'+name+'.json')) for name in ('before','after')]
assert all(a[k] == b[k] for k in ('station','route','backend'))
PY
payloads |diff /run/initial -
echo PASS-scheduling "$boot" "$expected"
