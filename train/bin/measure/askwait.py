#!/usr/bin/env python3
"""askwait.py <from_epoch> <to_epoch>: for worker_b rows started in the window, the wait from the first picker ask to the start (optimiser, 20 Dec 2026: the before/after measure of the placement depth cap; state.db queued_at is the placement, so it misses the picker wait).
First ask = the earliest slotpick-answers.log line whose hint's first word is the row's stem, within 6 h before placement.
Rows with no ask line use their placement time. Class 1 = a RFIX answer line for the stem."""
import sqlite3, sys, collections, statistics as st, subprocess
a, b = int(sys.argv[1]), int(sys.argv[2])
c = sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro', uri=True)
rows = [(t, q, s) for t, q, s in c.execute("select tag, queued_at, started_at from rows where host='worker_b' and started_at>=? and started_at<?", (a, b))]
first, rfix = {}, set()
out = subprocess.run(['tail', '-n', '400000', '/var/tmp/example-lane/rr/slotpick-answers.log'], capture_output=True, text=True).stdout
for l in out.splitlines():
    p = l.split()
    if len(p) < 2 or not p[0].isdigit(): continue
    t, stem = int(p[0]), p[1]
    if stem.startswith('queue-X-') and len(p) > 4: stem = p[4]
    first.setdefault(stem, []).append(t)
    if ' RFIX ' in l: rfix.add(stem)
w, cls1, noask = [], [], 0
for tag, q, s in rows:
    stem = tag.rsplit('-', 2)[0]
    ts = [t for t in first.get(stem, []) if q - 6 * 3600 <= t <= s]
    ask = min(ts) if ts else q
    noask += not ts
    m = (s - ask) / 60; w.append(m)
    if stem in rfix: cls1.append((tag, round(m)))
w.sort()
print('starts %d; asked->started median %.0f p90 %.0f max %.0f min (no ask line: %d)' % (len(w), st.median(w), w[int(len(w) * .9)], w[-1], noask))
print('class 1 (RFIX) rows:', cls1)
