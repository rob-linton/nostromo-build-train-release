#!/usr/bin/env python3
"""charge_whatif.py <from> <to> [charge file]: what the points reserved for recent starts would have been in a window
under a charge-by-kind file, against the flat charge that applied. Times are UTC HH:MM[:SS] today or epochs. Read-only:
the engine's decision log (its start lines carry the launch's hint; its pacing refusals carry each host's 5-minute load).
For every pacing refusal ("HOLD: PACE") in the window it recomputes, per host, the points reserved by the starts of the
last 300 s (SLOTPICK_CHARGE_S) at the file's charges (first matching line wins; no match = the flat 10), keeps the
start-gap part of the refusal exactly as it was, and asks whether the host would still be over the hold.
One-step figures: each refusal is judged against what really happened; a start that would have been made is not carried
forward (its own reservation and its real load are not added), so "would not have been refused" is an upper bound."""
import calendar
import collections
import json
import os
import re
import sys
import time

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
HOSTS = ('worker_a', 'worker_b')


def when(s):
    if s.isdigit() and len(s) >= 9:
        return int(s)
    p = [int(x) for x in s.split(':')]
    d = time.gmtime()
    return calendar.timegm((d.tm_year, d.tm_mon, d.tm_mday, p[0], p[1], p[2] if len(p) > 2 else 0))


def _engine():
    """The engine's own matching code (train/sched/pick.py), so this what-if cannot drift from the rule it measures."""
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location('v3pick', os.path.join(here, '..', '..', 'sched', 'pick.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def rules(text):
    """-> [(charge, awk regex text)] read the way the engine reads a charge-by-kind file (pick.py, 'bash:237-248')."""
    e = _engine()
    out = []
    for line in e.terminated_lines(text):
        kc, kre = e.read_fields(line, 2)
        m = re.search(r'[ \t\n\r\f\v]#', kre)
        if m:
            kre = kre[:m.start()]
        kre = kre.rstrip(e._AWK_WS)
        if kc == '' or kc.startswith('#') or kc == 'revert-over':
            continue
        if e.is_decimal(kc) and kre:
            out.append((float(kc), kre))
    return out


def charge(hint, kind, rs, flat=10.0):
    """The charge the engine would give a launch: its subject line is ' <hint> kind:<kind> ' and the first match wins."""
    e = _engine_cached()
    subject = ' %s %s ' % (hint or '', ('kind:' + kind) if kind else '')
    for c, rx in rs:
        if e.ere_search(rx, subject):
            return c
    return flat


_E = []


def _engine_cached():
    if not _E:
        _E.append(_engine())
    return _E[0]


def host_part(pace, h):
    i = pace.find(h + '(')
    if i < 0:
        return None
    j = pace.find(' interim', i + 1)
    return pace[i:j if j > 0 else len(pace)]


def main():
    a = sys.argv[1:]
    t0, t1 = when(a[0]), when(a[1])
    path = a[2] if len(a) > 2 else sorted(x for x in os.listdir(RR) if x.startswith('PICK-CHARGE-BY-KIND.reverted-'))[-1]
    path = path if os.path.isabs(path) else os.path.join(RR, path)
    rs = rules(open(path, errors='replace').read())
    hold = 90.0
    try:
        hold = float(open(os.path.join(RR, 'LOAD-HOLD')).read().split()[0])
    except (OSError, ValueError, IndexError):
        pass
    starts = collections.defaultdict(list)          # host -> [(t, charge by kind, hint)]
    holds = []
    for l in open(os.path.join(STATE, 'sched-decisions.jsonl'), errors='replace'):
        try:
            r = json.loads(l)
        except ValueError:
            continue
        t = r.get('t', 0)
        if t < t0 - 300 or t >= t1:
            continue
        if r.get('rc') == 0 and r.get('host'):
            starts[r['host']].append((t, charge(r.get('hint'), r.get('kind'), rs), r.get('hint') or ''))
        elif t >= t0 and (r.get('reason') or '').startswith('HOLD: PACE'):
            holds.append(r)
    kinds = collections.Counter()
    for h in HOSTS:
        for t, c, hint in starts[h]:
            if t >= t0:
                kinds[c] += 1
    res = {h: {'flat': [], 'kind': [], 'load': []} for h in HOSTS}
    still = collections.Counter()
    free_secs, hold_secs = set(), set()
    for r in holds:
        t = r['t']
        hold_secs.add(t)
        anyfree = False
        for h in HOSTS:
            s = host_part(r.get('pace') or '', h)
            if s is None:
                continue
            l5 = (r.get('loads') or {}).get(h)
            if l5 is None:
                continue
            gap = 'start(s) in the last' in s
            flat = (r.get('charged') or {}).get(h, 0.0)
            kind = sum(c for (ts, c, _) in starts[h] if t - 300 < ts <= t)
            res[h]['flat'].append(flat)
            res[h]['kind'].append(kind)
            res[h]['load'].append(l5)
            over = l5 + kind > hold
            still[(h, 'gap' if gap else '', 'over the hold' if over else '')] += 1
            if not gap and not over:
                anyfree = True
        if anyfree:
            free_secs.add(t)
    f = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))
    med = lambda x: sorted(x)[len(x) // 2] if x else 0.0
    print('charge what-if, %s to %s, file %s (%d lines of charges), load hold %.0f' % (f(t0), f(t1), os.path.basename(path), len(rs), hold))
    print('starts in the window by the charge the file gives them: %s (flat charge is 10 for all)' % ', '.join('%d at %g' % (n, c) for c, n in sorted(kinds.items())))
    print('pacing refusals: %d, in %d distinct seconds' % (len(holds), len(hold_secs)))
    for h in HOSTS:
        x = res[h]
        if not x['load']:
            continue
        print('  %s: 5-minute load median %.1f; points reserved: flat median %.0f (highest %.0f), by kind median %.0f (highest %.0f)' % (
            h, med(x['load']), med(x['flat']), max(x['flat']), med(x['kind']), max(x['kind'])))
        tot = sum(v for k, v in still.items() if k[0] == h)
        for k, v in sorted(still.items(), key=lambda kv: -kv[1]):
            if k[0] == h:
                print('      %5d (%2d%%)  %s' % (v, 100 * v / tot, ' + '.join(p for p in k[1:] if p) or 'would NOT be refused'))
    print('seconds in which some host would not have been refused: %d of the %d refusing seconds (one-step, an upper bound)' % (len(free_secs), len(hold_secs)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
