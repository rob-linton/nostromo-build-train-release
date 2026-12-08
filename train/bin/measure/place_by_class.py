#!/usr/bin/env python3
"""place_by_class.py [since UTC, e.g. 2026-12-08T02:38:30Z] [target]: the load-aware host choice (rr/SCHED-V3-PLACE,
in observe) against what the picker really did, BY CLASS. Read-only: the engine's decision log and its own
place_would() function. For the observer's question of 8 Dec 2026: which starts the rule would have left alone, moved
to the other host, or HELD, by class; what a hold would have cost; what the rule would have started sooner.

Two things the first cut got wrong and this one separates (8 Dec):
 - a call offers the rule only the hosts on which THAT caller has a slot on offer. About a third of starts offer one
   host (the launcher named slots on one host, or the other host's slots were excluded for it). There the rule can only
   start or hold; it cannot move. Holds are therefore split: "one host on offer" and "both on offer".
 - "the rule would have started it sooner" is counted only for a row that was the HEAD of the queue when the picker's
   120 s gap held it. A pacing hold is also answered to rows behind the head; the rule would not start those.

One-step comparison, as `v3ctl.py place`: each call is judged against what really happened before it. Only calls that
could have started a row count (a pick, or a hold answered to the head of the queue). The cost of a hold is estimated
as the time to the next such call, by any row, at which the rule would have allowed a start."""
import bisect
import calendar
import collections
import importlib.util
import json
import os
import sys
import time

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
HERE = os.path.dirname(os.path.abspath(__file__))
f = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))


def med(v):
    v = sorted(v)
    return v[len(v) // 2] if v else 0


def p90(v):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * 0.9))] if v else 0


def load_calls(since, path=None):
    spec = importlib.util.spec_from_file_location('pick', os.path.join(HERE, '..', '..', 'sched', 'pick.py'))
    pick = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(pick)
    calls = []
    with open(path or os.path.join(STATE, 'sched-decisions.jsonl'), 'rb') as fh:
        fh.seek(0, 2)
        fh.seek(max(0, fh.tell() - (int(os.environ.get('PLACE_READ_MB', '260')) << 20)))
        fh.readline()
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            pl = r.get('place')
            if (r.get('t') or 0) < since or not pl or not pl.get('hosts'):
                continue
            rc, out, reason = r.get('rc'), r.get('out') or '', r.get('reason') or ''
            if rc == 0 and out and out not in ('HOLD', 'HOLD-FASTPOLL', 'PAUSED'):
                real = 'worker_a' if out in pick.I1 else ('worker_b' if out in pick.I2 else '?')
            elif rc == 4 and reason.startswith('HOLD'):
                real = 'HOLD'
            else:
                continue
            calls.append({'t': r['t'], 'hint': r.get('hint', ''), 'cls': r.get('class'), 'real': real, 'pl': pl, 'loads': r.get('loads') or {},
                          'nh': len(pl['hosts']), 'ahead': r.get('waiters_ahead')})
    calls.sort(key=lambda c: c['t'])
    return pick, calls


def would(pick, pl, target):
    plc = {'margin': pl.get('margin', 5.0), 'mingap': pl.get('mingap', 15), 'target': target}
    ph = {}
    for h, v in pl['hosts'].items():
        room = v['pl'] + pl.get('my', 10.0) <= target and not v.get('over_hold')
        ph[h] = {'pl': v['pl'], 'cand': room and not v.get('recent'), 'spacing_only': bool(room and v.get('recent'))}
    return pick.place_would(plc, ph)


