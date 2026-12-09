#!/usr/bin/env python3
"""place_two_forms.py <since UTC> [until UTC]: read-only. The placement rule's observe record read as TWO forms of
"redirect", for the observer's table of 9 Dec 2026 (AEDT):

 strict     the picker decides; a start moves to the other host only when BOTH hosts were admissible to the picker at
            that moment (the record's own flag, parity_cand: no start inside the host's gap, under the hold) and the
            picker took the busier by more than the rule's margin. Never held, never later, never a host the picker
            refused. MEASURED from the record.
 third form as strict, and the lighter host may also take the start while it is INSIDE its start gap, when it is under
            the rule's target and lighter by the margin. A WHAT-IF: no such start has ever happened at a 5-minute load
            of 48 or more, because the gap forbids it. Its worst case is read two ways:
            (i)  real starts "in the same state": a real start on a host whose previous start was under 120 s before
                 and whose projected load was within 5 points of the receiving host's; that host's highest 1-minute
                 load and CPU pressure (the 60 s average, the charge watch's figure) in the five minutes after;
            (ii) the receiving host's OWN next five minutes as they really went, without the moved row, and the same
                 with the row's charge added.

The gap (pick.py PACE): 120 s after a start on the host, 20 s when the host's 5-minute load is under 48. Loads and
pressure: ~/train-v3/load-spikes.log (one sample per host about every 40 s). Projected load: the rule's own figure,
the larger of the 1-minute and 5-minute loads plus the charges of rows still running."""
import bisect
import calendar
import collections
import importlib.util
import json
import os
import sys
import time

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
ENGINE = os.environ.get('PLACE_ENGINE', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'sched', 'pick.py'))
CORES, PSI_BAR, BAND, AFTER = 96.0, 10.0, 5.0, 300
f = lambda t: time.strftime('%H:%M:%SZ', time.gmtime(t))
pct = lambda a, b: int(round(100.0 * a / b)) if b else 0
ts = lambda s: calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%SZ'))


def med(v):
    v = sorted(v)
    return v[len(v) // 2] if v else 0


def p90(v):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * 0.9))] if v else 0


def load_pick():
    spec = importlib.util.spec_from_file_location('pick', ENGINE)
    pick = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(pick)
    return pick


def read_starts(pick, since, until, path=None):
    """-> every real picker start in [since - 600, until], oldest first: dicts t, host, cls, pl (the rule's record or
    None), my, age (seconds since the same host's previous start, None for the first seen)."""
    out = []
    with open(path or os.path.join(STATE, 'sched-decisions.jsonl'), 'rb') as fh:
        fh.seek(0, 2)
        fh.seek(max(0, fh.tell() - (int(os.environ.get('PLACE_READ_MB', '400')) << 20)))
        fh.readline()
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            t = r.get('t') or 0
            o = r.get('out') or ''
            if t < since - 600 or t > until or r.get('rc') != 0 or not o or o in ('HOLD', 'HOLD-FASTPOLL', 'PAUSED'):
                continue
            host = 'worker_a' if o in pick.I1 else ('worker_b' if o in pick.I2 else '?')
            pl = r.get('place') if (r.get('place') or {}).get('hosts') else None
            out.append({'t': t, 'host': host, 'cls': r.get('class'), 'pl': pl, 'hint': r.get('hint', '')})
    out.sort(key=lambda c: c['t'])
    last = {}
    for c in out:
        c['age'] = (c['t'] - last[c['host']]) if c['host'] in last else None
        last[c['host']] = c['t']
    return out


def read_samples(since, until, path=None):
    """-> host -> (times, load1s, psi10s) from the load sampler's log."""
    s = collections.defaultdict(lambda: ([], [], []))
    try:
        fh = open(path or os.path.join(STATE, 'load-spikes.log'), errors='replace')
    except OSError:
        return s
    for line in fh:
        p = line.split()
        if len(p) < 9 or p[2] != 'LOAD':
            continue
        try:
            t = ts(p[0])
            l1 = float(p[3])
        except ValueError:
            continue
        if t < since - 60 or t > until + AFTER + 60:
            continue
        try:
            psi = float(p[8]) if p[6] == 'PSI' else None                 # some avg60: the charge watch's figure
        except ValueError:
            psi = None
        a, b, c = s[p[1]]
        a.append(t)
        b.append(l1)
        c.append(psi)
    return s


def after(samples, host, t):
    """-> (highest 1-minute load, highest CPU pressure, samples read) on host in (t, t + AFTER]."""
    a, b, c = samples[host]
    i, j = bisect.bisect_right(a, t), bisect.bisect_right(a, t + AFTER)
    if j - i < 3:
        return None
    ps = [x for x in c[i:j] if x is not None]
    return max(b[i:j]), (max(ps) if ps else None), j - i


