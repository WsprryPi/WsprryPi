#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Loopback-only HTTPS redirect rehearsal, inside a disposable guest."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote
import ssl


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        host = self.headers['Host']
        path = unquote(self.path).lstrip('/')
        assets = 'WsprryPi/apt/releases/download/'
        if '..' in path or not path.startswith(('pool/', 'dists/', assets)):
            return self.send_error(404)
        mode = Path('/run/mode').read_text().strip()
        print(host, path, mode, flush=True)
        if host == 'candidate.invalid':
            if path.startswith(assets):
                return self.send_error(404)
            if path.startswith('pool/'):
                path = assets + path.removeprefix('pool/').replace('~rc.', '.rc.', 1)
            self.send_response(302)
            self.send_header("Content-Length","0")
            scheme = 'http' if mode == 'downgrade' else 'https'
            self.send_header('Location', f'{scheme}://objects.invalid/{path}')
            self.end_headers()
            return
        if path.startswith('pool/'):
            return self.send_error(404)
        if path.startswith(assets):
            # The guest stores the original signed pool, unlike GitHub.
            tag, _, name = path.removeprefix(assets).partition('/')
            if not tag or '/' in name or '~rc.' in name:
                return self.send_error(404)
            path = f'pool/{tag}/' + name.replace('.rc.', '~rc.', 1)
        root = Path('/input/feed')
        if path.startswith('dists/') and '/by-hash/' not in path:
            root = root/'snapshots'/Path('/run/snapshot').read_text().strip()
        obj = root/path
        if host != 'objects.invalid' or not obj.is_file():
            return self.send_error(404)
        data = obj.read_bytes()
        if (mode == 'payload' and path.startswith('pool/')) or (mode == 'index' and '/binary-' in path):
            data = bytes([data[0] ^ 1]) + data[1:]
        if mode == 'expired' and path.endswith('/InRelease'):
            data = (Path('/input')/('expired-'+path.split('/')[1])).read_bytes()
        if mode == 'unsigned' and path.endswith('/InRelease'):
            data = data.split(b'\n\n',1)[1].split(b'-----BEGIN PGP SIGNATURE')[0]
        self.send_response(200)
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain('/run/cert','/run/key')
    server = ThreadingHTTPServer(('127.0.0.1',443),Handler)
    server.socket = ctx.wrap_socket(server.socket,server_side=True)
    server.serve_forever()
