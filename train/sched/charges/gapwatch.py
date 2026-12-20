#!/usr/bin/env python3
"""Watch the 2-starts-per-gap trial (rr/PICK-GAP-N + rr/ORDERED-K; observer YES 16:31 AEDT 20 Dec). Waits up to 90 min for the
files, then for 30 min: pulls the brake (removes both, CHANGES line) on load5 > 90 at two sampler reads running, oom_kill rising
above its value at the switch, or 4+ rows ending non-zero with a failed step within 10 min. Prints a 5-minute summary."""
import os, re, time, sqlite3, json, calendar
RR = '/var/tmp/example-lane/rr'; FILES = [f'{RR}/PICK-GAP-N', f'{RR}/ORDERED-K']
SAMP = os.path.expanduser('~/train-v3/load-spikes.log'); MEM = os.path.expanduser('~/train-v3/mem-samples.log')
DB = 'file:' + os.path.expanduser('~/train-v3/state.db') + '?mode=ro'
st = lambda t=None: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
def tail(p, n=300000):
    with open(p, 'rb') as fh:
        fh.seek(0, 2); fh.seek(max(0, fh.tell() - n)); return fh.read().decode('utf-8', 'replace').splitlines()
def ts(l):
    try: return calendar.timegm(time.strptime(l[:20], '%Y-%m-%dT%H:%M:%SZ'))
    except ValueError: return 0
t0 = time.time()
while not all(os.path.exists(f) for f in FILES):
    if time.time() - t0 > 5400: print(st(), 'files never went in; watch ends'); raise SystemExit
    time.sleep(20)
since = max(os.stat(f).st_mtime for f in FILES); print(st(), 'trial in since', st(since), flush=True)
def oom():
    v = [int(m.group(1)) for l in tail(MEM) if ' worker_b HOST ' in l for m in [re.search(r'oom_kill=(\d+)', l)] if m]
    return v[-1] if v else None
base = oom(); last5 = 0
while time.time() - since < 1800:
    if not all(os.path.exists(f) for f in FILES): print(st(), 'a file went by another hand; watch ends'); raise SystemExit
    now = time.time(); why = None
    l5 = [(ts(l), float(m.group(1))) for l in tail(SAMP) if ' worker_b LOAD ' in l for m in [re.search(r'LOAD [\d.]+ ([\d.]+)', l)] if m and ts(l) > since]
    if len(l5) >= 2 and l5[-1][1] > 90 and l5[-2][1] > 90: why = f'load5 {l5[-2][1]} and {l5[-1][1]} over 90 at two reads running'
    o = oom()
    if why is None and base is not None and o is not None and o > base: why = f'oom_kill rose {base} -> {o}'
    c = sqlite3.connect(DB, uri=True)
    # Judge a row by its STEPS, never its end code (CLAUDE.md; the observer 20 Dec 17:24 AEDT: rows ended rc 0 with failed steps
    # inside and this watch said 0). A step counts when its rc is not 0 or 143 (stopped) and its name does not end in RED.
    bad = [t for t, rc, s in c.execute("select tag, rc, steps from rows where host='worker_b' and ended_at > ? and ended_at > ?", (now - 600, since))
           if any(x[0] not in (0, 143) and not x[1].upper().endswith('-RED') for x in json.loads(s or '[]'))]
    starts5 = c.execute("select count(*) from rows where host='worker_b' and started_at > ?", (now - 300,)).fetchone()[0]
    running = c.execute("select count(*) from rows where host='worker_b' and state='running'").fetchone()[0]; c.close()
    if why is None and len(bad) >= 4: why = f'{len(bad)} rows ended non-zero with a failed step in 10 min: {bad[:6]}'
    if now - last5 >= 300:
        print(st(), f'load5 {l5[-1][1] if l5 else "?"} running {running} starts/5min {starts5} oom {o} nonzero10min {len(bad)}', flush=True); last5 = now
    if why:
        for f in FILES:
            try: os.rename(f, f + '.brake-' + st().replace('-', '').replace(':', ''))
            except OSError as e: print(st(), 'COULD NOT MOVE', f, e)
        with open(f'{RR}/CHANGES', 'a') as fh:
            fh.write(f'{st()} OPTIMISER BRAKE (observer YES 16:31 AEDT): rr/PICK-GAP-N and rr/ORDERED-K set aside: {why}. Undo on the observer\'s word: rename back.\n')
        print(st(), 'BRAKE PULLED:', why, flush=True); raise SystemExit
    time.sleep(30)
print(st(), 'trial clean for 30 min; watch ends', flush=True)
