#!/usr/bin/env python3
"""head_held.py [hours]: how often the ordered line's head was a row that could not start for a reason of its own kind.

The ordered picker lets only the HEAD of its waiter list start; a full test-suite row at the head while every host is
at the cap for such rows (TL-CAP) is answered HOLD and stays the head, so nothing behind it starts (observer, 7 Dec;
docs/HEAD-RULE.md, 6 Dec). Measured from the 20-second copies of the picker's ledger (~/train-v3/ledger-arch) and the
store's host samples, per minute, for the last [hours] (default 12):
  head        the waiter named as head in that minute's WAIT lines ("head is <id> ...; you are ...")
  tl head     the head's hint is a full test-suite row by the picker's own test (rr/slotpick.sh line 243)
  capped      a "HOLD: TL-CAP: ... every host already runs its check-tests-lane rows" line in that minute: any
              test-suite caller, the head included, is refused before the ordering is even looked at
  BLOCKED     tl head and capped: the head cannot start, and holds the line
  turned away a WAIT line in a blocked minute: a caller for whom at least one host had pacing room (the picker answers
              HOLD: PACE first when none has) and who was refused only because it was not the head
Prints the share of minutes blocked, the episodes, starts an hour and host load inside against outside. Read-only.
"""
import collections
import glob
import gzip
import json
import os
import re
import sqlite3
import sys
import time

PICK = re.compile(r'^([0-9a-z]{1,2}) (\d{10})$')
WAIT = re.compile(r'^# (\d{10}) WAIT: head is (.+?) \(class (\d), waiting (\d+)s\); you are (.+?) \(class (\d)\)')
TLHOLD = re.compile(r'^# (\d{10}) HOLD: TL-CAP:')
HOLDPACE = re.compile(r'^# (\d{10}) HOLD: PACE:')
TLKIND = re.compile(r'check-tests-lane|\sl[0-9]tl[0-9]{4,6}[a-z]?\s')       # the picker's own test on " <hint> "
INSTALL_TRIM = 1796593166          # 6 Dec 21:39:26Z: the ledger keeps 30 minutes from here (150 to 250 s before)


def is_tl(head_id):
    return bool(TLKIND.search(' %s ' % head_id.rsplit('|', 1)[0]))