def would(pick, pl, target):
    plc = {'margin': pl.get('margin', 5.0), 'mingap': pl.get('mingap', 15), 'target': target}
    ph = {}
    for h, v in pl['hosts'].items():
        room = v['pl'] + pl.get('my', 10.0) <= target and not v.get('over_hold')
        ph[h] = {'pl': v['pl'], 'cand': room and not v.get('recent'), 'spacing_only': bool(room and v.get('recent'))}
    return pick.place_would(plc, ph)


def classify(pick, starts, since, target=80.0):
    """-> the starts at or after since that carry the rule's view, each with: adm (hosts admissible to the picker),
    strict (the host a strict redirect sends it to, or None), built (what the rule as built answers), third (the host
    the third form sends it to when strict does not move it, or None)."""
    out = []
    for c in starts:
        if c['t'] < since or not c['pl'] or c['host'] not in c['pl']['hosts']:
            continue
        hs, real = c['pl']['hosts'], c['host']
        margin = c['pl'].get('margin', 5.0)
        c['adm'] = sum(1 for v in hs.values() if v.get('parity_cand'))
        c['offered'] = len(hs)
        c['strict'] = c['third'] = None
        c['built'] = would(pick, c['pl'], target)
        for o, v in hs.items():
            if o == real or hs[real]['pl'] - v['pl'] <= margin:
                continue
            if v.get('parity_cand') and hs[real].get('parity_cand'):
                c['strict'] = o
            elif c['built'] == o:
                c['third'] = o
        out.append(c)
    return out


def worst_line(name, vals, bar, unit=''):
    if not vals:
        return '%s: no reading' % name
    return '%s: median %.0f%s, 90%% %.0f%s, highest %.0f%s; over %g: %d of %d' % (
        name, med(vals), unit, p90(vals), unit, max(vals), unit, bar, sum(1 for x in vals if x > bar), len(vals))


