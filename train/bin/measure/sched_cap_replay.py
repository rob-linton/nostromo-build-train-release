#!/usr/bin/env python3
"""sched_cap_replay.py <from-UTC> [<to-UTC>] [--caps 8,12] [--waitn 10,0]: what if the scheduled rows had yielded to PR rows?

Read-only. Made 14 Dec 2026 for the XO's question after the 12Z fire (the scheduled run took 62% of worker_b's row-hours and
PR rows waited a median 66 min for a slot). It replays the hour's slot grants on worker_b under other orders and prints, for
each, the PR rows' first-ask-to-pick wait and when the scheduled run would finish.

The model (a replay, not a promise):
- Every row that asked in the window keeps its ask time (rr/slotpick-answers.log, first ask of the episode) and its real
  slot time (pick to end, ~/train-v3/state.db). A row still running at the end counts its time so far (a floor).
- The capacity at each moment is the number of rows that really held a slot then (so the load hold and every other limit
  stay as they were). A scheduled row is heavier than a PR row, so fewer of them would have let the hold allow more rows:
  the capped orders are read as conservative.
- `fifo` grants in ask order and is the check on the model: its waits should be near the real ones.
- `cap K`: as fifo, but at most K scheduled rows hold a slot at once.
- `waitN N`: a scheduled row starts only when no PR or lane row has waited over N min.
- The scheduled run's finish: rows the replay has not finished by the window end are finished at the rate it gives the
  scheduled class after the window (K slots under a cap; under fifo and waitN the share it had in the window's last 30 min).
  It is an estimate: it assumes the same mix of work after the window. The grade must be FINAL before the next fire of its
  kind (12 h for the heavy runs: `docs/STATE-2026-12-12.md`, section 6).
"""
import os, re, sqlite3, statistics, sys, time, calendar

ANS = os.environ.get('SCR_ANSWERS', '/var/tmp/example-lane/rr/slotpick-answers.log')
DB = os.environ.get('SCR_DB', os.path.expanduser('~/train-v3/state.db'))
HOLDS = re.compile(r'^(HOLD|WAIT|WAIT-UNLOCKED|HOLD-FASTPOLL):?$')
SCHED = re.compile(r'^(?:gated)?cr(?:api)?(?:sched|lint)')   # crsched*, crapisched*, crlint*, gatedcrsched* (section 6's row names)
STEP = 30
CRITP = set()   # (stem, pick) of picks the picker answered as class 1 (CRIT, NCRIT, RFIX): the order in force then


def utc(s):
    return calendar.timegm(time.strptime(s.replace('Z', ''), '%Y-%m-%dT%H:%M' + (':%S' if s.count(':') == 2 else '')))


def iso(t):
    return time.strftime('%H:%M:%SZ', time.gmtime(t))


def episodes(path, t0, t1):
    """(stem, ask, pick or None) for each ask-to-pick episode that is open at t0 or opens before t1."""
    openq, last, eps = {}, {}, []
    with open(path, errors='replace') as fh:
        for ln in fh:
            f = ln.split()
            if len(f) < 3 or not f[0].isdigit():
                continue
            t = int(f[0])
            if t < t0 - 6 * 3600 or t > t1:
                continue
            tag = f[3] if f[1].endswith('.sh') and len(f) > 3 else f[1]
            tag = re.sub(r'-[0-9a-f]{8}$', '', tag)   # the scheduled rows ask as <stem>-<sha8>; the store keeps <stem>
            openq.setdefault(tag, t); last[tag] = t
            if not HOLDS.match(f[-1]):
                if {'CRIT', 'NCRIT', 'RFIX'} & set(f):
                    CRITP.add((tag, t))
                eps.append((tag, openq.pop(tag), t))
    for tag, a in openq.items():
        if t1 - last[tag] <= 600:
            eps.append((tag, a, None))
    return eps


