#!/usr/bin/env python3
"""Replay of a class floor on the engine's decision log. Read-only.

The rule replayed (the observer, 8 Dec 2026): of every N starts, one goes to the OLDEST waiting row of any class below
the release class that has waited longer than T; a waiting release row (class 0 or 1) is never passed over; with no row
past T the order is today's (lowest class first, then longest waiting).

Method: every start the engine really gave in the window is kept as a start opportunity at its real time; only WHICH
waiting row takes it is re-decided. A row is a distinct launch hint: it arrives at its first ask, and it leaves, if it
never started, 60 s after its last ask (its launcher gave up or was withdrawn). Limits: a start opportunity is treated
as usable by any row (the cap on whole-crate rows, slot pins and which host had room are ignored), and arrivals are
taken as they were (a row that would have started sooner might have changed what its lane launched next).

usage: floor_replay.py <from> <to> [warmup-hours=6]     times: HH:MM (UTC, today or yesterday if in the future) or epochs
"""
import collections
import json
import os
import sys
import time

STATE = os.path.expanduser(os.environ.get("TRAIN_V3_STATE", "~/train-v3"))
RELEASE = (0, 1)                      # never displaced by a floor start


def seek_time(fh, size, t):
    """Byte offset of (about) the first line at or after t in a log whose lines are in time order."""
    lo, hi = 0, size
    while hi - lo > 1 << 20:
        mid = (lo + hi) // 2
        fh.seek(mid)
        fh.readline()
        ln = fh.readline()
        try:
            tt = json.loads(ln).get("t", 0)
        except ValueError:
            tt = 0
        if tt < t:
            lo = mid
        else:
            hi = mid
    return lo


def load(t0, t1):
    """-> {hint: {"cls", "first", "last", "start" (or None)}} for rows asking in [t0, t1], and the real starts in order."""
    rows, starts = {}, []
    path = os.path.join(STATE, "sched-decisions.jsonl")
    with open(path, "rb") as fh:
        size = os.path.getsize(path)
        fh.seek(seek_time(fh, size, t0))
        fh.readline()
        for ln in fh:
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            t = r.get("t", 0)
            if t < t0:
                continue
            if t > t1:
                break
            h, c = r.get("hint"), r.get("class")
            if not h or c is None:
                continue
            w = rows.get(h)
            if w is None or (w["start"] is not None and t - w["last"] > 600):
                # a new row, or the same hint launched again long after it started: a new launch of that row type
                key = h if w is None else h + " @%d" % t
                w = rows[key] = {"cls": 5 if c == 4 else c, "first": t, "last": t, "start": None, "hint": h}
                if key != h:
                    rows[h] = w            # later asks by this hint belong to the new launch
            w["last"] = t
            if c in RELEASE or c < w["cls"]:
                w["cls"] = 5 if c == 4 else c          # class 4 is an aged class 5: the same row
            if r.get("rc") == 0 and w["start"] is None:
                w["start"] = t
                starts.append((t, id(w)))
    uniq = {id(w): w for w in rows.values()}
    return list(uniq.values()), [t for t, _ in starts]


def replay(rows, starts, n=0, thresh=3600, floor_tl=True):
    """Pure. rows: [{"cls", "first", "last", "start", "hint"}]; starts: times of the start opportunities, in order.
    n = 0: no floor (today's order). -> {id(row): replay start time or None}."""
    order = sorted(rows, key=lambda w: w["first"])
    waiting, got, i, k = [], {}, 0, 0
    for t in starts:
        while i < len(order) and order[i]["first"] <= t:
            waiting.append(order[i])
            i += 1
        # a row that never started in reality leaves 60 s after its last ask
        waiting = [w for w in waiting if w["start"] is not None or w["last"] + 60 >= t]
        if not waiting:
            continue
        k += 1
        pick = None
        rel = [w for w in waiting if w["cls"] in RELEASE]
        if rel:
            pick = min(rel, key=lambda w: (w["cls"], w["first"]))
        elif n and k % n == 0:
            old = [w for w in waiting if t - w["first"] > thresh and (floor_tl or not is_tl(w["hint"]))]
            if old:
                pick = min(old, key=lambda w: w["first"])
        if pick is None:
            pick = min(waiting, key=lambda w: (w["cls"], w["first"]))
        got[id(pick)] = t
        waiting.remove(pick)
    return got


