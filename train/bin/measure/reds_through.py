"""reds-through.py <from UTC> <to UTC>: read-only, from the v3 store. Every row that was running at any moment between the
two times (2026-12-08T23:43:00Z form), judged by its STEP results (rows.steps is a list of [code, "T:<step>"]): green = ended
with every step 0; red = a step with a code that is not 0 and not a deliberate stop (143, -15, 137, -9); stopped = a
deliberate stop (NOT-RUN, never red); running. A red row's cause is not read here: read the row's own verdict lines in
~/review_lane/detached/<tag>.raw on its host before naming one."""
import sqlite3, os, sys, time, json, calendar
ts = lambda s: calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))
a, b = ts(sys.argv[1]), ts(sys.argv[2]); STOP = (143, -15, 137, -9)
c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser('~/train-v3/state.db'), uri=True, timeout=30)
f = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t)) if t else '-'
out = {'green': [], 'red': [], 'stopped': [], 'running': [], 'ended with no step recorded': []}
for tag, host, state, rc, steps, st, en in c.execute("select tag, host, state, rc, steps, started_at, ended_at from rows where started_at is not null and started_at <= ? and (ended_at is null or ended_at >= ?)", (b, a)):
    try: sj = [s for s in (json.loads(steps) if steps else []) if isinstance(s, list) and len(s) == 2]
    except ValueError: sj = []
    bad = [s for s in sj if s[0] != 0 and s[0] not in STOP]; stop = [s for s in sj if s[0] in STOP]
    k = 'red' if bad else 'running' if state != 'ended' else 'stopped' if (stop or rc in STOP) else 'green' if sj and rc == 0 else 'ended with no step recorded' if not sj else 'red'
    out[k].append((tag, host, rc, bad or stop, st, en))
print('rows running at some moment from %s to %s: %d' % (sys.argv[1], sys.argv[2], sum(len(v) for v in out.values())))
for k, v in out.items():
    print('  %-28s %d' % (k, len(v)))
    if k in ('red', 'stopped', 'ended with no step recorded'):
        for tag, host, rc, s, st, en in v: print('      %s on %s, launcher code %s, steps %s, ran %s to %s' % (tag, host, rc, json.dumps(s)[:160], f(st), f(en)))