def table(pick, calls, target, runs=()):
    """-> lines of text. calls sorted by time."""
    out = []
    w = [would(pick, c['pl'], target) for c in calls]
    allow_t = [c['t'] for c, x in zip(calls, w) if x != 'HOLD']           # when the rule would have allowed some start
    by = collections.defaultdict(lambda: collections.Counter())
    wait, wait1, lead, moved_load = collections.defaultdict(list), collections.defaultdict(list), collections.defaultdict(list), []
    first_ok, started_at = {}, {}
    for c, x in zip(calls, w):
        k = c['cls']
        if c['real'] == 'HOLD':
            if x != 'HOLD' and c['ahead'] == 0:
                first_ok.setdefault(c['hint'], c['t'])
            continue
        started_at.setdefault(c['hint'], c['t'])
        by[k]['one' if c['nh'] == 1 else 'two'] += 0
        if x == 'HOLD':
            by[k]['held'] += 1
            by[k]['held1' if c['nh'] == 1 else 'held2'] += 1
            if c['nh'] == 1:
                wait1[k].append(None)
            i = bisect.bisect_right(allow_t, c['t'])
            wait[k].append((allow_t[i] - c['t']) if i < len(allow_t) else None)
        elif x in (c['real'], 'either'):
            by[k]['same'] += 1
        else:
            by[k]['moved'] += 1
            hs = c['pl']['hosts']
            if c['real'] in hs and x in hs:
                moved_load.append((hs[c['real']]['pl'], hs[x]['pl']))
    for hint, t0 in first_ok.items():                                      # launches the rule would have started sooner
        t1 = started_at.get(hint)
        if t1 is not None and t1 > t0:
            cls = next(c['cls'] for c in calls if c['hint'] == hint)
            lead[cls].append(t1 - t0)
    span = max(60.0, calls[-1]['t'] - calls[0]['t'])
    out.append('target %g: %d starts by the picker in %.1f h (%s to %s)' % (target, sum(v['same'] + v['moved'] + v['held'] for v in by.values()), span / 3600.0, f(calls[0]['t']), f(calls[-1]['t'])))
    out.append('| class | starts | rule: same host | rule: the other host | rule: HOLD (one host on offer / both) | hold cost, median (90%) | of the holds, over 2 min | head rows the rule would start sooner: launches, median lead |')
    out.append('|---|---|---|---|---|---|---|---|')
    tot = collections.Counter()
    for k in sorted(by, key=lambda x: (x is None, x)):
        v = by[k]
        n = v['same'] + v['moved'] + v['held']
        ws = [x for x in wait[k] if x is not None]
        out.append('| %s | %d | %d (%d%%) | %d (%d%%) | %d (%d%%): %d / %d | %s | %d | %d, %s |' % (
            k, n, v['same'], 100 * v['same'] / n, v['moved'], 100 * v['moved'] / n, v['held'], 100 * v['held'] / n, v['held1'], v['held2'],
            ('%d s (%d s)' % (med(ws), p90(ws))) if ws else '-', sum(1 for x in ws if x > 120), len(lead[k]), ('%d s' % med(lead[k])) if lead[k] else '-'))
        tot.update(v)
    n = tot['same'] + tot['moved'] + tot['held']
    allw = [x for k in wait for x in wait[k] if x is not None]
    alll = [x for k in lead for x in lead[k]]
    out.append('| all | %d | %d (%d%%) | %d (%d%%) | %d (%d%%): %d / %d | %s | %d | %d, %s |' % (
        n, tot['same'], 100 * tot['same'] / n, tot['moved'], 100 * tot['moved'] / n, tot['held'], 100 * tot['held'] / n, tot['held1'], tot['held2'],
        ('%d s (%d s)' % (med(allw), p90(allw))) if allw else '-', sum(1 for x in allw if x > 120), len(alll), ('%d s' % med(alll)) if alll else '-'))
    if moved_load:
        out.append('the %d starts the rule would have moved: PROJECTED load (the rule\'s own figure) of the host the picker used, median %.0f; of the host the rule would have used, median %.0f' % (
            len(moved_load), med([a for a, _ in moved_load]), med([b for _, b in moved_load])))
    held_pl = [c['pl']['hosts'][c['real']]['pl'] for c, x in zip(calls, w) if c['real'] != 'HOLD' and x == 'HOLD' and c['real'] in c['pl']['hosts']]
    if held_pl:
        out.append('the %d starts the rule would have held: projected load of the host the picker started them on, median %.0f, 90%% %.0f (a start is allowed up to target minus the row\'s own 10)' % (len(held_pl), med(held_pl), p90(held_pl)))
    one = sum(1 for c in calls if c['real'] != 'HOLD' and c['nh'] == 1)
    out.append('starts that offered the rule ONE host: %d of %d (%d%%)' % (one, n, 100 * one / n))
    # 8 Dec: this line first carried tot['moved'], the count of the rule AS BUILT, which sends a start to a host still
    # inside the picker's gap. A redirect that keeps the gap moves only where BOTH hosts were admissible to the picker
    # (the record's parity_cand) and it took the busier by more than the margin. place_two_forms.py has the full table.
    strict = 0
    for c in calls:
        hs = c['pl']['hosts']
        if c['real'] in hs and len(hs) == 2 and all(v.get('parity_cand') for v in hs.values()):
            o = next(h for h in hs if h != c['real'])
            strict += hs[c['real']]['pl'] - hs[o]['pl'] > c['pl'].get('margin', 5.0)
    out.append('a rule that only REDIRECTS and keeps the picker\'s start gap (both hosts admissible to the picker, it took the busier by more than the margin): %d starts moved (%d%%), none held, none sooner. The rule as built moves %d because it also starts on a host inside the gap (place_two_forms.py)' % (strict, round(100.0 * strict / n), tot['moved']))
    for host, a, b in runs:                                                # the starts on that host in the 10 minutes before a run over 96
        pre = [(c, x) for c, x in zip(calls, w) if c['real'] == host and a - 600 <= c['t'] <= b]
        out.append('run over 96 on %s %s to %s: %d starts on it in the 10 min before and during; the rule would have held %d and moved %d of them' % (
            host, f(a), f(b), len(pre), sum(1 for _, x in pre if x == 'HOLD'), sum(1 for c, x in pre if x not in ('HOLD', 'either', c['real']))))
    return out


def runs_since(since):
    out = []
    try:
        for l in open(os.path.join(STATE, 'charge-runs.jsonl')):
            try:
                d = json.loads(l)
                a = calendar.timegm(time.strptime(d['start'], '%Y-%m-%dT%H:%M:%SZ'))
                b = calendar.timegm(time.strptime(d['end'], '%Y-%m-%dT%H:%M:%SZ'))
            except (ValueError, KeyError):
                continue
            if a >= since:
                out.append((d['host'], a, b))
    except OSError:
        pass
    return out


def main():
    since = calendar.timegm(time.strptime(sys.argv[1], '%Y-%m-%dT%H:%M:%SZ')) if len(sys.argv) > 1 else time.time() - 6 * 3600
    targets = [float(x) for x in sys.argv[2:]] or [80.0]
    pick, calls = load_calls(since)
    if not calls:
        print('no decision since %s carries the placement rule\'s view' % f(since))
        return 1
    print('placement rule in observe, by class; %d calls that could have started a row since %s; one-step comparison' % (len(calls), f(calls[0]['t'])))
    for tg in targets:
        print('\n'.join(table(pick, calls, tg, runs_since(since))))
        print()
    return 0


if __name__ == '__main__':
    sys.exit(main())
