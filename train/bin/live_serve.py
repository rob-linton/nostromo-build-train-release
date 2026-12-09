#!/usr/bin/env python3
"""live_serve.py --bind ADDR --port N [--file PATH]: the build servers' page over plain HTTP, for a browser on the VPN.

It serves ONE file (default ~/train-v3/live.html, which train/bin/live.py rewrites every few seconds) at "/" and at
"/live.html", to GET and HEAD, and nothing else: no folder listing, no other path, no other file of the state folder.
The page holds change titles and descriptions, so bind it to the address the VPN reaches, never to every interface of a
machine on an open network. Read-only: it never writes, and it reads nothing of the train but that one file."""
import http.server
import os
import sys

FILE = os.path.expanduser('~/train-v3/live.html')
PATHS = ('/', '/live.html')
CSP = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


class Page(http.server.BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version = 'train-live', '', 'HTTP/1.1'

    def answer(self, body_too):
        if self.path.split('?', 1)[0].split('#', 1)[0] not in PATHS:
            return self.plain(404, 'Not here. The build servers page is at /\n', body_too)
        try:
            with open(FILE, 'rb') as fh:
                body = fh.read()
        except OSError:
            return self.plain(503, 'The page has not been written yet; try again in a few seconds.\n', body_too)
        self.send_response(200)
        for k, v in (('Content-Type', 'text/html; charset=utf-8'), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'),
                     ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'no-referrer'), ('Content-Security-Policy', CSP)):
            self.send_header(k, v)
        self.end_headers()
        if body_too:
            self.wfile.write(body)

    def plain(self, code, text, body_too=True):
        body = text.encode()
        self.send_response(code)
        for k, v in (('Content-Type', 'text/plain; charset=utf-8'), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff')):
            self.send_header(k, v)
        self.end_headers()
        if body_too:
            self.wfile.write(body)

    def do_GET(self):
        self.answer(True)

    def do_HEAD(self):
        self.answer(False)

    def refuse(self):
        self.plain(405, 'This page is read-only.\n')

    do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = refuse

    def log_message(self, fmt, *args):          # one quiet line for anything that is not an ordinary page read
        if not (len(args) >= 2 and str(args[1]) == '200'):
            sys.stderr.write('%s %s %s\n' % (self.log_date_time_string(), self.client_address[0], fmt % args))


def main():
    global FILE
    a = sys.argv[1:]
    g = lambda k, d: a[a.index(k) + 1] if k in a else d
    if '--bind' not in a or '--port' not in a:
        print(__doc__)
        return 2
    FILE = os.path.expanduser(g('--file', FILE))
    srv = http.server.ThreadingHTTPServer((g('--bind', ''), int(g('--port', '0'))), Page)
    srv.daemon_threads = True
    print('serving %s at http://%s:%d/ (one file, read-only)' % (FILE, srv.server_address[0], srv.server_address[1]), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
