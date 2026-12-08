#!/usr/bin/env python3
"""Whole-crate (full test-suite) rows and the cap on them (rr/TL-CAP, per host). Read-only.

Part 1, from the engine's decision log (it begins 06:32Z on 7 Dec): every row the picker itself reads as a full
test-suite row (its own hint test), with its first ask, its start or its last ask, and each ask's answer put in one
class: the cap (TL-CAP), class order (WAIT: head is ...), the pace (gap or charge), the load hold, other. Waiting time
is shared out by the number of asks in each class (a launcher asks about every 34 s).
Part 2, from the event store (rows from 3 Dec): full test-suite rows started and ended per day, their length, how many
ran at once on each host, and their results by step.

usage: tl_cap_census.py [hours=24]
"""
import collections
import json
import os
import re
import sqlite3
import sys
import time

STATE = os.path.expanduser(os.environ.get("TRAIN_V3_STATE", "~/train-v3"))
TL_HINT = re.compile(r'check-tests-lane|[ \t\n\r\f\v]l[0-9]tl[0-9]{4,6}[a-z]?[ \t\n\r\f\v]')   # the picker's own test (pick.py)
TL_TAG = re.compile(r'^(l[0-9]tl[0-9]|cover[0-9]+gf384|tl[a-z]?[0-9]|crall)')


def why(r):
    s = r.get("reason") or ""
    if r.get("rc") == 0:
        return "start"
    if "TL-CAP" in s:
        return "the cap (TL-CAP)"
    if s.startswith("WAIT: head is"):
        return "class order (not the head)"
    if "PACE" in s:
        return "the pace (gap or charge)"
    if "LOAD-HOLD" in s:
        return "the load hold"
    return "other"


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))] if v else 0


def part1(hours):
    now = time.time()
    a = now - hours * 3600
    rows = {}
    first_t = None
    with open(os.path.join(STATE, "sched-decisions.jsonl"), "rb") as fh:
        for ln in fh:
            if b"tl" not in ln and b"check-tests-lane" not in ln:
                continue
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            first_t = first_t or r.get("t")
            h = r.get("hint") or ""
            if not TL_HINT.search(" " + h + " "):
                continue
            t = r.get("t", 0)
            w = rows.get(h)
            if w is None or (w["start"] and t - w["last"] > 600):
                w = rows[h] = {"first": t, "last": t, "start": None, "asks": collections.Counter(), "cls": r.get("class"), "hint": h}
            w["last"] = t
            k = why(r)
            w["asks"][k] += 1
            if k == "start":
                w["start"] = t
    rs = [w for w in rows.values() if w["last"] >= a]
    z = lambda t: time.strftime("%d %b %H:%MZ", time.gmtime(t))
    started = [w for w in rs if w["start"] and w["start"] >= a]
    waiting = [w for w in rs if not w["start"] and now - w["last"] <= 120]
    gone = [w for w in rs if not w["start"] and now - w["last"] > 120]
    print("PART 1, the engine's log, last %g h (the log begins %s): full test-suite rows asking: %d; started %d; still asking %d; stopped asking without a start %d"
          % (hours, z(first_t) if first_t else "?", len(rs), len(started), len(waiting), len(gone)))
    waits = [(w["start"] - w["first"]) / 60.0 for w in started]
    print("  first ask to start, minutes: median %.0f, 90%% inside %.0f, worst %.0f" % (q(waits, .5), q(waits, .9), max(waits or [0])))
    tot = collections.Counter()
    mins = collections.Counter()
    for w in started + waiting + gone:
        n = sum(v for k, v in w["asks"].items() if k != "start")
        span = ((w["start"] or w["last"]) - w["first"]) / 60.0
        for k, v in w["asks"].items():
            if k != "start":
                tot[k] += v
                mins[k] += span * v / n if n else 0
    alla = sum(tot.values()) or 1
    allm = sum(mins.values()) or 1
    print("  what the asks were answered with, and the waiting shared out by it:")
    for k, v in tot.most_common():
        print("    %-28s %6d asks (%2.0f%%)   %6.0f row-minutes of waiting (%2.0f%%)" % (k, v, 100.0 * v / alla, mins[k], 100.0 * mins[k] / allm))
    capped = [w for w in started if w["asks"]["the cap (TL-CAP)"]]
    print("  started rows that were ever refused for the cap: %d of %d; their cap asks median %d (about %.0f min each at 34 s an ask)"
          % (len(capped), len(started), q([w["asks"]["the cap (TL-CAP)"] for w in capped], .5), q([w["asks"]["the cap (TL-CAP)"] for w in capped], .5) * 34 / 60.0))
    by = collections.Counter(w["cls"] for w in started)
    print("  started rows by class: %s; still asking by class: %s" % (dict(sorted(by.items(), key=str)), dict(sorted(collections.Counter(w["cls"] for w in waiting).items(), key=str))))
    for w in sorted(waiting, key=lambda w: w["first"]):
        n = sum(w["asks"].values())
        print("    waiting %4.0f min  class %s  %-34s asks: %s" % ((now - w["first"]) / 60.0, w["cls"], w["hint"].split()[0][:34] if "check-tests-lane" not in w["hint"] else re.search(r"cover\d+g\w+", w["hint"]).group(0) if re.search(r"cover\d+g\w+", w["hint"]) else w["hint"][:34],
                                                                         ", ".join("%s %d" % (k.split(" (")[0], v) for k, v in w["asks"].most_common())))


def part2():
    c = sqlite3.connect("file:" + os.path.join(STATE, "state.db") + "?mode=ro", uri=True, timeout=30)
    rows = [r for r in c.execute("select tag, host, started_at, ended_at, state, steps, notrun, rc from rows where started_at is not null") if TL_TAG.match(r[0])]
    now = int(time.time())
    day = lambda t: time.strftime("%d %b", time.gmtime(int(t)))
    per = collections.defaultdict(lambda: [0, 0, 0, []])
    for tag, host, st, en, state, steps, nr, rc in rows:
        per[day(st)][0] += 1
        if en:
            d = per[day(en)]
            d[1] += 1
            d[3].append((int(en) - int(st)) / 60.0)
            try:
                red = any(s and s[0] not in (0, "0") for s in json.loads(steps or "[]"))
            except ValueError:
                red = False
            d[2] += red
    print("PART 2, the event store: full test-suite rows by UTC day (started, ended, ended red by step, median and longest run in minutes)")
    for d in sorted(per, key=lambda x: time.strptime(x + " 2026", "%d %b %Y")):
        s, e, r, runs = per[d]
        print("    %s: started %3d  ended %3d  red %2d  run median %3.0f  longest %3.0f" % (d, s, e, r, q(runs, .5), max(runs or [0])))
    # how many ran at once, per host, minute by minute over the last 3 days
    a = now - 3 * 86400
    for host in ("worker_a", "worker_b"):
        ev = []
        for tag, h, st, en, state, steps, nr, rc in rows:
            if h != host:
                continue
            s, e = max(int(st), a), min(int(en or now), now)
            if e > s:
                ev += [(s, 1), (e, -1)]
        ev.sort()
        cur, last, at = 0, a, collections.Counter()
        for t, dlt in ev:
            at[cur] += t - last
            cur += dlt
            last = t
        at[cur] += now - last
        tot = sum(at.values()) or 1
        print("    %s, share of the last 3 days with N full test-suite rows running: %s" % (host, "  ".join("%d: %.0f%%" % (n, 100.0 * at[n] / tot) for n in sorted(at))))
    return rows


if __name__ == "__main__":
    part1(float(sys.argv[1]) if len(sys.argv) > 1 else 24.0)
    part2()
