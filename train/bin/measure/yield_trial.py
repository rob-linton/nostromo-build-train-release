#!/usr/bin/env python3
"""yield_trial.py <from> <to> [<from> <to> ...]: the before-and-after table for retiring the launchers' yield
(docs/HEAD-RULE.md, last section), one column per window. Times are UTC HH:MM[:SS] today, or epochs. Read-only, from the
engine's decision log (~/train-v3/sched-decisions.jsonl).
Per window: decisions and starts a minute; starts by kind (cover row, lane or gated row, full-suite row, union);
starts inside the first 120 s of each 300 s by the clock (the governor's cover window) and outside it; a launcher's
answers more than 120 s apart (it was pruned from the waiter list and re-entered as new) and how many launchers that
happened to; the longest and median stretch of WAIT answers before a start (pacing clear, the head not asking); for
rows that STARTED in the window, the wait from the row's first ask to its start, by kind and class; cover and other
launchers still asking at the end of the window, with the longest time since first ask."""
import calendar
import collections
import json
import os
import re
import sys
import time

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))


def when(s):
    if s.isdigit() and len(s) >= 9:
        return int(s)
    p = [int(x) for x in s.split(':')]
    d = time.gmtime()
    return calendar.timegm((d.tm_year, d.tm_mon, d.tm_mday, p[0], p[1], p[2] if len(p) > 2 else 0))


def fam(h):
    if h.startswith('queue-X-l9union'):
        return 'union'
    if re.search(r'check-tests-lane|(^| )l[0-9][a-z]*tl[0-9]', h):
        return 'full-suite'
    if h.startswith('queue-X-gaterow'):
        return 'cover'
    return 'lane or gated'


def kind(r):
    s = r.get('reason') or ''
    return 'pick' if r.get('rc') == 0 else 'WAIT' if s.startswith('WAIT') else 'PACE' if s.startswith('HOLD: PACE') else 'TLCAP' if 'TL-CAP' in s else 'other'


def med(v):
    return sorted(v)[len(v) // 2] if v else None


def window(rows, first_ask, a, b):
    """Pure. rows: every decision (time order); first_ask: {hint: time of its first decision in the log}."""
    w = [r for r in rows if a <= r.get('t', 0) < b]
    mins = max(1e-9, (b - a) / 60.0)
    picks = [r for r in w if r.get('rc') == 0]
    inw = lambda r: (r['t'] % 300) < 120
    by = collections.Counter(fam(r.get('hint') or '') for r in picks)
    callers = collections.defaultdict(list)
    for r in w:
        callers[r.get('hint') or ''].append(r['t'])
    gaps = [(h, y - x) for h, ts in callers.items() for x, y in zip(ts, ts[1:]) if y - x > 120]
    waits = []
    for p in picks:
        first = None
        for r in reversed([x for x in w if x['t'] <= p['t']]):
            k = kind(r)
            if k in ('PACE', 'pick') and r is not p:
                break
            if k == 'WAIT':
                first = r['t']
        if first:
            waits.append(p['t'] - first)
    started = collections.defaultdict(list)
    for p in picks:
        h = p.get('hint') or ''
        started[(fam(h), str(p.get('class')))].append(p['t'] - first_ask.get(h, p['t']))
    still = collections.defaultdict(list)
    done = {p.get('hint') or '' for p in picks}
    for h, ts in callers.items():
        if h not in done and ts[-1] >= b - 180:
            still[fam(h)].append(b - first_ask.get(h, ts[0]))
    out = [('minutes', '%.1f' % mins), ('decisions a minute', '%.0f' % (len(w) / mins)),
           ('starts', '%d (%.2f a minute)' % (len(picks), len(picks) / mins)),
           ('starts by kind', ', '.join('%s %d' % kv for kv in sorted(by.items())) or '-'),
           ('starts in the first 120 s of each 300 s', '%d (cover %d)' % (sum(1 for r in picks if inw(r)), sum(1 for r in picks if inw(r) and fam(r.get('hint') or '') == 'cover'))),
           ('starts in the other 180 s', '%d (cover %d)' % (sum(1 for r in picks if not inw(r)), sum(1 for r in picks if not inw(r) and fam(r.get('hint') or '') == 'cover'))),
           ('answers over 120 s apart (pruned, re-entered)', '%d, by %d launchers' % (len(gaps), len({g[0] for g in gaps}))),
           ('WAIT stretch before a start, s: median / longest', '%s / %s (n %d)' % (med(waits), max(waits) if waits else None, len(waits)))]
    for (f, c), v in sorted(started.items()):
        out.append(('started: %s class %s, first ask to start, min' % (f, c), 'n %d, median %.0f, longest %.0f' % (len(v), med(v) / 60.0, max(v) / 60.0)))
    for f in ('cover', 'lane or gated', 'full-suite'):
        v = still.get(f, [])
        out.append(('still asking at the end: %s' % f, ('%d, longest %.0f min since first ask' % (len(v), max(v) / 60.0)) if v else '0'))
    return out


def governor_today(text, day_start):
    """Pure. rr/yield-governor.log carries a time of day and no date, oldest first. -> [(epoch, text)] for the lines of
    the day that starts at day_start: read from the end while the time of day does not go up (the previous day's lines
    come before a jump back up)."""
    out, last = [], None
    for ln in reversed([l for l in text.split('\n') if l.strip()]):
        m = re.match(r'([0-9]{2}):([0-9]{2}):([0-9]{2})Z (.*)', ln)
        if not m:
            continue
        s = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        if last is not None and s > last:
            break
        last = s
        out.append((day_start + s, m.group(4)))
    return out[::-1]


def cover_state(gov, samples, a, b):
    """Pure. What the cover queue was through a window (the XO's and observer's request, 7 Dec: a window with no cover
    waiting has no silent blocks, so each window says which kind it was). gov: governor lines [(epoch, text)]; samples:
    [(epoch, wait files, paused files)] from the ten-second sampler (~/train-v3/cover-queue.log; it began 7 Dec 2026 09:53Z)."""
    g = [(t, x) for t, x in gov if a <= t < b]
    opened = [(t, int(m.group(1))) for t, x in g for m in [re.match(r'COVER resumed ([0-9]+)', x)] if m]
    with_cover = [o for o in opened if o[1] > 0]
    s = [x for x in samples if a <= x[0] < b]
    f = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))
    out = [('governor: cover windows opened, with a cover waiting', '%d, %d (%s)' % (len(opened), len(with_cover), ' '.join('%s:%d' % (f(t), n) for t, n in opened) or '-')),
           ('governor settings seen in the window', '; '.join(sorted({x for t, x in g if x.startswith('START')})) or 'no restart in the window')]
    if s:
        anyc = sum(1 for x in s if x[1] + x[2] > 0)
        out.append(('cover-wait files (launchers yield while one exists)', 'present in %d of %d ten-second samples; most %d' % (sum(1 for x in s if x[1] > 0), len(s), max(x[1] for x in s))))
        out.append(('covers waiting (wait or paused files)', 'in %d of %d samples; most %d' % (anyc, len(s), max(x[1] + x[2] for x in s))))
    else:
        first = min((x[0] for x in samples), default=None)
        out.append(('cover-wait files (launchers yield while one exists)', 'no ten-second samples for this window (the sampler\'s first sample: %s)' % (time.strftime('%d %b %H:%M:%SZ', time.gmtime(first)) if first else 'none yet')))
    kind = 'covers waiting, the yield active' if with_cover else ('a cover waited at some point, no cover window opened on it' if s and any(x[1] + x[2] > 0 for x in s) else 'NO cover waiting: no yield in this window')
    out.append(('KIND OF WINDOW', kind))
    return out