def is_tl(hint):
    import re
    return bool(re.search(r"check-tests-lane|(^|\s)l[0-9]tlg?[0-9]", hint or ""))


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))] if v else 0


def summarise(rows, got, a, b):
    """Waits of the rows that started inside [a, b] in this replay, and of those still waiting at b, by class group."""
    out = {}
    for name, test in (("class 2", lambda c: c == 2), ("class 3", lambda c: c == 3), ("class 5", lambda c: c == 5)):
        st = [(got[id(w)] - w["first"]) / 60.0 for w in rows if test(w["cls"]) and id(w) in got and a <= got[id(w)] <= b]
        left = [(min(b, w["last"] + 60) - w["first"]) / 60.0 for w in rows
                if test(w["cls"]) and id(w) not in got and w["first"] <= b and w["last"] + 60 >= a]
        out[name] = {"started": len(st), "median": q(st, .5), "p90": q(st, .9), "worst": max(st or [0]),
                     "unstarted": len(left), "unstarted_worst": max(left or [0]),
                     "unstarted_over_3h": sum(x > 180 for x in left)}
    return out


def when(s):
    if s.isdigit() and len(s) >= 9:
        return int(s)
    hh, mm = [int(x) for x in s.split(":")[:2]]
    now = time.time()
    d = time.gmtime(now)
    import calendar
    t = calendar.timegm((d.tm_year, d.tm_mon, d.tm_mday, hh, mm, 0))
    return t if t <= now + 60 else t - 86400


def main():
    a, b = when(sys.argv[1]), when(sys.argv[2])
    warm = float(sys.argv[3]) if len(sys.argv) > 3 else 6.0
    rows, starts = load(a - int(warm * 3600), b)
    z = lambda t: time.strftime("%d %b %H:%MZ", time.gmtime(t))
    cls = collections.Counter(w["cls"] for w in rows)
    print("Floor replay, %s to %s (warm-up from %s). Rows asking: %d by class %s; real starts in the warm-up and window: %d (%d in the window)"
          % (z(a), z(b), z(a - int(warm * 3600)), len(rows), dict(sorted(cls.items())), len(starts), sum(a <= t <= b for t in starts)))
    real = {id(w): w["start"] for w in rows if w["start"] is not None}
    print("%-26s | %-44s | %-44s | %s" % ("rule", "class 2: started, median / p90 / worst wait", "class 5: started, median / worst wait (min)", "class 5 unstarted at the end: n, worst, over 3 h"))
    def line(name, got):
        s = summarise(rows, got, a, b)
        c2, c5 = s["class 2"], s["class 5"]
        print("%-26s | %4d   %5.1f / %5.1f / %6.1f min             | %4d   %6.1f / %6.1f                         | %3d, %5.0f min, %d"
              % (name, c2["started"], c2["median"], c2["p90"], c2["worst"], c5["started"], c5["median"], c5["worst"],
                 c5["unstarted"], c5["unstarted_worst"], c5["unstarted_over_3h"]))
    line("as it really happened", real)
    line("replay, no floor", replay(rows, starts, 0))
    grid = [tuple(int(y) for y in x.split("/")) for x in os.environ.get("FLOOR_GRID", "8/60,6/60,4/60,4/90,4/120,3/120,6/120,4/150,2/120").split(",")]
    for n, th in grid:
        line("floor 1 in %d, over %d min" % (n, th), replay(rows, starts, n, th * 60))
    line("1 in 4, 120 min, no tl rows", replay(rows, starts, 4, 7200, floor_tl=False))


if __name__ == "__main__":
    main()
