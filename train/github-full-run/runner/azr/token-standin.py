#!/usr/bin/env python3
"""Loopback stand-in for the Entra token endpoint (L6, 8 Dec 2026; NOT-RUN-38-DAYPLAN row 6, A20-A21).

azure_identity's ClientSecretCredential posts to $AZURE_AUTHORITY_HOST/<tenant>/oauth2/v2.0/token. This answers that
one path with an UNSIGNED bearer token for the requested scope's audience (https://storage.azure.com), the same shape
pr_2026_11_09_azurite_oauth_primary_ops_tests mints itself. Azurite's `--oauth basic` checks audience, issuer and
lifetime but not the signature. Binds 127.0.0.1 only. No Entra account, dummy ids; the client secret is never logged.
Usage: token-standin.py <port> <cert.pem> <key.pem>
"""
import base64
import http.server
import json
import re
import ssl
import sys
import time
import urllib.parse

PORT, CERT, KEY = int(sys.argv[1]), sys.argv[2], sys.argv[3]
PATH_RE = re.compile(r"/([0-9a-fA-F-]{36})/oauth2/v2\.0/token")


def b64(obj):
    return base64.urlsafe_b64encode(json.dumps(obj, separators=(",", ":")).encode()).rstrip(b"=").decode()


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        m = PATH_RE.fullmatch(self.path)
        n = int(self.headers.get("Content-Length") or 0)
        form = urllib.parse.parse_qs(self.rfile.read(n).decode())
        if not m or form.get("grant_type") != ["client_credentials"] or not form.get("client_id"):
            print(f"TOKEN-STANDIN refused path={self.path} grant={form.get('grant_type')}", flush=True)
            self._send(400, {"error": "invalid_request", "error_description": "stand-in: unexpected request",
                             "error_codes": [900144]})
            return
        tenant = m.group(1)
        scope = form.get("scope", [""])[0]
        aud = scope[: -len("/.default")] if scope.endswith("/.default") else scope
        now = int(time.time())
        token = ".".join([
            b64({"alg": "RS256", "typ": "JWT"}),
            b64({"aud": aud, "iss": f"https://sts.windows.net/{tenant}/", "tid": tenant,
                 "oid": "00000000-0000-4000-8000-8bf05f3d4d6c",
                 "iat": now - 60, "nbf": now - 60, "exp": now + 3600}),
            "c2ln",
        ])
        print(f"TOKEN-STANDIN issued tenant={tenant} scope={scope} aud={aud}", flush=True)
        self._send(200, {"token_type": "Bearer", "expires_in": 3600, "ext_expires_in": 3600, "access_token": token})

    def do_GET(self):
        self._send(404, {"error": "not_found"})

    def log_message(self, *args):
        pass


srv = http.server.HTTPServer(("127.0.0.1", PORT), Handler)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.minimum_version = ssl.TLSVersion.TLSv1_2
ctx.load_cert_chain(CERT, KEY)
srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
print(f"TOKEN-STANDIN ready 127.0.0.1:{PORT}", flush=True)
srv.serve_forever()