def slot_times(db, t0, t1, eps, host='worker_b'):
    """One entry per store row on the host that held its slot in the window or waited in it: ask (the first ask of its
    slotpick episode, else its queue time), its real start and end. Open episodes (asked, never placed) are demand with
    no slot time yet."""
    c = sqlite3.connect('file:' + db + '?mode=ro', uri=True)
    base = dict(c.execute('select pr, base from changes'))
    byst = {}
    for stem, a, p in eps:
        if p is not None:
            byst.setdefault(stem, []).append((p, a))
    out, seen = [], set()
    for stem, q, st, en in c.execute('select stem, queued_at, started_at, ended_at from rows where host = ? and started_at is not null '
                                     'and coalesce(ended_at, ?) > ? and coalesce(queued_at, started_at) < ?', (host, t1, t0, t1)):
        q = q or st
        m = [x for x in byst.get(stem, []) if abs(x[0] - q) <= 300]
        if not m:   # a caller that asked under its hint (#86447) and not its stem: match by the change number (14 Dec)
            pm = re.search(r'(\d{4,6})', stem)
            m = [x + (k,) for k in (['#' + pm.group(1)] if pm else []) for x in byst.get(k, []) if abs(x[0] - q) <= 300 and (k, x[0]) not in seen]
        a = min(m)[1] if m else q
        crit = bool(m) and ((m[0][2] if len(m[0]) > 2 else stem), min(m)[0]) in CRITP
        if m:
            seen.add((m[0][2] if len(m[0]) > 2 else stem, min(m)[0]))
        cens = en is None or en > t1
        out.append(dict(stem=stem, ask=min(a, q), st=st, end=(t1 if cens else en), cens=cens, sched=bool(SCHED.match(stem)), pr=pr_of(stem, base), crit=crit))
    for stem, a, p in eps:   # still asking at the end: demand the store has no row for yet
        if p is None and a < t1:
            out.append(dict(stem=stem, ask=a, st=None, end=None, cens=False, sched=bool(SCHED.match(stem)), pr=pr_of(stem, base)))
    return out


def pr_of(stem, base):
    m = re.search(r'(\d{4,6})', stem)
    return int(m.group(1)) if m and int(m.group(1)) in base else None


def replay(rs, t0, t1, policy, arg):
    """Grant the real capacity step by step under a policy; returns {index: replay start} and the scheduled slots in use."""
    real = [(r['st'], r['end']) for r in rs if r['st'] is not None]
    cap = lambda t: sum(1 for st, en in real if st <= t < en)
    med = {k: statistics.median([r['end'] - r['st'] for r in rs if r['st'] is not None and r['sched'] == k and not r['cens']] or [1800]) for k in (True, False)}
    dur = lambda r: (r['end'] - r['st']) if r['st'] is not None and not r['cens'] else med[r['sched']] if r['st'] is None else max(r['end'] - r['st'], med[r['sched']])
    run = {i: r['end'] for i, r in enumerate(rs) if r['st'] is not None and r['st'] < t0}   # placed before the window: kept
    grant, sched_use = {}, []
    waiting = sorted((i for i, r in enumerate(rs) if i not in run), key=lambda i: rs[i]['ask'])
    t = t0
    while t < t1:
        run = {i: e for i, e in run.items() if e > t}
        free = cap(t) - len(run)
        ready = [i for i in waiting if rs[i]['ask'] <= t and i not in grant]
        nsch = sum(1 for i in run if rs[i]['sched'])
        oldest_other = max((t - rs[i]['ask'] for i in ready if not rs[i]['sched']), default=0)
        for i in ready:
            if free <= 0:
                break
            if rs[i]['sched']:
                if policy == 'cap' and nsch >= arg:
                    continue
                if policy == 'waitN' and oldest_other > arg * 60:
                    continue
                nsch += 1
            grant[i] = t; run[i] = t + dur(rs[i]); free -= 1
        sched_use.append(sum(1 for i in run if rs[i]['sched']))
        t += STEP
    return grant, sched_use, dur


def replay_starts(rs, t0, t1, policy, arg):
    """The start-cadence model (14 Dec, second form): the window's real start instants are the supply, and a policy
    only chooses who gets each one. The picker's PACE, the load hold and every refusal stay in the real start times, so
    the order is the only thing that changes. Returns {index: replay start}, the scheduled slots in use, the duration rule."""
    _, _, dur = replay(rs, t0, t0 + STEP, 'fifo', 0)
    tokens = sorted(r['st'] for r in rs if r['st'] is not None and t0 <= r['st'] <= t1)
    run = {i: r['end'] for i, r in enumerate(rs) if r['st'] is not None and r['st'] < t0}
    grant, sched_use, last_crit = {}, [], False
    # the class-1 rows the picker really served first (the narrow order 12:03-13:01Z 14 Dec, red-fix after) keep their place
    order = sorted((i for i in range(len(rs)) if i not in run), key=lambda i: (not rs[i].get('crit'), rs[i]['ask']))
    for t in tokens:
        run = {i: e for i, e in run.items() if e > t}
        ready = [i for i in order if rs[i]['ask'] <= t and i not in grant]
        if not ready:
            continue
        nsch = sum(1 for i in run if rs[i]['sched'])
        oldest_other = max((t - rs[i]['ask'] for i in ready if not rs[i]['sched']), default=0)
        if last_crit:   # the picker's anti-starvation: after a class-1 start the next goes to the ordinary head (OCRITR)
            ready = [i for i in ready if not rs[i].get('crit')] + [i for i in ready if rs[i].get('crit')]
        for i in ready:
            if rs[i]['sched'] and ((policy == 'cap' and nsch >= arg) or (policy == 'waitN' and oldest_other > arg * 60)):
                continue
            grant[i] = t; run[i] = t + dur(rs[i]); last_crit = bool(rs[i].get('crit')); break
        sched_use.append(sum(1 for i in run if rs[i]['sched']))
    return grant, sched_use, dur


