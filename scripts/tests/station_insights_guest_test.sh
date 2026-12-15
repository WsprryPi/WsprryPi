# SPDX-License-Identifier: MIT
# Sourced only after the disposable VM guards and private APT enrollment.
[[ ${BASH_SOURCE[0]} != "$0" && $scenario == insights-* && $web == enabled ]] || exit 2
trap 'echo "FAILED-at-$LINENO"; journalctl -u wsprrypi -n 5 --no-pager' ERR
drop=/etc/systemd/system/wsprrypi.service.d/60-history-observation.conf
base=/etc/wsprry-history
url=http://127.0.0.1/wsprrypi/api/control/v1
# Read-only requests can contend with the station during startup.
read_target(){
 local attempt code
 for attempt in {1..10};do
  code=$(curl -sS --max-time 30 -o "$2" -w '%{http_code}' "$url/targets/$id/$1")
  if [[ $code == 200 ]];then return;fi
  [[ $code == 409 ]] && grep -q '"code":"capacity"' "$2" || return 1
  sleep 1
 done
 return 1
}
packages=(wsprrypi-core wsprrypi-web wsprrypi)
feed old
if [[ $scenario == insights-alone ]];then
 mkdir -p "${drop%/*}"
 echo '# foreign observation' >"$drop"
 refuse 'existing station requires ownership review'
 unlink "$drop"
