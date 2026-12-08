#!/usr/bin/env python3
"""floor_observe.py <from UTC, YYYY-MM-DDTHH:MM:SS> [<to UTC>]: what the class floor (rr/SCHED-V3-FLOOR, docs/FLOOR-RULE.md)
would have done while it was in observe. READ-ONLY: the engine's decision log and, when it exists, a recording of the
waiter file (~/train-v3/floor-observe/waiters.jsonl: {"t": epoch, "w": [[label, class, enqueued, last seen], ...]}).

It answers the observer's five questions (8 Dec 2026) before the rule is turned on:
 1. each would-start line: the row, its class, its wait, what the engine really answered, both hosts' loads;
 2. any would-start while a class 0 or class 1 row was waiting, judged NOT from the engine's own floor record but from
    the decision log (a class 0/1 caller answered WAIT within 40 s either side) and from the waiter recording;
 3. the share of starts the floor would have taken, by replay, against the built ceiling (one in `every`);
 4. decision time;
 5. how often the named row's own asks ended at a pacing or load hold, which a floor start does not get past.

In observe "due" is true on every line (only a floor start resets the count, and observe makes none), so would-start
lines are not floor starts. Two replays turn lines into starts:
 A (the engine's own lines): after every `every`-1 real starts, the next would-start line is a floor start; a row started
   this way is then out. Understates: observe names only the oldest row, so the second-oldest never gets a line.
 B (with the waiter recording): as A, but once a row is out the next-oldest asking row over the wait counts at its own
   ordered WAIT lines. An estimate, not the engine's word.
Neither replay moves the real starts: a floor start would have used a pacing gap a real start used, so the real starts
after it would have come later. Read the share, not the times."""
import collections
import calendar
import json
import os
import sys
import time

ST = os.path.expanduser('~/train-v3')


def epoch(s):
    return calendar.timegm(time.strptime(s, '%Y-%m-%dT%H:%M:%S'))


def hms(t):
    return time.strftime('%H:%M:%S', time.gmtime(t))


def short(label):
    f = (label or '').split()
    tag = next((x for x in f if x.startswith('#')), '')
    keep = [x for x in f if not x.startswith('queue-') and not (len(x) == 40 and all(c in '0123456789abcdef' for c in x)) and not x.startswith('#')]
    return (' '.join(keep)[:70] + ' ' + tag).strip()


def read_decisions(t0, t1, back=64 << 20):
    rows = []
    p = os.path.join(ST, 'sched-decisions.jsonl')
    with open(p, 'rb') as fh:
        fh.seek(0, 2)
        fh.seek(max(0, fh.tell() - back))
        fh.readline()
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if t0 <= r.get('t', 0) <= t1:
                rows.append(r)
    return rows


def read_waiters(t0, t1):
    snaps = []
    p = os.path.join(ST, 'floor-observe', 'waiters.jsonl')
    if not os.path.exists(p):
        return snaps
    for line in open(p):
        try:
            s = json.loads(line)
        except ValueError:
            continue
        if t0 - 60 <= s.get('t', 0) <= t1 + 60:
            snaps.append(s)
    return snaps


def nearest(snaps, t, within=40):
    best = None
    for s in snaps:
        if abs(s['t'] - t) <= within and (best is None or abs(s['t'] - t) < abs(best['t'] - t)):
            best = s
    return best


