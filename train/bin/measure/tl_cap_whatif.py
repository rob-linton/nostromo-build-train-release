#!/usr/bin/env python3
"""What the cap on full test-suite rows (rr/TL-CAP, per host) costs and protects. Read-only.

A. Reds against how many ran together (event store, rows from 3 Dec): for every ended full test-suite row, the most such
   rows resident on its host at any moment of its run, and whether it ended red by step.
B. The CPU a full test-suite row uses minute by minute (~/train-v3/row-cpu-history.jsonl, kept from 22:42Z on 7 Dec):
   its profile from its start, and what N of them at once add to a host (10,000 random draws of N rows at random
   phases of the measured profiles).
C. A replay of the engine's log (from 06:32Z on 7 Dec) under a cap of 5, 8 and 10 a host: each row keeps the waiting
   it really had for every reason but the cap, then takes a place when one is free; it holds the place for its real
   run (105 minutes when the run is not on record).

usage: tl_cap_whatif.py
"""
import collections
import json
import os
import random
import re
import sqlite3
import time

STATE = os.path.expanduser(os.environ.get("TRAIN_V3_STATE", "~/train-v3"))
TL_HINT = re.compile(r'check-tests-lane|[ \t\n\r\f\v]l[0-9]tl[0-9]{4,6}[a-z]?[ \t\n\r\f\v]')
TL_TAG = re.compile(r'^(l[0-9]tl[0-9]|cover[0-9]+gf384|crall)')


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * p))] if v else 0


def store_rows():
    c = sqlite3.connect("file:" + os.path.join(STATE, "state.db") + "?mode=ro", uri=True, timeout=30)
    out = []
    for tag, host, st, en, steps, stem in c.execute("select tag, host, started_at, ended_at, steps, stem from rows where started_at is not null"):
        if TL_TAG.match(tag):
            try:
                stp = json.loads(steps or "[]")
            except ValueError:
                stp = []
            out.append({"tag": tag, "host": host, "st": int(st), "en": int(en) if en else None, "stem": stem,
                        "red": any(s and s[0] not in (0, "0") for s in stp), "steps": stp})
    return out


def part_a(rows):
    now = int(time.time())
    by_host = collections.defaultdict(list)
    for r in rows:
        by_host[r["host"]].append(r)
    agg = collections.defaultdict(lambda: [0, 0, []])
    for r in rows:
        if not r["en"]:
            continue
        pts = sorted({r["st"]} | {o["st"] for o in by_host[r["host"]] if r["st"] <= o["st"] <= r["en"]})
        mx = max(sum(1 for o in by_host[r["host"]] if o["st"] <= t < (o["en"] or now)) for t in pts)
        b = "1 to 5" if mx <= 5 else ("6 or 7" if mx <= 7 else "8 or more")
        agg[b][0] += 1
        agg[b][1] += r["red"]
        agg[b][2].append((r["en"] - r["st"]) / 60.0)
    print("A. Ended full test-suite rows by the most that were resident on their host during their run (3 Dec to now):")
    for b in ("1 to 5", "6 or 7", "8 or more"):
        n, red, runs = agg[b]
        print("     %-9s rows %4d   red by step %3d (%s)   run median %3.0f min, 90%% inside %3.0f" % (b, n, red, ("%.0f%%" % (100.0 * red / n)) if n else "-", q(runs, .5), q(runs, .9)))


