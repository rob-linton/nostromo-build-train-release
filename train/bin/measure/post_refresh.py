"""Every figure in the draft Slack post, re-read at this minute. Read-only. usage: post_refresh.py"""
import sys, os, time, sqlite3, calendar, json, io, contextlib, re
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, '..')); sys.path.insert(0, os.path.join(H, '..', '..', 'lib'))
import report as R
RR = '/var/tmp/example-lane/rr'; ST = os.path.expanduser('~/train-v3')
now = int(time.time()); on = calendar.timegm((2026, 12, 7, 6, 32, 13))
print('clock %s (AEDT %s)' % (time.strftime('%FT%TZ', time.gmtime(now)), time.strftime('%a %d %b %H:%M', time.gmtime(now + 11 * 3600))))
print('scheduler on since 06:32:13Z 7 Dec: %.1f hours' % ((now - on) / 3600.0))
f = os.path.join(RR, 'SCHED-V3-ON'); print('flag:', open(f).read().split()[0][:12] if os.path.exists(f) else 'ABSENT', '| trip/fallback files:', [x for x in os.listdir(RR) if re.search(r'SCHED-V3-ON\.|TRIP|FALLBACK', x, re.I)])
c = sqlite3.connect('file:' + ST + '/state.db?mode=ro', uri=True, timeout=30)
for tag in ('crall-d8ebd765-g', 'crall-539d2645-a'):
    r = c.execute('select state, started_at, ended_at, steps from rows where tag=?', (tag,)).fetchone()
    if r:
        st = json.loads(r[3] or '[]'); print('full run', tag, r[0], 'red steps:', [s for s in st if s and s[0] not in (0, '0')], '| %s min' % ((int(r[2] or now) - int(r[1])) // 60))
import trainlib as T
cr = T.db(ST + '/state.db', readonly=True)
def lines(hours, at):
    sections, head = R.build(cr, hours, now=at)
    return R.render(sections[1:4], head)
for name, at in (('LAST 24 h', now), ('THE 24 h BEFORE', now - 86400)):
    txt = lines(24, at)
    keep = [l for l in txt.split('\n') if re.search(r'merge|queue|lead|commit|signed|median|p90|n=', l, re.I)]
    print('=====', name); print('\n'.join(k[:230] for k in keep[:40]))
s = open(ST + '/STATUS.md', errors='replace').read()
for l in s.split('\n'):
    if re.search(r'waiting|launch', l, re.I): print('STATUS:', l[:260]); break
