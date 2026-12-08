#!/usr/bin/env python3
"""open_time.py <from UTC YYYY-MM-DDTHH:MM:SS> [<to>]: what holds a start, second by second. READ-ONLY on the engine's
decision log. Every second of the window is put in ONE state from the decisions made in it (a second with no decision
keeps the state before it):
  start      a row was started in it;
  confined   a caller was told to wait behind the head while a host it could use was open, and the head's own last
             answer (inside 70 s) was a pacing refusal on other hosts only and the head is a full test-suite row: the
             open host is one the head cannot take (rr/TL-CAP) (train/bin/measure/head_confined.py);
  head-held  a caller was told to wait behind the head while a host was open to it, and the head's own last answer
             (inside 70 s) was a pacing refusal: it asked while its host was shut and sleeps 30 or 60 s before asking
             again (the HEAD-FASTPOLL hint is for this case);
  head-next  the same, but the head's last answer was not a pacing refusal: it has not asked since it became the head
             (the row ahead of it started), or it was itself told to wait behind another row then;
  pacing     every decision in it was a pacing or load refusal: no host would take a start;
  other      holds that are neither (the full test-suite cap on every host, a pause).
Priority when a second holds several: start, confined, head-held, head-next, other, pacing. One-step: nothing is carried forward."""
import bisect, calendar, collections, json, os, re, sys, time

P = os.path.expanduser('~/train-v3/sched-decisions.jsonl')
TL = re.compile(r'check-tests-lane|\sl[0-9]tl[0-9]{4,6}[a-z]?\s')
HOSTS = ('worker_a', 'worker_b')
RANK = {'start': 0, 'confined': 1, 'head-held': 2, 'head-next': 3, 'other': 4, 'pacing': 5}


def main():
    ep = lambda s: calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%S'))
    t0 = ep(sys.argv[1]); t1 = ep(sys.argv[2]) if len(sys.argv) > 2 else int(time.time())
    rows = []
    with open(P, 'rb') as fh:
        fh.seek(0, 2); fh.seek(max(0, fh.tell() - (300 << 20))); fh.readline()
        for l in fh:
            try: r = json.loads(l)
            except ValueError: continue
            if t0 - 90 <= r.get('t', 0) <= t1: rows.append(r)
    by = collections.defaultdict(list)
    for r in rows: by[(r.get('hint') or '').strip()].append(r)
    bt = {h: [x['t'] for x in v] for h, v in by.items()}
    held = lambda text: {h for h in HOSTS if (h + '(') in (text or '')}
    sec = {}; waiting = collections.defaultdict(list)
    def put(t, k):
        if t >= t0 and (t not in sec or RANK[k] < RANK[sec[t]]): sec[t] = k
    for r in rows:
        w = r.get('reason') or ''; t = r['t']
        if r.get('rc') == 0: put(t, 'start'); continue
        if w.startswith('HOLD: PACE') or w.startswith('HOLD: LOAD') or 'over rr/LOAD-HOLD' in w: put(t, 'pacing'); continue
        if not w.startswith('WAIT') or not r.get('head'): put(t, 'other'); continue
        hd = (r['head'].get('eff_head') or r['head'].get('head') or '').split('|')[0].strip()
        copen = set(r.get('loads') or {}) - held(r.get('pace')); v = by.get(hd); before = None
        if v:
            i = bisect.bisect_right(bt[hd], t)
            if i > 0 and t - v[i - 1]['t'] <= 70: before = v[i - 1]
        bw = (before or {}).get('reason') or ''
        if before is not None and bw.startswith('HOLD: PACE') and (copen - held(bw)) and TL.search(' ' + hd + ' '): put(t, 'confined')
        elif before is not None and bw.startswith('HOLD: PACE'): put(t, 'head-held')
        else: put(t, 'head-next')
    cnt = collections.Counter(); prev = 'pacing'
    for s in range(t0, rows[-1]['t'] + 1):
        k = sec.get(s, prev if prev != 'start' else 'head-next'); cnt[k] += 1; prev = k
    tot = sum(cnt.values()); st = sum(1 for r in rows if r.get('rc') == 0 and r['t'] >= t0)
    l5 = collections.defaultdict(list)
    for r in rows:
        if r['t'] >= t0:
            for h, v in (r.get('loads') or {}).items(): l5[h].append(v)
    wn = [((r.get('waiters_ahead') or 0) + (r.get('waiters_behind') or 0) + 1) for r in rows if r['t'] >= t0 and r.get('waiters_behind') is not None]
    print('WINDOW %s to %s UTC (%.0f min): %d starts (%.0f an hour); waiters in the queue at the decisions: median %s'
          % (time.strftime('%H:%M:%S', time.gmtime(t0)), time.strftime('%H:%M:%S', time.gmtime(rows[-1]['t'])), tot / 60.0, st, st * 3600.0 / tot, sorted(wn)[len(wn) // 2] if wn else '?'))
    names = [('pacing', 'pacing: no host would take a start'),
             ('head-held', 'a host open; the head last asked while pacing held it (the existing fast-poll hint covers this)'),
             ('head-next', 'a host open; the head has not asked since it became the head, or was last told to wait'),
             ('confined', 'a host open that the head, a full test-suite row, could not take'),
             ('other', 'other holds'), ('start', 'seconds with a start')]
    for k, label in names:
        print('  %-98s %5d s  %3.0f%%' % (label, cnt[k], 100.0 * cnt[k] / tot))
    print('  5-minute load medians: %s' % ', '.join('%s %.1f' % (h, sorted(v)[len(v) // 2]) for h, v in sorted(l5.items())))


if __name__ == '__main__':
    main()
