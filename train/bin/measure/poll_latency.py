#!/usr/bin/env python3
"""poll_latency.py <from UTC> <to UTC> [--answers PATH] [--db PATH] [--host worker_b]: read-only. Between one row start and
the next: had a row that was ALLOWED to start asked yet, or was it asking and being REFUSED (pace, start gap, load hold)?

Source (14 Dec 2026, the optimiser; the observer asked for it after this tool printed "0 starts" for an hour with 81): the live
bash picker writes one line per answer to rr/slotpick-answers.log, "<epoch> <hint> <word>" or "<epoch> <hint> CRIT <slot>":
  a slot letter            a start (a pick)
  HOLD:                    the caller was allowed to start (at the head, within the caps) but pace, the start gap or the
                           load hold refused it: a REFUSAL
  WAIT:                    near the head but not its turn (the gate's own answer)
  WAIT-UNLOCKED:           the herd cut: far from the head, told to wait without the lock. ORDERING, not a limit
  WARN:, PAUSED, NONE      counted, not interpreted
The engine's decision log (~/train-v3/sched-decisions.jsonl) has had no lines since 9 Dec; it is read only with --engine.
The store's rows.started_at (host worker_b) is printed beside the picks as a cross-check: a pick that never became a row
start, or a row started without a pick (hand launches), shows as a difference.

For each gap between consecutive picks: "nobody allowed had asked" is the time from the previous pick to the first HOLD
answer in the gap (or the whole gap when none came); "refused" is the time from that first HOLD to the pick."""
import argparse, calendar, collections, json, os, sqlite3, statistics, sys, time

ts = lambda s: calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))
HERE = os.path.dirname(os.path.abspath(__file__))


def read_answers(path, t0, t1):
    """[(epoch, hint, word, crit)] in [t0, t1); word is the slot for a pick."""
    out = []
    with open(path, 'rb') as fh:
        fh.seek(0, 2); start = max(0, fh.tell() - 200 * 1024 * 1024); fh.seek(start)
        if start: fh.readline()
        for raw in fh:
            p = raw.decode('utf-8', 'replace').split()
            if len(p) < 3 or not p[0].isdigit(): continue
            t = int(p[0])
            if not (t0 <= t < t1): continue
            # the hint may hold spaces ("l1stkint #86447"): the answer is the LAST field, "CRIT" the one before a pick's slot
            crit = len(p) >= 4 and p[-2] == 'CRIT'
            out.append((t, ' '.join(p[1:-2] if crit else p[1:-1]), p[-1], crit))
    return out


def is_pick(word):
    return not word.endswith(':') and word not in ('PAUSED', 'NONE')


def analyse(ans):
    picks = [a for a in ans if is_pick(a[2])]
    words = collections.Counter('PICK' if is_pick(a[2]) else a[2] for a in ans)
    idle = refused = 0.0; n_first = n_ref = 0; gaps = []
    for a, b in zip(picks, picks[1:]):
        gap = b[0] - a[0]; gaps.append(gap)
        holds = [x for x in ans if a[0] < x[0] <= b[0] and x[2] == 'HOLD:']
        if holds:
            first = holds[0][0] - a[0]; idle += first; refused += gap - first; n_ref += 1
        else:
            idle += gap; n_first += 1
    return {'picks': picks, 'words': words, 'idle': idle, 'refused': refused, 'n_first': n_first, 'n_ref': n_ref,
            'gaps': gaps, 'crit': sum(1 for p in picks if p[3])}


def store_starts(db, host, t0, t1):
    try:
        c = sqlite3.connect('file:%s?mode=ro' % db, uri=True)
        return [t for (t,) in c.execute('select started_at from rows where host=? and started_at>=? and started_at<?', (host, t0, t1))]
    except sqlite3.Error:
        return None


def q(v, f):
    v = sorted(v); return v[min(len(v) - 1, int(f * len(v)))] if v else 0


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('t0'); ap.add_argument('t1')
    ap.add_argument('--answers', default=os.environ.get('SLOTPICK_ANSWERS_LOG', '/var/tmp/example-lane/rr/slotpick-answers.log'))
    ap.add_argument('--db', default=os.path.expanduser('~/train-v3/state.db'))
    ap.add_argument('--host', default='worker_b')
    a = ap.parse_args(argv)
    t0, t1 = ts(a.t0), ts(a.t1); span = (t1 - t0) / 60.0
    r = analyse(read_answers(a.answers, t0, t1))
    n = len(r['picks']); tot = r['idle'] + r['refused']
    print('%s to %s: %d picks in %.0f min = %.2f a minute (%d of them CRIT); answers %s' % (
        a.t0[11:], a.t1[11:], n, span, n / span if span else 0, r['crit'], dict(r['words'].most_common())))
    ss = store_starts(a.db, a.host, t0, t1)
    if ss is not None:
        print('  cross-check: %d row starts on %s in the store (picks minus starts: %+d)' % (len(ss), a.host, n - len(ss)))
    if r['gaps']:
        g = r['gaps']
        print('  time between picks: median %.0f s, p25 %.0f, p75 %.0f, p90 %.0f' % (statistics.median(g), q(g, .25), q(g, .75), q(g, .9)))
    print('  gaps where the next pick came with no HOLD before it: %d; gaps with a HOLD (an allowed row refused) first: %d' % (r['n_first'], r['n_ref']))
    print('  time between picks: %.0f%% before any allowed row had asked, %.0f%% refusals and re-asks (HOLD: pace, start gap, load hold)' % (
        100 * r['idle'] / max(1, tot), 100 * r['refused'] / max(1, tot)))
    if n == 0:
        print('  NO PICKS in the window: check the answers log path (%s) before reading anything into this' % a.answers)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
