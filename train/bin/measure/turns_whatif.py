#!/usr/bin/env python3
"""turns_whatif.py <from UTC YYYY-MM-DDTHH:MM:SS> [<to>]: where the turns go. READ-ONLY on the engine's decision log.

For a window: starts an hour and by host; every pacing refusal split by what refused EACH host (the long start gap, the
short gap, the points reserved for recent starts, the load hold itself); and the time between starts split into
"closed" (every decision in that second was a pacing refusal: no host would take a start) and "open" (a decision reached
the ordered stage: a host would take a start, and the caller was told to wait behind the head). Open time is what the
head-only rule costs: a host is free, and the start waits for the head's launcher to ask again.
One-step figures: nothing is carried forward. A start made earlier would have added its own load and reservation."""
import calendar, collections, json, os, re, sys, time

P = os.path.expanduser('~/train-v3/sched-decisions.jsonl')
HOST = re.compile(r'(interim\d)\(((?:[^()]|\([^()]*\))*)\)')


def ep(s):
    return calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%S'))


def kind(why):
    m = re.search(r'(\d+) start\(s\) in the last (\d+)s', why)
    c = re.search(r'load5 ([\d.]+) \+ (\d+) pick\(s\) x ([\d.]+) = ([\d.]+) over hold (\d+)', why)
    out = []
    if m:
        out.append('gap%s' % m.group(2))
    if c:
        out.append('hold alone' if float(c.group(1)) > float(c.group(5)) else 'charge')
    return '+'.join(out) or 'other: ' + why[:40]


def main():
    t0 = ep(sys.argv[1]); t1 = ep(sys.argv[2]) if len(sys.argv) > 2 else int(time.time())
    rows = []
    with open(P, 'rb') as fh:
        fh.seek(0, 2); fh.seek(max(0, fh.tell() - (96 << 20))); fh.readline()
        for l in fh:
            try: r = json.loads(l)
            except ValueError: continue
            if t0 <= r.get('t', 0) <= t1: rows.append(r)
    T = rows[-1]['t'] - rows[0]['t']; hrs = T / 3600.0
    st = [r for r in rows if r.get('rc') == 0]
    pace = [r for r in rows if (r.get('reason') or '').startswith('HOLD: PACE')]
    wait = [r for r in rows if (r.get('reason') or '').startswith('WAIT')]
    print('WINDOW %s to %s UTC (%.0f min): %d decisions; %d starts = %.0f an hour (%s); %d pacing refusals; %d waits behind the head; other %d'
          % (time.strftime('%H:%M:%S', time.gmtime(rows[0]['t'])), time.strftime('%H:%M:%S', time.gmtime(rows[-1]['t'])), T / 60, len(rows), len(st), len(st) / hrs,
             ', '.join('%s %d' % kv for kv in sorted(collections.Counter(r.get('host') for r in st).items())), len(pace), len(wait), len(rows) - len(st) - len(pace) - len(wait)))
    print('starts by class: %s' % dict(sorted(collections.Counter(r.get('class') for r in st).items())))
    per = collections.defaultdict(collections.Counter); combo = collections.Counter(); l5 = collections.defaultdict(list)
    band = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for r in pace:
        hs = dict((h, kind(w)) for h, w in HOST.findall(r.get('reason') or ''))
        for h, k in hs.items():
            per[h][k] += 1
            v = (r.get('loads') or {}).get(h)
            if v is not None: band[h]['under 40' if v < 40 else '40 to 48' if v < 48 else '48 to 64' if v < 64 else '64 to 80' if v < 80 else '80 and over'][k] += 1
        combo[' | '.join('%s %s' % (h, hs[h]) for h in sorted(hs))] += 1
    for r in rows:
        for h, v in (r.get('loads') or {}).items(): l5[h].append(v)
    print('\nWHAT REFUSED EACH HOST, over the %d pacing refusals (a refusal means every host refused):' % len(pace))
    for h in sorted(per):
        tot = sum(per[h].values())
        print('  %s: %s' % (h, '; '.join('%s %d (%.0f%%)' % (k, n, 100.0 * n / tot) for k, n in per[h].most_common())))
    for h in sorted(band):
        for bn in ('under 40', '40 to 48', '48 to 64', '64 to 80', '80 and over'):
            if band[h][bn]: print('    %s with its 5-minute load %s: %s' % (h, bn, '; '.join('%s %d' % kv for kv in band[h][bn].most_common(4))))
    print('  the commonest pairs: %s' % '; '.join('%s: %d (%.0f%%)' % (k, n, 100.0 * n / max(1, len(pace))) for k, n in combo.most_common(5)))
    for h in sorted(l5):
        v = sorted(l5[h]); print('  %s 5-minute load at the decisions: median %.1f, 10%% under %.1f, 90%% under %.1f; share of readings at or over 48: %.0f%%' % (h, v[len(v) // 2], v[len(v) // 10], v[len(v) * 9 // 10], 100.0 * sum(1 for x in v if x >= 48) / len(v)))
    # time accounting by second
    sec = {}
    for r in rows:
        s = r['t']; why = r.get('reason') or ''
        k = 'start' if r.get('rc') == 0 else 'closed' if why.startswith('HOLD') else 'open'
        if k == 'start' or sec.get(s) in (None, 'closed') or (k == 'open' and sec.get(s) != 'start'): sec[s] = k if sec.get(s) != 'start' else 'start'
    cnt = collections.Counter(); prev = 'closed'; stretches = []; cur = None
    for s in range(rows[0]['t'], rows[-1]['t'] + 1):
        k = sec.get(s, prev if prev != 'start' else 'closed'); cnt['open' if k == 'start' else k] += 1
        if k == 'open':
            cur = s if cur is None else cur
        else:
            if cur is not None: stretches.append((cur, s - cur, k == 'start'))
            cur = None
        prev = k
    tot = sum(cnt.values())
    print('\nTIME: closed (no host would take a start) %.0f%%; open (a host would take one; callers told to wait behind the head) %.0f%%' % (100.0 * cnt['closed'] / tot, 100.0 * cnt['open'] / tot))
    d = sorted(x[1] for x in stretches)
    if d:
        print('  open stretches: %d; median %d s, 90%% under %d s, longest %d s; ended by a start: %d, by the hosts closing again without a start: %d'
              % (len(d), d[len(d) // 2], d[len(d) * 9 // 10], d[-1], sum(1 for x in stretches if x[2]), sum(1 for x in stretches if not x[2])))
        lost = sum(x[1] for x in stretches)
        print('  open seconds in all: %d of %d (%.0f min of %.0f)' % (lost, tot, lost / 60.0, tot / 60.0))
    # who was the head while open, and how long since it last asked
    last = {}; gaps = []
    for r in rows:
        h = (r.get('hint') or '').strip(); 
        if (r.get('reason') or '').startswith('WAIT') and r.get('head'):
            hd = (r['head'].get('head') or '').split('|')[0].strip()
            if hd in last: gaps.append(r['t'] - last[hd])
        last[h] = r['t']
    if gaps:
        gaps.sort(); print('  at a wait behind the head, the head itself had last asked: median %d s ago, 90%% under %d s' % (gaps[len(gaps) // 2], gaps[len(gaps) * 9 // 10]))
    wa = [r.get('waiters_ahead') for r in wait if r.get('waiters_ahead') is not None]
    if wa:
        wa.sort(); print('  callers told to wait had a median of %d better-ranked waiters ahead; %d%% of those waits were by the row ranked second' % (wa[len(wa) // 2], 100.0 * sum(1 for x in wa if x == 1) / len(wa)))


if __name__ == '__main__':
    main()
