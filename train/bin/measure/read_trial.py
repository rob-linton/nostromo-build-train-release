#!/usr/bin/env python3
"""read_trial.py <from> <to> [<from> <to> ...]: the before-and-after table for the lean host read (docs/HOST-READ.md), one
column per window. Times are UTC HH:MM or HH:MM:SS today, or epochs. Read-only.
From the engine's decision log (~/train-v3/sched-decisions.jsonl): decisions and starts per minute, decision time (median,
90th percentile, worst), how many decisions used the lean read, holds by kind. From the load sampler's log
(~/train-v3/load-spikes.log, one sample a host every 30 s): per host the 1-minute and 5-minute load (mean, highest), CPU
pressure over 60 s (median, highest), samples over 96, and the picker's own host-read processes seen at a sample (ls,
ssh sessions: mean, most)."""
import calendar
import collections
import json
import os
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import load_spikes  # noqa: E402

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))


def when(s):
    if s.isdigit() and len(s) >= 9:
        return int(s)
    p = [int(x) for x in s.split(':')]
    d = time.gmtime()
    return calendar.timegm((d.tm_year, d.tm_mon, d.tm_mday, p[0], p[1], p[2] if len(p) > 2 else 0))


def med(v):
    return sorted(v)[len(v) // 2] if v else None


def window(decs, samples, a, b):
    """Pure. -> [(label, value text)] for one window."""
    d = [r for r in decs if a <= r.get('t', 0) < b]
    mins = max(1e-9, (b - a) / 60.0)
    ms = sorted(r.get('ms') or 0 for r in d)
    picks = [r for r in d if r.get('rc') == 0]
    kinds = collections.Counter()
    for r in d:
        if r.get('rc') == 4:
            s = r.get('reason') or ''
            kinds['WAIT' if s.startswith('WAIT') else ':'.join(s.split(':')[:2])[:18]] += 1
    out = [('minutes', '%.1f' % mins), ('decisions', '%d (%.0f a minute)' % (len(d), len(d) / mins)),
           ('starts', '%d (%.2f a minute)' % (len(picks), len(picks) / mins)),
           ('decision time, s: median / 90th / worst', '%s / %s / %s' % (('%.1f' % (med(ms) / 1000.0)) if ms else '-', ('%.1f' % (ms[int(len(ms) * 0.9)] / 1000.0)) if ms else '-', ('%.1f' % (ms[-1] / 1000.0)) if ms else '-')),
           ('decisions on the lean read', '%d of %d' % (sum(1 for r in d if r.get('read') == 'lean'), len(d))),
           ('holds by kind', ', '.join('%s %d' % kv for kv in kinds.most_common(4)) or '-')]
    for host in ('worker_a', 'worker_b'):
        s = [x for x in samples if x['host'] == host and a <= x['t'] < b]
        if not s:
            out.append((host, 'no sample'))
            continue
        ps = [x['psi60'] for x in s if x['psi60'] is not None]
        out += [('%s samples (over 96)' % host, '%d (%d)' % (len(s), sum(1 for x in s if x['l1'] > 96))),
                ('%s 1-minute load: mean / highest' % host, '%.1f / %.1f' % (sum(x['l1'] for x in s) / len(s), max(x['l1'] for x in s))),
                ('%s 5-minute load: mean / highest' % host, '%.1f / %.1f' % (sum(x['l5'] for x in s) / len(s), max(x['l5'] for x in s))),
                ('%s CPU pressure %%: median / highest' % host, ('%.1f / %.1f' % (med(ps), max(ps))) if ps else '-'),
                ('%s ls processes at a sample: mean / most' % host, '%.1f / %d' % (sum(x['ls'] for x in s) / len(s), max(x['ls'] for x in s))),
                ('%s ssh sessions at a sample: mean / most' % host, '%.1f / %d' % (sum(x['ssh'] for x in s) / len(s), max(x['ssh'] for x in s)))]
    return out


def main():
    a = sys.argv[1:]
    if len(a) < 2 or len(a) % 2:
        print(__doc__)
        return 2
    wins = [(when(a[i]), when(a[i + 1])) for i in range(0, len(a), 2)]
    lo = min(w[0] for w in wins)
    decs = []
    for l in open(os.path.join(STATE, 'sched-decisions.jsonl'), errors='replace'):
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if r.get('t', 0) >= lo:
            decs.append(r)
    try:
        samples = load_spikes.parse(open(os.path.join(STATE, 'load-spikes.log'), errors='replace').read())
    except OSError:
        samples = []
    cols = [window(decs, samples, x, y) for x, y in wins]
    f = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))
    print('%-46s %s' % ('', '   '.join('%-34s' % ('%s to %s' % (f(x), f(y))) for x, y in wins)))
    for i, (label, _) in enumerate(cols[0]):
        print('%-46s %s' % (label, '   '.join('%-34s' % c[i][1] for c in cols)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
