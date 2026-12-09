#!/usr/bin/env python3
"""test_live_serve.py: the one-file page server, on 127.0.0.1 and a port the system picks, against a temp folder."""
import http.client, importlib.util, os, sys, tempfile, threading
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('live_serve', os.path.join(HERE, '..', 'bin', 'live_serve.py')); S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
bad = 0


def check(name, cond):
    global bad
    print(('PASS ' if cond else 'FAIL ') + name)
    bad += 0 if cond else 1


T = tempfile.mkdtemp(); page = os.path.join(T, 'live.html'); open(os.path.join(T, 'state.db'), 'w').write('SECRET-STORE'); open(os.path.join(T, 'sched-decisions.jsonl'), 'w').write('SECRET-LOG')
S.FILE = page
srv = S.http.server.ThreadingHTTPServer(('127.0.0.1', 0), S.Page); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start(); port = srv.server_address[1]
S.Page.log_message = lambda *a, **k: None


def ask(method, path, raw=False):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    if raw:
        c.putrequest(method, path, skip_host=False, skip_accept_encoding=True); c.endheaders()
    else:
        c.request(method, path)
    r = c.getresponse(); body = r.read(); h = dict((k.lower(), v) for k, v in r.getheaders()); c.close()
    return r.status, body, h


st, body, h = ask('GET', '/')
check('before the page exists: 503 in plain words, not a traceback', st == 503 and b'not been written yet' in body)
open(page, 'w').write('<!DOCTYPE html><title>Build servers, live</title>one')
st, body, h = ask('GET', '/')
check('GET / is the page', st == 200 and body.endswith(b'one') and h['content-type'] == 'text/html; charset=utf-8')
check('never cached, never sniffed, and the browser may load nothing from elsewhere', h['cache-control'] == 'no-store' and h['x-content-type-options'] == 'nosniff'
      and "default-src 'none'" in h['content-security-policy'] and "connect-src 'self'" in h['content-security-policy'])
check('GET /live.html and a query string are the same page', ask('GET', '/live.html')[1] == body and ask('GET', '/?x=1')[0] == 200)
open(page, 'w').write('<!DOCTYPE html>two')
check('the file is read at every request', ask('GET', '/')[1].endswith(b'two'))
st, body2, h = ask('HEAD', '/')
check('HEAD: the headers and no body', st == 200 and body2 == b'' and h['content-length'] == str(len('<!DOCTYPE html>two')))
# ('//' is not in this list: Python's own server reads a doubled leading slash as '/', which is the page itself)
for path in ('/state.db', '/sched-decisions.jsonl', '/live.html/', '/../state.db', '/..%2fstate.db', '/%2e%2e/state.db', '/live.html%00', '/.', '/index.html', '/live.htm'):
    st, b, _ = ask('GET', path, raw=True)
    check('no other path is served: %s' % path, st == 404 and b'SECRET' not in b)
for m in ('POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS'):
    st, b, _ = ask(m, '/')
    check('%s is refused' % m, st == 405)
check('the page file is the only file it can name: no folder is ever joined to a request path', 'os.path.join' not in open(os.path.join(HERE, '..', 'bin', 'live_serve.py')).read())
srv.shutdown()
print('%d failed' % bad if bad else 'all passed')
sys.exit(1 if bad else 0)
