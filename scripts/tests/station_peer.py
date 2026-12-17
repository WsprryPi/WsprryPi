# SPDX-License-Identifier: MIT
"""Mutually authenticated loopback peer for the disposable migration guest."""
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys

client = Path('/root/guest-client')
peer = Path('/run/station-peer')
mode, = sys.argv[1:]
if mode not in ('seed', 'verify') or not Path('/run/guest-peer').is_file():
    raise SystemExit('disposable guest fixture required')
if mode == 'seed':
    os.umask(0o077)
    peer.mkdir()
    client.mkdir()

    def openssl(*args):
        subprocess.run(['openssl', *args], cwd=peer, check=True, stdout=subprocess.DEVNULL)

    key = ['-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:P-256', '-nodes']
    openssl('req', '-x509', *key, '-days', '2', '-subj', '/CN=Guest CA',
            '-addext', 'basicConstraints=critical,CA:TRUE', '-out', 'ca.crt', '-keyout', 'ca.key')
    for name, purpose in [('client', 'clientAuth'), ('server', 'serverAuth')]:
        openssl('req', '-new', *key, '-subj', '/CN='+name, '-keyout', name+'.key', '-out', 'csr')
        ext = 'extendedKeyUsage='+purpose+'\n'
        if name == 'server':
            ext += 'subjectAltName=DNS:pico-test.local\n'
        (peer/'ext').write_text(ext)
        openssl('x509', '-req', '-in', 'csr', '-CA', 'ca.crt', '-CAkey', 'ca.key',
                '-CAcreateserial', '-days', '2', '-extfile', 'ext', '-out', name+'.crt')
    for name in ('ca.crt', 'client.crt', 'client.key'):
        (client/name).write_bytes((peer/name).read_bytes())
    (peer/'client.key').unlink()
    (peer/'ca.key').unlink()

ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.minimum_version = ssl.TLSVersion.TLSv1_3
ctx.set_alpn_protocols(['http/1.1'])
ctx.load_cert_chain(peer/'server.crt', peer/'server.key')
ctx.load_verify_locations(peer/'ca.crt')
ctx.verify_mode = ssl.CERT_REQUIRED
with socket.create_server(('127.0.0.1', 18444)) as listener:
    listener.settimeout(15)
    with subprocess.Popen(['/input/probe', mode]) as process:
        raw, _ = listener.accept()
        raw.settimeout(15)
        with ctx.wrap_socket(raw, server_side=True) as channel:
            if channel.getpeercert(True) != ssl.PEM_cert_to_DER_cert((peer/'client.crt').read_text()):
                raise RuntimeError('client certificate changed')
        if process.wait(timeout=20):
            raise RuntimeError('station probe failed')
print('PASS-authenticated-client', mode)