def q(v):
    v = sorted(v)
    return (statistics.median(v) / 60, v[min(len(v) - 1, int(.9 * len(v)))] / 60) if v else (0, 0)


def report(name, rs, grant, sched_use, dur, t0, t1, real=False):
    start = (lambda i: rs[i]['st']) if real else (lambda i: rs[i]['st'] if rs[i]['st'] is not None and rs[i]['st'] < t0 else grant.get(i))
    inwin = lambda i: start(i) is not None and t0 <= start(i) <= t1
    prw = [start(i) - r['ask'] for i, r in enumerate(rs) if r['pr'] and not r['sched'] and inwin(i)]
    oth = [start(i) - r['ask'] for i, r in enumerate(rs) if not r['sched'] and inwin(i)]
    left = [t1 - r['ask'] for i, r in enumerate(rs) if not r['sched'] and (start(i) is None or start(i) > t1)]
    work = 0   # scheduled row-seconds still to run at t1
    for i, r in enumerate(rs):
        if r['sched']:
            s0 = start(i)
            work += dur(r) if s0 is None or s0 > t1 else max(0, s0 + dur(r) - t1)
    tail = sched_use[-60:] if sched_use else []
    rate = (statistics.mean(tail) if tail else 0) or 1
    m, p9 = q(prw); mo, po = q(oth); lm, _ = q(left)
    print(f'{name:9s} PR rows n={len(prw):3d} median {m:5.1f} p90 {p9:5.1f} min | non-scheduled n={len(oth):3d} median {mo:5.1f} '
          f'p90 {po:5.1f} | waiting at end {len(left):3d} (median {lm:5.1f} min) | scheduled left {work/3600:5.1f} row-h on '
          f'{rate:4.1f} slots -> finish ~{iso(t1 + work / rate)}')


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if not a:
        print(__doc__); sys.exit(2)
    t0 = utc(a[0]); t1 = utc(a[1]) if len(a) > 1 else int(time.time())
    opt = lambda k, d: [int(x) for x in sys.argv[sys.argv.index(k) + 1].split(',')] if k in sys.argv else d
    rs = slot_times(DB, t0, t1, episodes(ANS, t0, t1))
    print(f'replay {iso(t0)}..{iso(t1)} on worker_b: {len(rs)} rows ({sum(r["sched"] for r in rs)} scheduled), '
          f'{sum(r["cens"] for r in rs)} still running at the end (time so far, a floor), {sum(r["st"] is None for r in rs)} still asking')
    real_use = [sum(1 for r in rs if r['sched'] and r['st'] is not None and r['st'] <= t < r['end']) for t in range(t0, t1, STEP)]
    _, _, dur = replay(rs, t0, t0 + STEP, 'fifo', 0)
    report('real', rs, {}, real_use, dur, t0, t1, real=True)
    g, u, d = replay(rs, t0, t1, 'fifo', 0); report('fifo', rs, g, u, d, t0, t1)
    print('-- the start-cadence model: the real start instants, given out in another order')
    g, u, d = replay_starts(rs, t0, t1, 'fifo', 0); report('S fifo', rs, g, u, d, t0, t1)
    for k in opt('--caps', [8, 12]):
        g, u, d = replay_starts(rs, t0, t1, 'cap', k); report(f'S cap {k}', rs, g, u, d, t0, t1)
    for n in opt('--waitn', [10, 0]):
        g, u, d = replay_starts(rs, t0, t1, 'waitN', n); report(f'S waitN {n}', rs, g, u, d, t0, t1)
    print('-- the capacity model: the real number of busy slots, given out in another order')
    for k in opt('--caps', [8, 12]):
        g, u, d = replay(rs, t0, t1, 'cap', k); report(f'cap {k}', rs, g, u, d, t0, t1)
    for n in opt('--waitn', [10, 0]):
        g, u, d = replay(rs, t0, t1, 'waitN', n); report(f'waitN {n}', rs, g, u, d, t0, t1)


if __name__ == '__main__':
    main()