def main():
    a = sys.argv[1:]
    if len(a) < 2 or len(a) % 2:
        print(__doc__)
        return 2
    wins = [(when(a[i]), when(a[i + 1])) for i in range(0, len(a), 2)]
    rows, first_ask = [], {}
    for l in open(os.path.join(STATE, 'sched-decisions.jsonl'), errors='replace'):
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if 't' not in r:
            continue
        first_ask.setdefault(r.get('hint') or '', r['t'])
        rows.append(r)
    f = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))
    d = time.gmtime(wins[0][0])
    day0 = calendar.timegm((d.tm_year, d.tm_mon, d.tm_mday, 0, 0, 0))
    try:
        gov = governor_today(open(os.environ.get('YIELD_GOVERNOR_LOG', '/var/tmp/example-lane/rr/yield-governor.log'), errors='replace').read(), day0)
    except OSError:
        gov = []
    samples = []
    try:
        for l in open(os.path.join(STATE, 'cover-queue.log'), errors='replace'):
            m = re.match(r'(\S+Z) wait=([0-9]+) paused=([0-9]+)', l)
            if m:
                samples.append((calendar.timegm(time.strptime(m.group(1), '%Y-%m-%dT%H:%M:%SZ')), int(m.group(2)), int(m.group(3))))
    except OSError:
        pass
    cols = [dict(cover_state(gov, samples, x, y) + window(rows, first_ask, x, y)) for x, y in wins]
    labels = []
    for c in cols:
        for k in c:
            if k not in labels:
                labels.append(k)
    print('%-58s %s' % ('', '   '.join('%-34s' % ('%s to %s' % (f(x), f(y))) for x, y in wins)))
    for k in labels:
        print('%-58s %s' % (k, '   '.join('%-34s' % c.get(k, '-') for c in cols)))
    print('(a row\'s "first ask" is its first line in the engine\'s decision log, which begins 06:32Z on 7 Dec; a launcher pruned and re-entered keeps the same hint, so its wait here is from its first ask, not from its last re-entry)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