fi
transaction(){
 apt-get -s --no-install-recommends install "$@" >/run/plan
 if grep -Ei '^Inst (wsprry-history|wsprry-insights|postgresql|grafana)' /run/plan;then exit 1;fi
 install_station "$@"
 test -z "$(dpkg --audit)"
 test ! -e "$aptroot/transaction.json"
 check_idle
}
transaction wsprrypi
# Start a valid non-transmitting software fixture. The normal RP1
# startup hooks reject simulator-only CLI options.
systemctl stop wsprrypi wsprrypi-maintenance wsprrypi-web
mv /var/lib/wsprrypi /var/lib/fresh
mv /var/lib/wsprrypi-maintenance /var/lib/first-maint
mkdir -m700 /var/lib/wsprrypi
install -m600 /input/station.ini /root/station.ini
wsprrypi --migrate-state --state-directory /var/lib/wsprrypi/application-state --ini-source /root/station.ini
python3 -EsB /usr/lib/wsprrypi/provision.py core
mkdir -p /run/systemd/system/wsprrypi.service.d
printf "[Service]\nExecStart=\nExecStart=/usr/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state --backend simulated\n" >/run/systemd/system/wsprrypi.service.d/55-test.conf
printf "[Service]\nExecStartPre=\nExecStartPost=\n" >/run/systemd/system/wsprrypi.service.d/99-test.conf
systemctl daemon-reload
systemctl start wsprrypi wsprrypi-web wsprrypi-maintenance
id=$(python3 -c 'import json;print(json.load(open("/var/lib/wsprrypi/listeners.json"))["device_id"])')
ready(){
 for attempt in {1..60};do
  if curl -fs --max-time 5 "$url/host/readiness" |grep -q '"state":"ready"';then return;fi
  sleep 1
 done
 return 1
}
verify(){
 ready
 check_idle
 test ! -e /usr/local/bin/wsprrypi
 test "$(systemctl show -p FragmentPath --value wsprrypi |xargs realpath)" = /usr/lib/systemd/system/wsprrypi.service
 pid=$(systemctl show -p MainPID --value wsprrypi)
 cmp /proc/"$pid"/exe /usr/bin/wsprrypi
 systemctl show -p ExecStart --value wsprrypi >/run/effective
 read_target insights-presence /run/presence
 read_target insights /run/insights
 python3 - "$id" "$scenario" "$pid" <<'PY'
import json,sys
from pathlib import Path
device,scenario,pid=sys.argv[1:]
package="missing" if scenario=="insights-alone" else "installed"
assert json.load(open("/run/presence"))==dict(device_id=device,package=package)
doc=json.load(open("/run/insights"))
assert doc["binding"]["device_id"]==device
station=doc["station"]
assert station["package"]==package
enabled=scenario=="insights-on"
args=Path("/proc",pid,"cmdline").read_bytes().strip(b"\0").decode().split("\0")
assert args[0]=="/usr/bin/wsprrypi" and "--backend" in args and "simulated" in args
assert args.count("--history-observation")==int(enabled)
assert "argv[]="+" ".join(args)+" ;" in Path("/run/effective").read_text()
if package=="installed":
    assert station["enrollment"]=="ready"
    assert all(station[k] is enabled for k in ("producer","requested","startup","upload"))
    assert station["workers"]==("running" if enabled else "stopped")
print("PASS-caller",package,enabled)
PY
 if [[ $scenario == insights-alone ]];then
  test ! -e /opt/wsprry-history
  test ! -e "$drop"
  if dpkg-query -W -f='${Package}\n'|grep -E '^(postgresql|grafana|wsprry-history|wsprry-insights)';then exit 1;fi
  if systemctl list-unit-files |grep -E '^(postgresql|grafana|wsprry-history|wsprry-insights)';then exit 1;fi
 fi
}
ready
setup_station(){
 local archive rev worker attempt
[[ $arch == arm64 ]]
archive=/input/wsprry-history-station-0.1.0.pyz
echo "67b96dd30350a6e4a2a6aef7faebcb7da30021919c34b94f0962cb97d7ab5428  $archive" |sha256sum -c -
python3 -I "$archive" --wheelhouse /input/wheels
py=/opt/wsprry-history/bin/python
install -d -m700 "$base/credentials"
openssl req -x509 -newkey rsa:2048 -nodes -keyout /run/key -out "$base/collector-ca.pem" -subj /CN=localhost -addext subjectAltName=DNS:localhost,IP:127.0.0.1 2>/dev/null
"$py" -I - "$id" <<'PY'
import sys,json,secrets
from pathlib import Path
pi=sys.argv[1]
base=Path('/etc/wsprry-history')
(base/'reader.json').write_text(json.dumps(dict(pi=pi, assignments=[])))
(base/'forwarder.json').write_text(json.dumps(dict(pi=pi,endpoint="https://127.0.0.1:9443",ca=str(base/'collector-ca.pem'))))
token=base/'credentials/token'
token.touch(mode=0o600)
token.write_text(secrets.token_hex(16)+"."+secrets.token_hex(32)+"\n")
PY
helper(){ python3 -I /usr/lib/wsprrypi/history_install.py "setup-$1" "$id" "${@:2}"; }
# Import a pinned software capture through the installed spool as its owner.
# The production reader subsequently follows the guest's own incarnation.
worker=wsprry-history-forwarder
install -d -o "$worker" -g "$worker" -m700 /var/lib/"$worker"
runuser -u "$worker" -- "$py" -I - "$id" >/run/expected <<'PY'
import os,sys,json
os.umask(0o077)
sys.path.insert(0,"/input/tests")
import test_transmission as test
from wsprry_history.spool import Spool
from wsprry_history.station import STATE
pi=sys.argv[1]
test.PI=test.fixtures.PI=pi
cfg,docs=test.inputs()
page=test.read(cfg,docs,'native')
s=Spool(STATE/"queue.sqlite",pi)
s.save(page)
assert s.checkpoint("native")[0]==page["next"]
rows=[json.loads(row[0]) for row in s.db.execute("SELECT payload FROM queue")]
assert len(rows)==6 and any(r["kind"]=="event" for r in rows)
print(json.dumps(dict(records=rows)))
PY
helper status >/run/status
rev=$(python3 -c 'import json;print(json.load(open("/run/status"))["revision"])')
helper enable https://127.0.0.1:9443 "$rev" 00000000000000000000000000000001
systemctl restart wsprrypi
ready
wsprrypi history-enrollment initialize
for attempt in {1..30};do
 if [[ -S /run/wsprrypi-observation/producer.sock ]] && journalctl -u wsprry-history-forwarder --no-pager |grep -F 'Insights delivery pending';then break;fi
 sleep 1
done
test -S /run/wsprrypi-observation/producer.sock
journalctl -u wsprry-history-forwarder --no-pager |grep -F 'Insights delivery pending'
if [[ $scenario == insights-off ]];then
 helper disable
 systemctl restart wsprrypi
 ready
fi
}
if [[ $scenario != insights-alone ]];then setup_station;fi
snapshot(){
 stat -Lc '%d:%i %n' "$root"/application-state/generation-*/state.sqlite3
 sha256sum /etc/apache2/sites-available/custom.conf "$root/listeners.json"
 if [[ $scenario != insights-alone ]];then
  readlink -f /opt/wsprry-history
  test "$(cat /opt/wsprry-history/.complete)" = 785c2c44009d5d319b094e0f0d92d0a7ab2d76a9
  sha256sum /opt/wsprry-history/.complete /opt/wsprry-history/bin/python
  history=/var/lib/wsprrypi-history
  sha256sum "$history/incarnation"
  stat -Lc '%d:%i' "$history/history-receipts.sqlite3"
  python3 - "$id" <<'PY'
import json,sqlite3,sys
from pathlib import Path
db=sqlite3.connect("file:/var/lib/wsprrypi-history/history-receipts.sqlite3?mode=ro",uri=True)
assert db.execute("SELECT pi,incarnation,fence FROM meta").fetchall()==[(sys.argv[1],Path("/var/lib/wsprrypi-history/incarnation").read_text(),0)]
print(db.execute("SELECT * FROM lane ORDER BY name").fetchall())
spool=sqlite3.connect("file:/var/lib/wsprry-history-forwarder/queue.sqlite?mode=ro",uri=True)
rows={json.loads(row[0])["id"]:json.loads(row[0]) for row in spool.execute("SELECT payload FROM queue")}
assert all(rows[r["id"]]==r for r in json.load(open("/run/expected"))["records"])
PY
  if [[ $scenario == insights-on ]];then
   test -S /run/wsprrypi-observation/producer.sock
   runuser -u wsprry-history-reader -- "$py" -I - "$id" > /run/head <<'PY'
import sys,json
from wsprry_history import observation
desc=observation.request("describe")
assert desc["executor_id"]==sys.argv[1]
print(desc["window"]["head"])
PY
   cat /run/head
  fi
  find "$base" -printf '%p %m %u %g %l\n' -type f -exec sha256sum {} + |sort
  if [[ $scenario == insights-off ]];then
   test ! -e "$drop"
   test ! -e /run/wsprrypi-observation/producer.sock
  fi
  for u in wsprry-history-{reader,forwarder};do
   systemctl show -p UnitFileState -p ActiveState -p MainPID -p NRestarts "$u"
   systemctl cat "$u"|sha256sum
  done
  if [[ $scenario == insights-on ]];then sha256sum "$drop";fi
 fi
}
verify
snapshot >/run/before
version=$(dpkg-query -W -f='${Version}' wsprrypi-core)
transaction --reinstall "${packages[@]}"
test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" = "$version"
verify
snapshot >/run/after
cmp /run/before /run/after
feed new
if [[ $scenario == insights-on ]];then
 # Require a pre-dpkg refusal even with a legitimate station receipt.
 cp -p "$drop" /run/owned
 echo '# foreign edit' >>"$drop"
 snapshot >/run/conflict
 if install_station "${packages[@]}" >/run/refusal 2>&1;then exit 1;fi
 grep -F "unrecognized observation override" /run/refusal
 test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" = "$version"
 test "$(systemctl show -p MainPID --value wsprrypi)" = "$pid"
 test ! -e "$aptroot/transaction.json"
 snapshot >/run/refused
 cmp /run/conflict /run/refused
 cp -p /run/owned "$drop"
 echo PASS-installed-refusal