def pct(ms, q):
    return ms[min(len(ms) - 1, int(len(ms) * q))] if ms else 0


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    t0 = epoch(sys.argv[1])
    t1 = epoch(sys.argv[2]) if len(sys.argv) > 2 else int(time.time())
    rows = read_decisions(t0, t1)
    snaps = read_waiters(t0, t1)
    if not rows:
        sys.exit('no decision in the window')
    fl = [r for r in rows if r.get('floor')]
    starts = [r for r in rows if r.get('rc') == 0]
    par = fl[0]['floor'] if fl else {'every': 3, 'over': 7200, 'mode': None}
    every, over = par.get('every', 3), par.get('over', 7200)
    enq = {}
    for s in snaps:
        for w in s['w']:
            enq[w[0].strip()] = w[2]
    print('WINDOW %s to %s UTC (%d min); the floor file: mode %s, one start in %d, rows waiting over %d min'
          % (hms(t0), hms(rows[-1]['t']), (rows[-1]['t'] - t0) // 60, '/'.join(sorted({r['floor'].get('mode') or '?' for r in fl})) or 'NO RECORD', every, over // 60))
    print('decisions %d; reached the ordered stage and carry a floor record %d; real starts %d, by class %s'
          % (len(rows), len(fl), len(starts), dict(sorted(collections.Counter(r.get('class') for r in starts).items()))))
    other = collections.Counter(r.get('rc') for r in rows if r.get('rc') not in (0, 4))
    print('answers other than a start or a wait: %s' % (dict(other) or 'none'))
    named = collections.Counter(r['floor'].get('row') for r in fl)
    for row, n in named.most_common():
        print('  named on %d lines: %s' % (n, short(row) if row else 'NOBODY (no row over the wait and asking, or a class 0/1 row waiting, or a line unreadable)'))

    # 1 and 5: the would-start lines
    wg = [r for r in fl if r['floor'].get('would_go_on')]
    print('\n1. WOULD-START LINES (the named row itself asked, reached the ordered stage, and the floor would have let it go): %d' % len(wg))
    breaches = []
    for r in wg:
        lab = (r.get('hint') or '').strip()
        e = enq.get(lab)
        wait = '%d min' % ((r['t'] - e) // 60) if e else 'wait not recorded'
        closed = r.get('pace') or ''
        open_hosts = [h for h in (r.get('loads') or {}) if (h + '(') not in closed]
        near01 = [x for x in rows if x.get('class') in (0, 1) and x.get('rc') == 4 and abs(x['t'] - r['t']) <= 40]
        s = nearest(snaps, r['t'])
        snap01 = [w for w in s['w'] if w[1] < 2] if s else None
        if near01 or snap01:
            breaches.append((r, near01, snap01))
        print('  %s %s | class %s, waited %s | engine answered: %s | loads %s | hosts open to a start: %s | class 0/1 waiting: log %d, recording %s'
              % (hms(r['t']), short(lab), r.get('class'), wait, 'START' if r.get('rc') == 0 else (r.get('reason') or '')[:60],
                 ' '.join('%s %.1f' % kv for kv in sorted((r.get('loads') or {}).items())), ','.join(open_hosts) or 'none',
                 len(near01), 'none taken' if s is None else len(snap01)))

    print('\n2. WOULD-START WHILE A CLASS 0 OR 1 ROW WAITED: %d of %d lines' % (len(breaches), len(wg)))
    for r, near01, snap01 in breaches[:10]:
        print('  BREACH %s: log callers %s; recording %s' % (hms(r['t']), [(hms(x['t']), short(x.get('hint'))) for x in near01][:3], [short(w[0]) for w in (snap01 or [])][:3]))

    # 3: the replays
    def replay(extended):
        n, since0 = None, None
        out, done, real = [], set(), 0
        for r in rows:
            if n is None and r.get('floor'):
                n = since0 = int(r['floor'].get('since') or 0)
            if r.get('rc') == 0:
                real += 1
                if n is not None:
                    n += 1
                continue
            f = r.get('floor')
            if not f or n is None:
                continue
            lab = (r.get('hint') or '').strip()
            if lab in done:
                continue
            go = bool(f.get('would_go_on'))
            if not go and extended and f.get('row') and any(x.startswith(f['row'].strip()) for x in done):
                s = nearest(snaps, r['t'])
                if s and not any(w[1] < 2 for w in s['w']):
                    cand = sorted((w[2], w[0].strip()) for w in s['w'] if w[0].strip() not in done and r['t'] - w[2] > over and r['t'] - w[3] <= 119)
                    go = bool(cand) and cand[0][1] == lab and (r.get('reason') or '').startswith('WAIT')
            if go and n >= every - 1:
                out.append(r)
                done.add(lab)
                n = 0
        return out, real, since0

    print('\n3. SHARE BY REPLAY (ceiling: one start in %d = %.0f%%)' % (every, 100.0 / every))
    for name, ext in (('A, the engine\'s own would-start lines', False), ('B, next-oldest rows from the waiter recording (an estimate)', True)):
        out, real, since0 = replay(ext)
        if ext and not snaps:
            print('  replay B: no waiter recording in the window')
            continue
        print('  replay %s: %d floor start(s) beside %d real start(s) in the window = %.0f%% of all starts (the ledger already held %s start(s) at the first line, so the first floor start is due at once: a short window reads high)'
              % (name, len(out), real, 100.0 * len(out) / max(1, real + len(out)), since0))
        for r in out:
            e = enq.get((r.get('hint') or '').strip())
            print('    %s %s (class %s, waited %s); loads %s' % (hms(r['t']), short(r.get('hint')), r.get('class'), '%d min' % ((r['t'] - e) // 60) if e else 'not recorded',
                                                              ' '.join('%s %.1f' % kv for kv in sorted((r.get('loads') or {}).items()))))

    # 4: decision time
    ms = sorted(r.get('ms') or 0 for r in rows)
    msf = sorted(r.get('ms') or 0 for r in fl)
    print('\n4. DECISION TIME: all %d: median %d ms, 90%% inside %d, 99%% inside %d, slowest %d; the %d ordered ones: median %d, 99%% inside %d'
          % (len(ms), pct(ms, .5), pct(ms, .9), pct(ms, .99), ms[-1], len(msf), pct(msf, .5), pct(msf, .99)))

    # 5: the named rows' own asks, and where they ended
    print('\n5. THE NAMED ROWS\' OWN ASKS (a floor start does not get past a pacing or load hold, or the whole-crate cap)')
    for row in [x for x in named if x]:
        lab = row.strip()
        mine = [r for r in rows if (r.get('hint') or '').strip().startswith(lab)]   # the record keeps 120 characters of the name
        ends = collections.Counter()
        for r in mine:
            why = r.get('reason') or ''
            ends['started' if r.get('rc') == 0 else 'pacing or load hold' if why.startswith('HOLD: PACE') else 'whole-crate cap' if 'TL-CAP' in why
                 else 'other hold' if why.startswith('HOLD') else 'reached the ordered stage (WAIT behind the head)' if r.get('floor') else 'other'] += 1
        print('  %s: %d asks: %s' % (short(lab), len(mine), '; '.join('%s %d' % kv for kv in ends.most_common())))
    over_hold = [r for r in wg if r.get('loads') and min(r['loads'].values()) >= 90]
    print('  would-start lines with every read host at or over the load hold of 90: %d (must be 0: the hold is checked before the ordered stage)' % len(over_hold))


if __name__ == '__main__':
    main()
