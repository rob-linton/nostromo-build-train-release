#!/usr/bin/env python3
"""census.py [hours]: what the train's row time is spent ON, from the event store. Read-only.

The plan of 6 Dec was built from how the train behaves (waits, stops, load, time on replaced commits) and not from what
its rows run. The operator's question that evening ("why are we still running full suite tests after I directed that
you test only what has changed") could not be answered from the plan. This is the table that answers that kind of
question: every slot-hour by the step that used it, how it was launched, and whether it costs more on changes that do
not target main (a sign that the step measures "what changed" against the wrong base).

Table 1: row time by the row's first step (a row's time is counted once, under its first step).
Table 2: single-step rows only, the same step on main-based changes against changes with another base branch.
"""
import collections
import json
import os
import re
import sqlite3
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import trainlib as T  # noqa: E402


def med(v):
    v = sorted(v)
    return v[len(v) // 2] if v else 0.0


def main():
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 24.0
    c = sqlite3.connect("file:%s?mode=ro" % os.path.join(T.STATE, "state.db"), uri=True)
    now = time.time()
    t0 = now - hours * 3600
    base = {r[0]: r[1] for r in c.execute("select pr, base from changes")}
    rows = c.execute("select tag, kind, pr, started_at, ended_at, steps, script from rows where started_at >= ?", (t0,)).fetchall()
    tot = sum(max(0, (r[4] or now) - r[3]) for r in rows)
    if not rows or not tot:
        print("no rows in the window")
        return 0
    agg = collections.defaultdict(lambda: {"n": 0, "s": 0.0, "red": 0, "m": [], "by": collections.Counter(), "nm": 0.0})
    single = collections.defaultdict(lambda: collections.defaultdict(list))
    by_base = collections.Counter()
    nosteps = 0
    for tag, kind, pr, st, en, steps, script in rows:
        run = max(0, (en or now) - st)
        try:
            sl = json.loads(steps) if steps else []
        except ValueError:
            sl = []
        labels = [x[1] for x in sl if isinstance(x, list) and len(x) > 1]
        b = base.get(pr)
        cls = "main" if b == "main" else ("not main" if b else "unknown")
        by_base[cls] += run
        if len(labels) == 1:
            single[re.sub(r"\[[^\]]*\]", "[..]", labels[0])][cls].append(run / 60)
        if not labels:
            nosteps += 1
            labels = ["(no step recorded: %s)" % os.path.basename(script or "?")]
        lab = labels[0] if len(labels) == 1 else "%s (+%d more steps)" % (labels[0], len(labels) - 1)
        lab = re.sub(r"\[[^\]]*\]", "[..]", lab)
        a = agg[lab]
        a["n"] += 1
        a["s"] += run
        a["m"].append(run / 60)
        a["by"][kind] += 1
        a["red"] += any(isinstance(x, list) and x and x[0] != 0 for x in sl)
        if cls == "not main":
            a["nm"] += run
    print("CENSUS last %g h (to %s): %d rows, %.0f slot-hours; %d rows with no step recorded" % (
        hours, time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(now)), len(rows), tot / 3600, nosteps))
    print("row time by the base branch of the row's change: " + "; ".join(
        "%s %.0f h (%.0f%%)" % (k, v / 3600, 100 * v / tot) for k, v in by_base.most_common()))
    print()
    print("| what the row ran (first step) | rows | slot-hours | share | median min | rows with a red step | launched as | share of its time on changes not based on main |")
    print("|---|---|---|---|---|---|---|---|")
    cum = 0.0
    for lab, a in sorted(agg.items(), key=lambda kv: -kv[1]["s"])[:24]:
        cum += a["s"]
        print("| %s | %d | %.1f | %.1f%% | %.1f | %d | %s | %.0f%% |" % (
            lab[:70], a["n"], a["s"] / 3600, 100 * a["s"] / tot, med(a["m"]), a["red"],
            ", ".join("%s %d" % kv for kv in a["by"].most_common(3)), 100 * a["nm"] / a["s"] if a["s"] else 0))
    print()
    print("_the 24 largest are %.0f%% of row time; %d distinct first steps_" % (100 * cum / tot, len(agg)))
    print()
    print("| single-step rows: the step | main: rows | median min | slot-hours | not main: rows | median min | slot-hours | not-main median / main median |")
    print("|---|---|---|---|---|---|---|---|")
    out = []
    for lab, d in single.items():
        a, b = d.get("main", []), d.get("not main", [])
        if len(a) >= 5 and len(b) >= 5:
            out.append((sum(a) + sum(b), lab, a, b))
    for _, lab, a, b in sorted(out, reverse=True)[:16]:
        ratio = med(b) / med(a) if med(a) else 0
        print("| %s | %d | %.1f | %.1f | %d | %.1f | %.1f | %.1fx%s |" % (
            lab[:60], len(a), med(a), sum(a) / 60, len(b), med(b), sum(b) / 60, ratio, " **WIDER**" if ratio >= 1.5 else ""))
    print()
    print("_a ratio well over 1 means the step does more work for a change that does not target main: check which base it measures against_")
    cpu_table(c, now)
    return 0


TL_TAG = re.compile(r"(^|[^a-z])l\dtl\d|^cover\d+gf384")


def cpu_table(c, now):
    """Table 3: CPU time, not slot time. The store keeps the last reading of each row's CPU seconds (its process tree,
    waited-for children included, read on the host once a round while it runs; table row_cpu_last, kept from 6 Dec
    13:3xZ on). A slot-hour of one kind of row is not the same load as a slot-hour of another: this is the share of the
    CPU that the hosts' load figure is made of. Rows read for under 5 minutes are left out; a row that ran for under a
    minute may never have been read."""
    try:
        got = c.execute("select c.tag, c.t, c.cpu_s, r.started_at, r.steps from row_cpu_last c join rows r on r.tag = c.tag "
                        "where r.started_at is not null and c.cpu_s is not null").fetchall()
    except sqlite3.Error:
        return
    agg = {}
    first = None
    for tag, t, cpu, s, steps in got:
        el = t - s
        if el < 300:
            continue
        first = t if first is None else min(first, s)
        try:
            st = json.loads(steps or "[]")
        except ValueError:
            st = []
        lab = st[0][1] if st and len(st[0]) > 1 else None
        if lab == "T:check-tests-lane" or (lab is None and TL_TAG.search(tag)):
            k = "the full test-suite check (T:check-tests-lane, or a row tagged as one with no step read yet)"
        elif lab is None:
            k = "no step read yet"
        else:
            k = "every other step"
        a = agg.setdefault(k, [0.0, 0.0, 0])
        a[0] += cpu
        a[1] += el
        a[2] += 1
    tot = sum(a[0] for a in agg.values())
    if not tot:
        return
    print()
    print("| CPU time by kind of row (rows with a CPU reading) | rows | CPU-hours | share of CPU | row-hours | share of row-hours | mean cores per row |")
    print("|---|---|---|---|---|---|---|")
    th = sum(a[1] for a in agg.values())
    for k, a in sorted(agg.items(), key=lambda x: -x[1][0]):
        print("| %s | %d | %.1f | %.0f%% | %.1f | %.0f%% | %.1f |" % (k, a[2], a[0] / 3600, 100 * a[0] / tot, a[1] / 3600, 100 * a[1] / th, a[0] / a[1]))
    print()
    print("_n=%d rows read on the hosts while running (one figure per row: its last reading); CPU seconds are the row's process tree's user and system time from its start_" % sum(a[2] for a in agg.values()))


if __name__ == "__main__":
    sys.exit(main())
