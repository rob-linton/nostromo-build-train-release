#!/usr/bin/env python3
"""A host's load figure against the cores its slot rows really used, minute by minute. Read-only.

Cores: ~/train-v3/row-cpu-history.jsonl (the event recorder's per-row CPU seconds, kept from 22:42Z on 7 Dec), summed
over every row on the host in the minute. Load and CPU pressure: the engine's own readings in its decision lines.
Only minutes from <since> on are used, so that every row running in the minute is in the history.
A load well above about 1.8 times the cores the slot rows used means work outside the slots (the offload route, host
reads) or threads waiting on disk, not slot rows waiting for a CPU.

usage: load_vs_cores.py [since HH:MM UTC, default 22:45 of 7 Dec]
"""
import calendar
import collections
import json
import os
import sqlite3
import sys
import time

STATE = os.path.expanduser(os.environ.get("TRAIN_V3_STATE", "~/train-v3"))


def main():
    since = calendar.timegm((2026, 12, 7, 22, 45, 0))
    if len(sys.argv) > 1:
        hh, mm = [int(x) for x in sys.argv[1].split(":")]
        d = time.gmtime()
        since = calendar.timegm((d.tm_year, d.tm_mon, d.tm_mday, hh, mm, 0))
        since = since if since <= time.time() else since - 86400
    c = sqlite3.connect("file:" + os.path.join(STATE, "state.db") + "?mode=ro", uri=True, timeout=30)
    host = {t: h for t, h in c.execute("select tag, host from rows where host is not null")}
    ser = collections.defaultdict(list)
    for ln in open(os.path.join(STATE, "row-cpu-history.jsonl")):
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        ser[r["tag"]].append((r["t"], r["cpu_s"]))
    cores, nrows = collections.defaultdict(float), collections.Counter()
    for tag, s in ser.items():
        h = host.get(tag)
        if not h:
            continue
        s = sorted(set(s))
        for a, b in zip(s, s[1:]):
            if 30 <= b[0] - a[0] <= 150 and b[1] >= a[1] and b[0] >= since:
                cores[(h, b[0] // 60)] += (b[1] - a[1]) / (b[0] - a[0])
                nrows[(h, b[0] // 60)] += 1
    load, psi = collections.defaultdict(list), collections.defaultdict(list)
    path = os.path.join(STATE, "sched-decisions.jsonl")
    with open(path, "rb") as fh:
        fh.seek(0, 2)
        fh.seek(max(0, fh.tell() - (90 << 20)))
        fh.readline()
        for ln in fh:
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("t", 0) < since:
                continue
            for h, v in (((r.get("place") or {}).get("hosts")) or {}).items():
                if isinstance(v.get("load1"), (int, float)):
                    load[(h, r["t"] // 60)].append((v["load1"], v.get("load5") or 0))
            for h, v in (r.get("psi") or {}).items():
                if v and len(v) > 1 and v[1] is not None:
                    psi[(h, r["t"] // 60)].append(v[1])
    pts = []
    for k in cores:
        if k in load:
            pts.append((k[0], k[1], sum(x[0] for x in load[k]) / len(load[k]), sum(x[1] for x in load[k]) / len(load[k]), cores[k], nrows[k],
                        (sum(psi[k]) / len(psi[k])) if psi.get(k) else None))
    q = lambda v, p: sorted(v)[min(len(v) - 1, int(len(v) * p))] if v else float("nan")
    z = lambda t: time.strftime("%d %b %H:%MZ", time.gmtime(t))
    print("Load against cores used by slot rows, host-minutes since %s: %d" % (z(since), len(pts)))
    print("  1-minute load | host-minutes | cores used by the slot rows: median (10th to 90th pct) | load per core used, median | CPU pressure 60 s, median")
    for lo, hi in ((0, 40), (40, 60), (60, 80), (80, 96), (96, 400)):
        b = [x for x in pts if lo <= x[2] < hi]
        if not b:
            continue
        cs = [x[4] for x in b]
        ratio = [x[2] / x[4] for x in b if x[4] > 1]
        ps = [x[6] for x in b if x[6] is not None]
        print("    %3d to %-4s %4d   %5.1f (%4.1f to %5.1f)   %4.2f   %s" % (lo, hi if hi < 400 else "up", len(b), q(cs, .5), q(cs, .1), q(cs, .9), q(ratio, .5), ("%.1f%%" % q(ps, .5)) if ps else "-"))
    allr = [x[2] / x[4] for x in pts if x[4] > 1]
    print("  over all: load per core used by slot rows, median %.2f (10th to 90th pct %.2f to %.2f); cores used by slot rows, median %.1f of 96, 90th pct %.1f, highest %.1f"
          % (q(allr, .5), q(allr, .1), q(allr, .9), q([x[4] for x in pts], .5), q([x[4] for x in pts], .9), max(x[4] for x in pts)))
    f5 = [x for x in pts if 44 <= x[3] <= 52]
    print("  at a 5-minute load of 44 to 52 (the level the picker holds, %d host-minutes): cores used by slot rows median %.1f (%.0f%% of the host)" % (len(f5), q([x[4] for x in f5], .5), 100 * q([x[4] for x in f5], .5) / 96))
    print("  the hottest host-minutes:")
    for x in sorted(pts, key=lambda x: -x[2])[:8]:
        print("    %s %s  load %5.1f  slot rows used %4.1f cores (%2d rows)  load per core %.1f  pressure %s" % (x[0], z(x[1] * 60), x[2], x[4], x[5], x[2] / max(x[4], .1), ("%.0f%%" % x[6]) if x[6] is not None else "-"))


if __name__ == "__main__":
    main()
