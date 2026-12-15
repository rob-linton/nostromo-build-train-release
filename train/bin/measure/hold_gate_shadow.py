#!/usr/bin/env python3
"""hold_gate_shadow.py: the observe-only trial of a processor-pressure start gate (observer YES, 16 Dec 2026).

Read-only. For every slot-picker answer in rr/slotpick-answers.log it takes the nearest worker_b sample in
~/train-v3/load-spikes.log (within --match seconds) and says what a CANDIDATE gate would have answered beside the live
hold: release when cpu pressure "some" avg60 < --psi AND load5 < --ceil (the pick charge stays in front of it, as now).
It starts nothing, holds nothing and credits nothing; it changes no file.

Per hour (UTC) it prints:
  holds        live HOLD answers;
  would-go     of those, ones the candidate would have released;
  held-min     waiter-minutes spent under a live HOLD while pressure < --psi (each waiter counted once per minute:
               the figure for the Captain's comparison, "minutes of waiting under a hold while pressure was low");
  picks-low    live picks made with pressure < --psi and load5 over --base (the rows a hold above --base let in at low
               pressure), and the cpu pressure 5 and 10 min after each, with the rows' end codes from state.db.

Usage: hold_gate_shadow.py [--from 2026-12-15T21:30Z] [--to ...] [--psi 5] [--ceil 75] [--base 56]
"""
import argparse, bisect, calendar, collections, os, re, sqlite3, sys, time

RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))


def ts(s):
    return calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%MZ'))


def samples(path):
    """Pure-ish. load-spikes.log -> sorted [(t, load5, cpu_avg60)] for worker_b."""
    out = []
    for ln in open(path, errors='replace'):
        f = ln.split()
        if len(f) < 9 or f[1] != 'worker_b' or f[2] != 'LOAD' or f[6] != 'PSI':
            continue
        try:
            out.append((calendar.timegm(time.strptime(f[0], '%Y-%m-%dT%H:%M:%SZ')), float(f[4]), float(f[8])))
        except ValueError:
            continue
    out.sort()
    return out


def answers(path, lo, hi):
    """rr/slotpick-answers.log -> [(t, hint_first_word, answer)] in [lo, hi]."""
    out = []
    for ln in open(path, errors='replace'):
        f = ln.split()
        if len(f) < 3 or not f[0].isdigit():
            continue
        t = int(f[0])
        if lo <= t <= hi:
            out.append((t, f[1], f[-1]))
    return out


def near(S, T, t, match):
    i = bisect.bisect_left(T, t)
    best = None
    for j in (i - 1, i):
        if 0 <= j < len(S) and abs(S[j][0] - t) <= match and (best is None or abs(S[j][0] - t) < abs(best[0] - t)):
            best = S[j]
    return best


def judge(A, S, psi, ceil, base, match=60):
    """Pure. Answers and samples -> {hour: counters}, and the low-pressure picks [(t, hint, load5, psi)]."""
    T = [s[0] for s in S]
    hours = collections.defaultdict(lambda: {'holds': 0, 'would-go': 0, 'held-min': set(), 'picks-low': 0})
    low_picks = []
    for t, hint, ans in A:
        s = near(S, T, t, match)
        if s is None:
            continue
        h = hours[time.strftime('%m-%dT%HZ', time.gmtime(t))]
        low = s[2] < psi
        if ans == 'HOLD:':
            h['holds'] += 1
            if low and s[1] < ceil:
                h['would-go'] += 1
            if low:
                h['held-min'].add((hint, t // 60))
        elif re.fullmatch(r'[0-9a-z]{1,2}', ans) and low and s[1] > base:
            h['picks-low'] += 1
            low_picks.append((t, hint, s[1], s[2]))
    return hours, low_picks


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='lo', default=None)
    ap.add_argument('--to', dest='hi', default=None)
    ap.add_argument('--psi', type=float, default=5.0)
    ap.add_argument('--ceil', type=float, default=75.0)
    ap.add_argument('--base', type=float, default=56.0)
    a = ap.parse_args(argv)
    now = time.time()
    lo = ts(a.lo) if a.lo else now - 86400
    hi = ts(a.hi) if a.hi else now
    S = samples(os.path.join(STATE, 'load-spikes.log'))
    A = answers(os.path.join(RR, 'slotpick-answers.log'), lo, hi)
    hours, low_picks = judge(A, S, a.psi, a.ceil, a.base)
    print(f"HOLD-GATE SHADOW {time.strftime('%FT%H:%MZ', time.gmtime(lo))} .. {time.strftime('%FT%H:%MZ', time.gmtime(hi))}"
          f": candidate = cpu avg60 < {a.psi} and load5 < {a.ceil}; observe only")
    tot = collections.Counter()
    for k in sorted(hours):
        h = hours[k]
        tot.update({'holds': h['holds'], 'would-go': h['would-go'], 'held-min': len(h['held-min']), 'picks-low': h['picks-low']})
        print(f"  {k}: holds {h['holds']:5d}  would-go {h['would-go']:5d}  held-min(pressure<{a.psi}) {len(h['held-min']):5d}"
              f"  picks at load5>{a.base} and pressure<{a.psi} {h['picks-low']:3d}")
    print(f"  TOTAL: holds {tot['holds']}, would-go {tot['would-go']}, waiter-minutes under a hold at low pressure {tot['held-min']},"
          f" picks above {a.base} at low pressure {tot['picks-low']}")
    if low_picks:
        T = [s[0] for s in S]
        try:
            c = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True, timeout=5)
        except sqlite3.Error:
            c = None
        print("  what followed each pick above the base at low pressure (pressure +5 and +10 min; the row's end):")
        for t, hint, l5, p in low_picks[:40]:
            after = [near(S, T, t + d, 90) for d in (300, 600)]
            row = None
            if c is not None:
                row = c.execute("select tag, state, rc, steps from rows where tag like ? and started_at between ? and ? order by started_at limit 1",
                                (hint + '%', t - 30, t + 600)).fetchone()
            red = ''
            if row and row[3]:
                red = ' red: ' + ','.join(s[1] for s in __import__('json').loads(row[3]) if s[0] not in (0, None))[:120]
            print(f"    {time.strftime('%H:%M:%SZ', time.gmtime(t))} {hint} load5 {l5:.1f} psi {p:.2f} -> "
                  + ' '.join('%.2f' % x[2] if x else '?' for x in after)
                  + (f"; {row[0]} {row[1]} rc={row[2]}{red}" if row else "; row not found"))
    return 0


if __name__ == '__main__':
    sys.exit(main())