def report(pick, starts, samples, since, until, target=80.0):
    cs = classify(pick, starts, since, target)
    n = len(cs)
    out = []
    if not n:
        return ['no start since %s carries the placement rule\'s view' % f(since)]
    span = (cs[-1]['t'] - cs[0]['t']) / 3600.0
    one_adm = sum(1 for c in cs if c['adm'] <= 1)
    one_off = sum(1 for c in cs if c['offered'] == 1)
    out.append('placement rule in observe: %d starts by the picker in %.1f h (%s to %s), target %g' % (n, span, f(cs[0]['t']), f(cs[-1]['t']), target))
    out.append('TOP LINE: in %d of %d starts (%d%%) only ONE host was admissible to the picker: the other was inside its start gap or over the hold. The gap, not the host choice, places rows.' % (one_adm, n, pct(one_adm, n)))
    out.append('  of those, %d (%d%% of all starts) offered the rule one host at all: the call had slots on one host only (the launch named them so, or the other host\'s were excluded for it), which no pacing rule changes' % (one_off, pct(one_off, n)))
    built = collections.Counter('held' if c['built'] == 'HOLD' else 'same' if c['built'] in (c['host'], 'either') else 'moved' for c in cs)
    out.append('  for reference, the rule AS BUILT (not proposed): same host %d, the other host %d, HELD %d (%d%%)' % (built['same'], built['moved'], built['held'], pct(built['held'], n)))
    st = [c for c in cs if c['strict']]
    th = [c for c in cs if c['third']]
    both = sum(1 for c in cs if c['adm'] == 2)
    by5 = sum(1 for c in st if c['pl']['hosts'][c['host']]['load5'] <= c['pl']['hosts'][c['strict']]['load5'])
    cls = lambda v: ', '.join('class %s: %d' % (k, x) for k, x in sorted(collections.Counter(c['cls'] for c in v).items(), key=lambda kv: (kv[0] is None, kv[0])))
    out.append('')
    out.append('| | strict redirect (MEASURED) | third form (WHAT-IF: a start inside the lighter host\'s gap) |')
    out.append('|---|---|---|')
    out.append('| starts moved | %d of %d (%d%%) | %d more (%d%%), %d in all |' % (len(st), n, pct(len(st), n), len(th), pct(len(th), n), len(st) + len(th)))
    out.append('| held or delayed | 0 | 0 |')
    out.append('| by class | %s | %s |' % (cls(st) or '-', cls(th) or '-'))
    pls = lambda v, k: (med([c['pl']['hosts'][c['host']]['pl'] for c in v]), med([c['pl']['hosts'][c[k]]['pl'] for c in v])) if v else (0, 0)
    out.append('| projected load, from host and to host (medians) | %.0f to %.0f | %.0f to %.0f |' % (pls(st, 'strict') + pls(th, 'third')))
    out.append('| a host the picker would have refused | never | every one of them (inside its gap) |')
    out.append('')
    notbuilt = sum(1 for c in st if c['built'] != c['strict'])
    out.append('count check: the rule as built moves %d = %d of the strict moves + the %d third-form moves; the other %d strict moves the rule as built would have HELD or left (the lighter host had no room under its target)' % (
        built['moved'], len(st) - notbuilt, len(th), notbuilt))
    out.append('strict: both hosts were admissible in %d starts; the picker took the busier by more than the margin in %d. In %d of those %d the picker\'s host had the LOWER 5-minute load: it followed the figure it reads, and the 1-minute load or the charges said otherwise.' % (both, len(st), by5, len(st)))
    # what really followed, per form: the receiving host's own next five minutes, and the host the row really ran on
    for name, v, k in (('strict', st, 'strict'), ('third form', th, 'third')):
        recv, recvp, plus, send = [], [], [], []
        for c in v:
            a = after(samples, c[k], c['t'])
            b = after(samples, c['host'], c['t'])
            if a:
                recv.append(a[0])
                plus.append(a[0] + c['pl'].get('my', 10.0))
                if a[1] is not None:
                    recvp.append(a[1])
            if b:
                send.append(b[0])
        out.append('%s, the %d moves, the five minutes after, as they really went (the row was NOT on the receiving host):' % (name, len(v)))
        out.append('  ' + worst_line('receiving host, highest 1-minute load', recv, CORES))
        out.append('  ' + worst_line('the same plus the moved row\'s charge', plus, CORES))
        out.append('  ' + worst_line('receiving host, highest CPU pressure', recvp, PSI_BAR, '%'))
        out.append('  ' + worst_line('the host the row really ran on, highest 1-minute load', send, CORES))
    # third form, way (i): real starts in the same state
    real = [c for c in cs if c['age'] is not None and c['age'] < 120]
    real_hi = [c for c in real if c['pl']['hosts'][c['host']]['load5'] >= 48]
    out.append('third form, real starts in the same state (a second start on a host under 120 s after its last, projected load within %g points):' % BAND)
    out.append('  the record has %d real starts under 120 s after the host\'s last; %d of them at a 5-minute load of 48 or more (the gap is 20 s under 48 and 120 s from 48 up)' % (len(real), len(real_hi)))
    hi_moves = [c for c in th if c['pl']['hosts'][c['third']]['load5'] >= 48]
    out.append('  of the %d third-form moves, the receiving host\'s 5-minute load was 48 or more in %d: for those the record holds NO real start in the same state, only lighter ones' % (len(th), len(hi_moves)))
    ages = [c['t'] - max([x['t'] for x in starts if x['host'] == c['third'] and x['t'] < c['t']] or [c['t'] - 9999]) for c in th]
    if ages:
        out.append('  seconds since the receiving host\'s last start at the moved moment: median %d, lowest %d' % (med(ages), min(ages)))
    wl, wp, nm, none = [], [], [], 0
    for c in th:
        p0 = c['pl']['hosts'][c['third']]['pl']
        m = [after(samples, x['host'], x['t']) for x in real if abs(x['pl']['hosts'][x['host']]['pl'] - p0) <= BAND and x['t'] != c['t']]
        m = [x for x in m if x]
        if len(m) < 3:
            none += 1
            continue
        nm.append(len(m))
        wl.append(max(x[0] for x in m))
        ps = [x[1] for x in m if x[1] is not None]
        if ps:
            wp.append(max(ps))
    out.append('  matched real starts per move: median %d; moves with fewer than three matches: %d' % (med(nm), none))
    out.append('  ' + worst_line('WORST matched real start per move, the host\'s highest 1-minute load in the five minutes after', wl, CORES))
    out.append('  ' + worst_line('WORST matched real start per move, highest CPU pressure', wp, PSI_BAR, '%'))
    # the same over ALL real in-gap starts, by projected-load band: what a second start inside 120 s was followed by
    bands, ctl = collections.defaultdict(list), collections.defaultdict(list)
    band = lambda p: 'under 40' if p < 40 else '40 to 50' if p < 50 else '50 to 60' if p < 60 else '60 to 70' if p < 70 else '70 and over'
    for x in cs:
        a = after(samples, x['host'], x['t'])
        if a and x['age'] is not None:
            (bands if x['age'] < 120 else ctl)[band(x['pl']['hosts'][x['host']]['pl'])].append(a)
    out.append('  what really followed a start, by the host\'s projected load before it (five minutes after: 1-minute load median, highest, times over 96; highest pressure). SECOND = under 120 s after the host\'s last start; FIRST = 120 s or more (the control):')
    for k in ('under 40', '40 to 50', '50 to 60', '60 to 70', '70 and over'):
        cell = lambda v: ('%d starts: %.0f, %.0f, %d; %.0f%%' % (len(v), med([x[0] for x in v]), max(x[0] for x in v), sum(1 for x in v if x[0] > CORES), max([x[1] for x in v if x[1] is not None] or [0]))) if v else 'none'
        out.append('  projected load %s | SECOND %s | FIRST %s' % (k, cell(bands.get(k) or []), cell(ctl.get(k) or [])))
    return out


def main():
    since = ts(sys.argv[1])
    until = ts(sys.argv[2]) if len(sys.argv) > 2 else time.time()
    pick = load_pick()
    starts = read_starts(pick, since, until)
    samples = read_samples(since, until)
    print('\n'.join(report(pick, starts, samples, since, until)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
