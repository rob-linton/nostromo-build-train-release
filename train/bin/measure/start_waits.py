#!/usr/bin/env python3
"""start_waits.py <minutes back> [--append FILE]: read-only. Each row's start wait, from its first slot ask to its pick, in
rr/slotpick-answers.log, with what the row is for. Made 13 Dec 2026 for the observer's question (do critical-path rows wait
behind ordinary ones?) and the Captain's decision on a critical start order (observer: decide after W1 with 24 h of numbers).
Kinds: NCRIT (the pick line carries NCRIT: the NARROW critical order, Captain 14 Dec 21:28 AEDT, class 1 for crit=window|crit=redfix
list PRs; switched off at the 13:00Z read on 14 Dec, the Captain 23:33 AEDT "Leave it off"), RFIX (the red-fix start order, the
Captain ~12:56Z 14 Dec: class 1 only for a crit=redfix line with a live until=, at most 3 rows a PR in 2 h; 'ordinary' leaves out NCRIT
and RFIX), CRIT (the pick line carries L6's CRIT word only: flagged critical; first-in-class 13-14 Dec 09:39Z, arrival order after), main-PR (a PR whose base is main: the window and main fixes), hand (an l6 row with no PR number: int-red fix rows,
oracles and credits are of this kind, along with other hand rows; read rr/CHANGES for which), int-PR (a PR on integration or
stacked), other. A row with no pick yet is 'open' (wait so far shown) while it asked in the last 10 min; after that it is left out (its launcher was stopped). Base comes from ~/train-v3/state.db changes.
SW_NOW=<epoch> ends the window at that time (a past hour, e.g. the revert clause's baseline).
--append writes "utc<TAB>tag<TAB>first_ask<TAB>wait_s<TAB>state<TAB>pr<TAB>kind" for picked rows not already in FILE."""
import os, re, sqlite3, statistics, sys, time
mins = int(sys.argv[1]) if len(sys.argv) > 1 else 60
app = sys.argv[sys.argv.index('--append') + 1] if '--append' in sys.argv else None
now = int(os.environ.get("SW_NOW") or time.time()); t0 = now - mins * 60   # SW_NOW=<epoch>: a past window ends there
HOLDS = re.compile(r'^(HOLD|WAIT|WAIT-UNLOCKED|HOLD-FASTPOLL):?$')
# one episode per ask-to-pick: a tag comes back for every new head (cover<PR>one, l6one<PR>), so a pick closes the episode
# and the tag's next ask opens a new one
openq, last, eps = {}, {}, []   # eps: (tag, first, pick, crit)
with open('/var/tmp/example-lane/rr/slotpick-answers.log', errors='replace') as fh:
    for ln in fh:
        f = ln.split()
        if len(f) < 3 or not f[0].isdigit(): continue
        t = int(f[0])
        if t < t0 - 6 * 3600: continue
        tag = f[1]
        if tag.endswith('.sh'):   # queue-X-*.sh <sha> <tag> ...: the row's tag is the third word
            tag = f[3] if len(f) > 3 else tag
        openq.setdefault(tag, t); last[tag] = t
        if not HOLDS.match(f[-1]):
            eps.append((tag, openq.pop(tag), t, 'RFIX' if 'RFIX' in f else 'NCRIT' if 'NCRIT' in f else 'CRIT' if 'CRIT' in f else None))   # L6's CRIT word; NCRIT = narrow (14 Dec)
c = sqlite3.connect('file:' + os.path.expanduser('~/train-v3/state.db') + '?mode=ro', uri=True)
base = dict(c.execute('select pr, base from changes'))
def kind(tag):
    m = re.search(r'(\d{4,6})', tag.split('-')[0]); pr = int(m.group(1)) if m else None   # l6one16058, cover15192one, l6ns16428
    if pr and pr in base: return pr, ('main-PR' if base[pr] == 'main' else 'int-PR')
    if tag.startswith('l6') and not pr: return None, 'hand'
    return pr, 'other'
out = []
for tag, ft, pt, cr in eps:
    if pt < t0 or pt > now: continue   # picks after the window end are not in it (SW_NOW, 14 Dec)
    pr, k = kind(tag)
    out.append((tag, ft, pt - ft, 'picked', pr, cr or k))
for tag, ft in openq.items():
    if now - last[tag] > 600: continue   # gone: no ask for 10 min (launcher stopped)
    pr, k = kind(tag)
    out.append((tag, ft, now - ft, 'open', pr, k))
iso = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
by = {}
for o in out:
    if o[3] == 'picked': by.setdefault(o[5], []).append(o[2])
print(f'start waits, first ask to pick, picks in the last {mins} min (to {iso(now)}):')
for k, v in sorted(by.items()):
    v.sort(); print(f'  {k:8s} n={len(v):3d} median {statistics.median(v)/60:5.1f} min  p90 {v[min(len(v)-1, int(.9*len(v)))]/60:5.1f} min  over 5 min {sum(x > 300 for x in v)}')
ordv = sorted(x for k, v in by.items() if k not in ('NCRIT', 'RFIX') for x in v)   # the narrow order's bar: every pick but NCRIT ('ordinary')
if ordv: print(f'  {"ordinary":8s} n={len(ordv):3d} median {statistics.median(ordv)/60:5.1f} min  p90 {ordv[min(len(ordv)-1, int(.9*len(ordv)))]/60:5.1f} min  (all but NCRIT and RFIX)')
for o in sorted(out, key=lambda o: -o[2])[:15]:
    print(f'  {o[2]:5d} s {o[3]:6s} {o[5]:8s} {o[0]} first {iso(o[1])}')
if app:
    seen = set()
    if os.path.exists(app): seen = {l.split('\t')[1] + '@' + l.split('\t')[2] for l in open(app) if '\t' in l}
    with open(app, 'a') as fh:
        for o in out:
            if o[3] == 'picked' and f'{o[0]}@{iso(o[1])}' not in seen:
                fh.write(f'{iso(now)}\t{o[0]}\t{iso(o[1])}\t{o[2]}\tpicked\t{o[4] or ""}\t{o[5]}\n')