def part_b():
    path = os.path.join(STATE, "row-cpu-history.jsonl")
    ser = collections.defaultdict(list)
    try:
        for ln in open(path):
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if TL_TAG.match(r["tag"]):
                ser[r["tag"]].append((r["t"], r["cpu_s"]))
    except OSError:
        print("B. no per-minute CPU history yet")
        return None
    prof = {}
    for tag, s in ser.items():
        s = sorted(set(s))
        cores = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(s, s[1:]) if 30 <= b[0] - a[0] <= 150 and b[1] >= a[1]]
        if len(cores) >= 20:
            prof[tag] = cores
    allc = [x for v in prof.values() for x in v]
    if not allc:
        print("B. too little per-minute CPU history for full test-suite rows yet")
        return None
    print("B. Cores a full test-suite row uses, minute by minute (%d rows, %d row-minutes sampled since the history began):" % (len(prof), len(allc)))
    print("     mean %.1f; median %.1f; 90%% of minutes at or under %.1f; 99%% at or under %.1f; highest minute %.1f; minutes over 10 cores: %.0f%%"
          % (sum(allc) / len(allc), q(allc, .5), q(allc, .9), q(allc, .99), max(allc), 100.0 * sum(x > 10 for x in allc) / len(allc)))
    random.seed(7)
    tags = list(prof)
    print("     N rows at once on one host, each at a random minute of a measured profile (10,000 draws): cores used by the N rows together")
    for n in (5, 8, 10):
        sums = sorted(sum(random.choice(prof[random.choice(tags)]) for _ in range(n)) for _ in range(10000))
        print("       N=%2d: mean %5.1f   90%% of the time at or under %5.1f   99%% at or under %5.1f   highest drawn %5.1f" % (n, sum(sums) / len(sums), sums[9000], sums[9900], sums[-1]))
    return prof


def part_c(rows):
    by_stem = {}
    for r in rows:
        if r["en"]:
            by_stem.setdefault(r["stem"], []).append((r["st"], r["en"] - r["st"]))
    asks = {}
    with open(os.path.join(STATE, "sched-decisions.jsonl"), "rb") as fh:
        for ln in fh:
            if b"tl" not in ln and b"check-tests-lane" not in ln:
                continue
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            h = r.get("hint") or ""
            if not TL_HINT.search(" " + h + " "):
                continue
            t = r["t"]
            w = asks.get(h)
            if w is None or (w["start"] and t - w["last"] > 600):
                w = asks[h] = {"first": t, "last": t, "start": None, "cap": 0, "other": 0, "hint": h}
            w["last"] = t
            if r.get("rc") == 0:
                w["start"] = t
            elif "TL-CAP" in (r.get("reason") or ""):
                w["cap"] += 1
            else:
                w["other"] += 1
    now = time.time()
    items = []
    for w in asks.values():
        stem = (re.search(r"cover\d+g\w+", w["hint"]) or re.match(r"\s*(\S+)", w["hint"])).group(0).strip()
        run = 105 * 60
        if w["start"]:
            near = [d for st, d in by_stem.get(stem, []) if abs(st - w["start"]) < 300]
            run = near[0] if near else run
        gave_up = (not w["start"]) and now - w["last"] > 120
        items.append({"ready": w["first"] + 34 * w["other"], "first": w["first"], "run": run, "real": w["start"], "last": w["last"], "gave_up": gave_up})
    items.sort(key=lambda x: x["ready"])
    print("C. Replay of the engine's log (%d full test-suite rows since %s). Each keeps its real waiting for everything but the cap." % (len(items), time.strftime("%d %b %H:%MZ", time.gmtime(min(i["first"] for i in items)))))
    print("     %-12s %-8s %-28s %-22s %s" % ("cap a host", "started", "wait: median / 90% / worst", "left without a start", "most running at once (both hosts)"))
    for cap in (5, 8, 10):
        free_at = []                     # end times of rows holding a place
        waits, lost, peak = [], 0, 0
        for it in items:
            t = it["ready"]
            free_at = sorted(free_at)
            running = [e for e in free_at if e > t]
            if len(running) >= 2 * cap:
                t = sorted(running)[len(running) - 2 * cap]        # when enough places have freed
                running = [e for e in free_at if e > t]
            if t - it["first"] > 272 * 60 or (it["gave_up"] and t > it["last"] + 60):
                lost += 1                                           # its launcher would have given up first
                continue
            free_at = running + [t + it["run"]]
            peak = max(peak, len(free_at))
            waits.append((t - it["first"]) / 60.0)
        print("     %-12d %-8d %5.0f / %5.0f / %5.0f min        %-22d %d" % (cap, len(waits), q(waits, .5), q(waits, .9), max(waits or [0]), lost, peak))
    real = [(i["real"] - i["first"]) / 60.0 for i in items if i["real"]]
    print("     as it really happened: started %d, wait median %.0f / 90%% inside %.0f / worst %.0f min; left without a start %d"
          % (len(real), q(real, .5), q(real, .9), max(real or [0]), sum(i["gave_up"] for i in items)))


if __name__ == "__main__":
    rows = store_rows()
    part_a(rows)
    part_b()
    part_c(rows)
