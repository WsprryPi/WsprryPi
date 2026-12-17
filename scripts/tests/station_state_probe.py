# SPDX-License-Identifier: MIT
"""Redacted comparisons inside a disposable station guest."""
import sqlite3,hashlib,json,pathlib
P=pathlib.Path
h=lambda b:hashlib.sha256(b).hexdigest()
db,=P('/var/lib/wsprrypi/application-state').glob('generation-*/state.sqlite3')
con=sqlite3.connect(f'file:{db}?mode=ro',uri=True)
assert con.execute('pragma integrity_check').fetchone()==('ok',)
print(db)
for table in ('metadata','records','record_versions'):
 for k,v in con.execute(f'select * from {table} order by 1'):
  b=v if isinstance(v,bytes) else str(v).encode()
  print(table,k,h(b))
  if b'EM19' in b: print('CUSTOM')
for f in ('/var/lib/wsprrypi/application-state/authority.json','/var/lib/wsprrypi/listeners.json','/var/lib/wsprrypi-apt/enrollment.json','/var/lib/wsprrypi-maintenance/jobs.json','/etc/wsprrypi/operator.conf','/etc/wsprrypi/apache-proxy.conf','/etc/wsprrypi/apache-network-policy.conf'):
 p=P(f)
 if p.exists():print(f,h(p.read_bytes()))