def read(lines, a, b, loads=None):
    """lines: ledger lines (deduplicated). Pure. -> figures per minute bucket in [a, b)."""
    heads = collections.defaultdict(collections.Counter)
    starts, tlhold, pacehold, waits = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    for l in lines:
        m = PICK.match(l)
        if m:
            t = int(m.group(2))
            if a <= t < b:
                starts[t // 60] += 1
            continue
        m = WAIT.match(l)
        if m:
            t = int(m.group(1))
            if a <= t < b:
                heads[t // 60][m.group(2)] += 1
                waits[t // 60] += 1
            continue
        m = TLHOLD.match(l)
        if m:
            t = int(m.group(1))
            if a <= t < b:
                tlhold[t // 60] += 1
            continue
        m = HOLDPACE.match(l)
        if m:
            t = int(m.group(1))
            if a <= t < b:
                pacehold[t // 60] += 1
    mins = list(range(a // 60, b // 60))
    head = {m: heads[m].most_common(1)[0][0] for m in mins if heads[m]}
    blocked = [m for m in mins if m in head and is_tl(head[m]) and tlhold[m]]
    bs = set(blocked)
    tlhead = [m for m in mins if m in head and is_tl(head[m])]
    eps, cur = [], None
    for m in blocked:
        if cur and m - cur[1] <= 1 and head[m] == cur[2]:
            cur[1] = m
        else:
            cur = [m, m, head[m]]
            eps.append(cur)
    def rate(ms):
        return 60.0 * sum(starts[m] for m in ms) / len(ms) if ms else None
    def load(ms):
        v = [loads[m] for m in ms if loads and m in loads]
        return sum(v) / len(v) if v else None
    out = [m for m in mins if m not in bs]
    return {'minutes': len(mins), 'with_head': len(head), 'tl_head': len(tlhead), 'blocked': len(blocked),
            'blocked_with_wait': sum(1 for m in blocked if waits[m]), 'wait_lines_blocked': sum(waits[m] for m in blocked),
            'starts': sum(starts.values()), 'starts_blocked': sum(starts[m] for m in blocked),
            'rate_blocked': rate(blocked), 'rate_other': rate(out), 'rate_no_start_blocked': sum(1 for m in blocked if not starts[m]),
            'no_start_other': sum(1 for m in out if not starts[m]), 'other': len(out),
            'load_blocked': load(blocked), 'load_other': load(out), 'pace_hold_blocked': sum(pacehold[m] for m in blocked),
            'episodes': [(e[0] * 60, (e[1] - e[0] + 1), e[2]) for e in eps]}


def ledger_lines(a, b):
    files = sorted(glob.glob(os.path.expanduser('~/train-v3/ledger-arch/led-*.gz')), key=os.path.getmtime)
    files = [f for f in files if a - 60 <= os.path.getmtime(f) <= b + 1900]
    seen, last = set(), 0
    for f in files:
        mt = os.path.getmtime(f)
        step = 40 if mt < INSTALL_TRIM else 300          # a copy holds 150+ s of lines before the age cut, 1,800 s after
        if mt - last < step and f is not files[-1]:
            continue
        last = mt
        try:
            for l in gzip.open(f, 'rt', errors='replace'):
                seen.add(l.rstrip('\n'))
        except (OSError, EOFError):
            pass
    return seen, len(files)


def main(argv):
    hours = float(argv[1]) if len(argv) > 1 else 12.0
    b = int(time.time()) // 60 * 60
    a = b - int(hours * 3600)
    lines, nfiles = ledger_lines(a, b)
    c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser(os.environ.get('TRAIN_STATE_DB', '~/train-v3/state.db')), uri=True)
    loads = collections.defaultdict(float)
    for t, d in c.execute("select t, data from events where kind='host.sample' and t >= ? and t < ?", (a, b)):
        loads[t // 60] += json.loads(d).get('load5') or 0.0
    r = read(lines, a, b, loads)
    z = lambda t: time.strftime('%d %H:%MZ', time.gmtime(t))
    f = lambda v, fmt='%.1f': '-' if v is None else fmt % v
    print('the ordered line, %s to %s (%.1f h; %d ledger copies on file, %d distinct lines read)' % (z(a), z(b), hours, nfiles, len(lines)))
    print('  minutes %d; a head named in %d; the head was a full test-suite row in %d (%.0f%%)' % (r['minutes'], r['with_head'], r['tl_head'], 100.0 * r['tl_head'] / max(1, r['minutes'])))
    print('  BLOCKED (that head, with every host at the cap for such rows): %d minutes, %.1f%% of the time, in %d episode(s)'
          % (r['blocked'], 100.0 * r['blocked'] / max(1, r['minutes']), len(r['episodes'])))
    print('  in %d of those minutes a caller with pacing room was turned away only for not being the head (%d WAIT lines; the picker logs at most one a minute per waiter)'
          % (r['blocked_with_wait'], r['wait_lines_blocked']))
    print('  row starts an hour: %s in blocked minutes, %s in all other minutes; minutes with no start at all: %d of %d blocked (%.0f%%), %d of %d others (%.0f%%)'
          % (f(r['rate_blocked']), f(r['rate_other']), r['rate_no_start_blocked'], r['blocked'], 100.0 * r['rate_no_start_blocked'] / max(1, r['blocked']),
             r['no_start_other'], r['other'], 100.0 * r['no_start_other'] / max(1, r['other'])))
    print('  both hosts\' 5-minute load added together: %s in blocked minutes, %s in the others' % (f(r['load_blocked']), f(r['load_other'])))
    eps = sorted(r['episodes'], key=lambda e: -e[1])
    print('  longest episodes:')
    for t, n, h in eps[:8]:
        print('     %s for %3d min  head %s' % (z(t), n, h[:90]))
    if '--json' in argv:
        print(json.dumps(r))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
