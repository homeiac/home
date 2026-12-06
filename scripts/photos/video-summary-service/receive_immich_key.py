#!/usr/bin/env python3
"""Receive an owner-created scoped key through a one-use loopback form.

For an explicitly authorized operator only. No key is logged. The receiver
validates asset.read-only permissions with Immich before writing mode 0600.
It never reads browser cookies or changes another key's permissions.
"""
import argparse
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from probe_immich_search import request


def main() -> None:
    """Serve one private local form and save the validated credential."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, required=True)
    args = parser.parse_args()
    path = args.state / 'immich-search-key.json'
    if path.exists():
        parser.error('Dedicated key already saved; refusing to overwrite')
    route = '/' + secrets.token_urlsafe(32)
    saved = False

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            """Suppress request and credential logs."""

        def respond(self, status: int, body: str) -> None:
            self.send_response(status)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Security-Policy', "default-src 'none'; form-action 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body.encode())

        def do_GET(self) -> None:
            if self.path != route:
                self.respond(404, 'Not found')
                return
            self.respond(200, '<h1>Save dedicated Immich search key</h1>'
                         '<p>Local operator transfer; asset.read only. Saved privately, never logged.</p>'
                         '<form method="post"><label>Dedicated key <input type="password" name="key" autocomplete="off"></label>'
                         '<button>Validate and save privately</button></form>')

        def do_POST(self) -> None:
            nonlocal saved
            origin = f'http://127.0.0.1:{self.server.server_port}'
            length = int(self.headers.get('Content-Length', '0'))
            if self.path != route or self.headers.get('Origin') != origin or not 0 < length < 4096:
                self.respond(403, 'Rejected')
                return
            key = parse_qs(self.rfile.read(length).decode()).get('key', [''])[0].strip()
            try:
                info = request(key, '/api-keys/me')
                if info['permissions'] != ['asset.read'] or info['name'] != 'video-summary-search-readonly':
                    raise ValueError('Wrong key scope or name')
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, 'w') as handle:
                    json.dump({'secret': key, 'apiKey': info}, handle)
            except Exception as error:
                print('Validation failure type: ' + type(error).__name__, flush=True)
                self.respond(400, 'Validation failed; no credential details logged')
                return
            saved = True
            self.respond(200, '<h1>Dedicated key saved privately</h1><p>Verified permissions: asset.read only.</p>')

    with HTTPServer(('127.0.0.1', 0), Handler) as server:
        server.timeout = 600
        print(f'http://127.0.0.1:{server.server_port}{route}', flush=True)
        while not saved:
            server.handle_request()
    print('Dedicated key saved with mode 0600; receiver stopped.', flush=True)


if __name__ == '__main__':
    main()
