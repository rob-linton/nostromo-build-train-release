"""stall-replay.py [days]: read-only. Replays the stall rule's inputs from the store's one-minute admission samples: every
stretch of 5 minutes or more with no row start, with the two candidate counts beside it: active launcher units (what the
rule counts today) and rows waiting at the picker (the picker's own waiter list, seen in the last 3 minutes)."""
import sqlite3, os, sys, time, json
days = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser('~/train-v3/state.db'), uri=True, timeout=30)
now = time.time(); f = lambda t: time.strftime('%d %H:%M:%SZ', time.gmtime(t))
ev = []
for t, data in c.execute("select t, data from events where kind='admission.sample' and t > ? order by t", (now - days * 86400,)):
    try: d = json.loads(data)
    except ValueError: continue
    op = d.get('ordered_picker') or {}
    ev.append((t, d.get('picks') or 0, d.get('launchers_waiting'), op.get('waiters') if op else None, op.get('by_class') if op else None, d.get('load5_at_hold') or {}, d.get('hold_total') or 0))
print('%d one-minute samples over %.1f days; with a picker waiter count: %d' % (len(ev), days, sum(1 for e in ev if e[3] is not None)))
old5 = new5 = old10 = new10 = 0; run = []
def close(run):
    global old5, new5, old10, new10
    if not run: return
    span = run[-1][0] - run[0][0] + 60
    if span < 300: return
    tail = [e for e in run if e[0] - run[0][0] >= 240]
    lw = min((e[2] if e[2] is not None else 0) for e in tail); pw = min((e[3] if e[3] is not None else 0) for e in tail)
    loads = {}
    for e in tail: loads.update(e[5])
    o5, n5 = lw >= 5, pw >= 5; old5 += o5; new5 += n5
    if span >= 600: old10 += o5; new10 += n5
    print('  %s for %4d s | launcher units (lowest after 4 min) %3d | rows at the picker (lowest) %3d %s | holds %d | 5-min loads at holds %s | today\'s count %s, picker count %s' % (f(run[0][0]), span, lw, pw, json.dumps(tail[-1][4] or {}), sum(e[6] for e in run), loads, 'OVER 5' if o5 else 'under', 'OVER 5' if n5 else 'under'))
for e in ev:
    if e[1] == 0: run.append(e)
    else: close(run); run = []
close(run)
print('stretches of 5 min or more with no start: by today\'s count %d would meet "5 waiting" (%d of them 10 min or more); by the picker count %d (%d). The rule also needs a host 20 under the hold.' % (old5, old10, new5, new10))