fi
transaction "${packages[@]}"
dpkg --compare-versions "$(dpkg-query -W -f='${Version}' wsprrypi-core)" gt "$version"
verify
snapshot >/run/after
cmp /run/before /run/after
if [[ $scenario != insights-alone ]];then
 # Exercise the candidate's own preflight and maintainer scripts on reinstall.
 candidate=$(dpkg-query -W -f='${Version}' wsprrypi-core)
 transaction --reinstall "${packages[@]}"
 test "$(dpkg-query -W -f='${Version}' wsprrypi-core)" = "$candidate"
 verify
 snapshot >/run/after
 cmp /run/before /run/after
fi
if [[ $scenario == insights-on ]];then
 # The TLS sink only acknowledges the wire batches. No collector is installed.
 "$py" -I - <<'PY'
from http.server import HTTPServer,BaseHTTPRequestHandler
from pathlib import Path
import ssl,json,sqlite3,time
from wsprry_history import handoff as wire
base=Path('/etc/wsprry-history')
expected=json.load(open('/run/expected'))
db=sqlite3.connect('file:/var/lib/wsprry-history-forwarder/queue.sqlite?mode=ro',uri=True)
def checkpoint():
    return db.execute("SELECT pos FROM checkpoint WHERE lane='native'").fetchone()[0]
head=Path("/run/head").read_text().strip()
assert checkpoint()==head
def queued():
    return {json.loads(row[0])["id"] for row in db.execute("SELECT payload FROM queue")}
want={r["id"]:r for r in expected["records"]}
assert set(want)<=queued()
seen=set()
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        assert self.path=="/v1/batches"
        assert self.headers["Authorization"]=="Bearer "+(base/"credentials/token").read_text().strip()
        batch=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        results=[]
        for rec in batch["records"]:
            key=rec["id"]
            assert key not in seen
            if key in want:
                assert rec==want[key]
            seen.add(key)
            results.append(dict(id=key,digest=wire.digest(rec),status="accepted"))
        data=wire.encode(dict(v=1,batch=wire.digest(batch),results=results))
        self.send_response(200)
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)
class Endpoint(HTTPServer):
    def handle_error(self, request, client_address):
        raise
server=Endpoint(("127.0.0.1",9443),Handler)
ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(base/"collector-ca.pem","/run/key")
server.socket=ctx.wrap_socket(server.socket,server_side=True)
server.timeout=.5
deadline=time.monotonic()+80
while time.monotonic()<deadline:
    server.handle_request()
    if set(want)<=seen and not queued().intersection(want):
        break
else:
    raise TimeoutError("acknowledgement missing")
assert checkpoint()==head
assert db.execute("SELECT origin FROM delivery_origin").fetchone()==("https://127.0.0.1:9443",)
print("PASS-delivery",len(want),"checkpoint matches producer")
PY
fi
echo PASS-final "$scenario"
