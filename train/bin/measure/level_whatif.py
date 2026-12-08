#!/usr/bin/env python3
"""level_whatif.py <from UTC YYYY-MM-DDTHH:MM:SS> [<to>] [--at 60,70]: what the picker's refusals would have been had the
long start gap (120 s) begun at a higher 5-minute load than the built 48 (SLOTPICK_GAP_FLOOR_LOAD). READ-ONLY on the
engine's decision log. REPLAYED and ONE-STEP: each refusal is judged against what really happened; a start that would have
been made is not carried forward, so its own load, its reservation and the short gap after it are missing. It measures
how much of the refusing time the long gap alone accounts for at each level. It cannot say what load the hosts would
then settle at, which is what decides the real rate; only a measured step can.

For each pacing refusal and each host named in it: the host would have been open at level X when its refusal names the
120 s gap and nothing else (no points over the hold), its 5-minute load is under X, and its last start was 20 s or more
before (the short gap that applies under the level). Seconds are joined into stretches up to 6 s apart; "starts" counts
one for a stretch plus one for every further 20 s of it, an upper bound."""
import calendar, collections, json, os, re, sys, time

P = os.path.expanduser('~/train-v3/sched-decisions.jsonl')
HOST = re.compile(r'(interim\d)\(((?:[^()]|\([^()]*\))*)\)')


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    ep = lambda s: calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%S'))
    t0 = ep(a[0]); t1 = ep(a[1]) if len(a) > 1 else int(time.time())
    levels = [float(x) for x in (sys.argv[sys.argv.index('--at') + 1] if '--at' in sys.argv else '60,70').split(',')]
    rows = []
    with open(P, 'rb') as fh:
        fh.seek(0, 2); fh.seek(max(0, fh.tell() - (900 << 20))); fh.readline()
        for l in fh:
            try: r = json.loads(l)
            except ValueError: continue
            if t0 <= r.get('t', 0) <= t1: rows.append(r)
    T = rows[-1]['t'] - rows[0]['t']; st = [r for r in rows if r.get('rc') == 0]
    pace = [r for r in rows if (r.get('reason') or '').startswith('HOLD: PACE')]
    print('WINDOW %s to %s UTC (%.1f h): %d starts = %.0f an hour; %d pacing refusals in %d distinct seconds (%.0f%% of the window)'
          % (time.strftime('%d %H:%M', time.gmtime(rows[0]['t'])), time.strftime('%d %H:%M', time.gmtime(rows[-1]['t'])), T / 3600.0, len(st), len(st) * 3600.0 / T, len(pace), len({r['t'] for r in pace}), 100.0 * len({r['t'] for r in pace}) / T))
    last = {}; opened = {x: set() for x in levels}; why = collections.Counter(); i = 0
    ev = sorted([(r['t'], 0, r) for r in st] + [(r['t'], 1, r) for r in pace], key=lambda e: (e[0], e[1]))
    for t, k, r in ev:
        if k == 0:
            last[r.get('host')] = t; continue
        for h, w in HOST.findall(r.get('reason') or ''):
            l5 = (r.get('loads') or {}).get(h)
            gap120 = 'in the last 120s' in w; charge = 'over hold' in w
            why['gap alone' if gap120 and not charge else 'gap and points' if gap120 else 'points or the short gap'] += 1
            if not gap120 or charge or l5 is None or t - last.get(h, 0) < 20:
                continue
            for x in levels:
                if l5 < x: opened[x].add(t)
    tot = sum(why.values())
    print('host-refusals by cause: %s' % '; '.join('%s %d (%.0f%%)' % (k, n, 100.0 * n / tot) for k, n in why.most_common()))
    for x in levels:
        s = sorted(opened[x]); runs = []
        for v in s:
            if runs and v - runs[-1][1] <= 6: runs[-1][1] = v
            else: runs.append([v, v])
        d = [b - a_ + 1 for a_, b in runs]
        print('long gap from %.0f instead of 48 (replayed, one-step): a host would have been open in %d of the refusing seconds (%.0f%% of the window), in %d stretches (median %d s); starts across them, upper bound: %d (%.0f an hour on top of %.0f)'
              % (x, len(s), 100.0 * len(s) / T, len(d), sorted(d)[len(d) // 2] if d else 0, sum(1 + v // 20 for v in d), sum(1 + v // 20 for v in d) * 3600.0 / T, len(st) * 3600.0 / T))
    l5 = collections.defaultdict(list)
    for r in rows:
        for h, v in (r.get('loads') or {}).items(): l5[h].append(v)
    for h in sorted(l5):
        v = sorted(l5[h]); n = len(v)
        print('%s 5-minute load at the decisions: mean %.1f, median %.1f; share under 48: %.0f%%, 48 to 60: %.0f%%, 60 to 70: %.0f%%, 70 and over: %.0f%%'
              % (h, sum(v) / n, v[n // 2], 100.0 * sum(1 for q in v if q < 48) / n, 100.0 * sum(1 for q in v if 48 <= q < 60) / n, 100.0 * sum(1 for q in v if 60 <= q < 70) / n, 100.0 * sum(1 for q in v if q >= 70) / n))


if __name__ == '__main__':
    main()
