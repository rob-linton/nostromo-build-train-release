#!/usr/bin/env python3
"""Launches per merged change: where the train's row launches go, ranked by row-minutes. Read-only.

The observer's first item after the release 38 tag (8 Dec 2026): about 100 launches an hour arrive and 75 start, so the
queue never drains; before any picker change, count what is launched per merged change and which launches bought
nothing. For every change merged in the window, every row the store holds for it is put in one class:

  final     ran on the head that merged
  earlier   ran on a head the author later replaced (its result could not sign the merge)
  union     the combined check on the trial merge commit (one or more per merge attempt)
  other     ran on a commit that is neither (a merge-train trial, a re-based copy)
  never     in the store and never started

The store holds a row from the moment it is queued on a slot, so a launch whose launcher gave up while waiting for the
picker is NOT here: those are counted from the launchers' own SKIP lines (skip_census.py).

usage: launch_census.py [hours=24] [--json]
"""
import collections
import json
import os
import sqlite3
import sys
import time

STATE = os.path.expanduser(os.environ.get("TRAIN_STATE", "~/train-v3"))


def klass(row, merged_head, old_heads=(), moves_from=0):
    """Pure. row: dict with sha, kind, started_at. -> final | earlier | union | other | never.
    A union row runs on the trial merge commit, never on the change's own head, so it has its own class; a row on a
    commit that is neither the merged head nor a head the change ever had (a merge-train trial, a re-based copy) is
    "other" rather than guessed at."""
    if not row.get("started_at"):
        return "never"
    if row.get("kind") == "union":
        return "union"
    sha = row.get("sha") or ""
    same = lambda h: bool(h and sha) and (h.startswith(sha) or sha.startswith(h))
    if same(merged_head):
        return "final"
    if any(same(h) for h in old_heads):
        return "earlier"
    if moves_from and int(row["started_at"]) < moves_from:
        return "earlier"          # before the store recorded head moves: a commit that is not the merged head was a head then
    return "other"


def red(steps):
    try:
        return any(s and s[0] not in (0, "0") for s in json.loads(steps or "[]"))
    except (ValueError, TypeError, IndexError):
        return False


def census(c, a, b):
    merged = {}
    for pr, head, base in c.execute("select pr, head, base from changes where state='MERGED' and closed_seen between ? and ?", (a, b)):
        merged[str(pr)] = (head or "", base or "")
    out = {"window": [a, b], "merged": len(merged), "per_change": {}, "by_class": collections.defaultdict(lambda: [0, 0.0]),
           "by_kind_class": collections.defaultdict(lambda: [0, 0.0]), "by_stem": collections.defaultdict(lambda: [0, 0.0, 0, 0.0])}
    if not merged:
        return out
    old = collections.defaultdict(set)
    left = {}                                    # (pr, head) -> when the change moved off that head
    for pr, oh, nh, t in c.execute("select pr, old_head, new_head, seen_at from head_moves"):
        if str(pr) in merged:
            old[str(pr)].update(h for h in (oh, nh) if h and h != merged[str(pr)][0])
            if oh:
                left[(str(pr), oh)] = min(t, left.get((str(pr), oh), t))
    moves_from = (c.execute("select min(seen_at) from head_moves").fetchone()[0] or 0)
    out["moves_from"] = moves_from
    out["earlier_when"] = collections.defaultdict(lambda: [0, 0.0])   # done before the move | minutes run after it | started after it | move not on record
    out["repeat"] = [0, 0.0]                                          # a row type run again on the SAME head: rows and minutes past the first
    seen_stem = collections.defaultdict(list)
    cols = "tag, pr, sha, stem, kind, launched_at, started_at, ended_at, state, steps"
    for r in c.execute("select %s from rows where pr is not null" % cols):
        d = dict(zip(cols.split(", "), r))
        pr = str(d["pr"])
        if pr not in merged:
            continue
        k = klass(d, merged[pr][0], old[pr], moves_from)
        mins = 0.0
        if d["started_at"]:
            mins = max(0, int(d["ended_at"] or b) - int(d["started_at"])) / 60.0
        pc = out["per_change"].setdefault(pr, {"base": merged[pr][1], "launched": 0, "final": 0, "earlier": 0, "union": 0, "other": 0, "never": 0,
                                               "min_final": 0.0, "min_earlier": 0.0, "min_union": 0.0, "min_other": 0.0, "heads": set(), "red_final": 0})
        pc["launched"] += 1
        pc[k] += 1
        if d["sha"] and k in ("final", "earlier"):
            pc["heads"].add(d["sha"][:8])
        if k != "never":
            pc["min_" + k] += mins
        if k == "final" and red(d["steps"]):
            pc["red_final"] += 1
        if k == "earlier":
            mv = next((t for (p_, h), t in left.items() if p_ == pr and d["sha"] and (h.startswith(d["sha"]) or d["sha"].startswith(h))), None)
            st_, en_ = int(d["started_at"]), int(d["ended_at"] or b)
            ew = out["earlier_when"]
            if mv is None:
                ew["move not on record"][0] += 1; ew["move not on record"][1] += mins
            elif st_ >= mv:
                ew["started after the head had moved"][0] += 1; ew["started after the head had moved"][1] += mins
            elif en_ > mv:
                ew["running when the head moved"][0] += 1
                ew["running when the head moved"][1] += (mv - st_) / 60.0
                ew["  of which minutes run after the move"][1] += (en_ - mv) / 60.0
            else:
                ew["finished before the head moved"][0] += 1; ew["finished before the head moved"][1] += mins
        if k in ("final", "earlier") and d["sha"]:
            seen_stem[(pr, d["sha"][:8], d["stem"])].append(mins)
        out["by_class"][k][0] += 1
        out["by_class"][k][1] += mins
        out["by_kind_class"][(d["kind"] or "?", k)][0] += 1
        out["by_kind_class"][(d["kind"] or "?", k)][1] += mins
        st = out["by_stem"][(d["kind"] or "?") + " " + (d["stem"] or "?")]
        st[0] += 1
        st[1] += mins
        if k in ("earlier", "other"):
            st[2] += 1
            st[3] += mins
    for v in seen_stem.values():
        if len(v) > 1:
            out["repeat"][0] += len(v) - 1
            out["repeat"][1] += sum(v) - max(v)
    return out


def pct(n, d):
    return "%.0f%%" % (100.0 * n / d) if d else "-"


def med(v):
    v = sorted(v)
    return v[len(v) // 2] if v else 0


def main():
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    hours = float(args[0]) if args else 24.0
    now = int(time.time())
    c = sqlite3.connect("file:" + os.path.join(STATE, "state.db") + "?mode=ro", uri=True, timeout=30)
    o = census(c, now - int(hours * 3600), now)
    pcs = o["per_change"]
    if "--json" in sys.argv:
        print(json.dumps({"window": o["window"], "merged": o["merged"],
                          "per_change": {k: dict(v, heads=sorted(v["heads"])) for k, v in pcs.items()}}, indent=1))
        return
    z = lambda t: time.strftime("%d %b %H:%MZ", time.gmtime(t))
    print("Launches per merged change, %s to %s (%.0f h). Read-only, from the event store." % (z(o["window"][0]), z(o["window"][1]), hours))
    print("Changes merged in the window: %d; with at least one row in the store: %d" % (o["merged"], len(pcs)))
    tl = sum(v[0] for v in o["by_class"].values())
    tm = sum(v[1] for v in o["by_class"].values())
    print("Rows launched for them: %d; row-minutes run: %.0f (%.1f row-hours)" % (tl, tm, tm / 60))
    for k in ("final", "earlier", "union", "other", "never"):
        n, m = o["by_class"][k]
        print("  %-8s %5d rows (%s)  %7.0f row-min (%s)" % (k, n, pct(n, tl), m, pct(m, tm)))
    em = o["by_class"]["earlier"][1]
    print("Rows on a replaced head, by when the head moved (rows, row-minutes; head moves are on record from %s):" % z(o.get("moves_from", 0)))
    for k in ("finished before the head moved", "running when the head moved", "  of which minutes run after the move", "started after the head had moved", "move not on record"):
        n, m = o["earlier_when"][k]
        print("  %-38s %4s %7.0f min (%s of replaced-head minutes)" % (k, n or "", m, pct(m, em)))
    print("The same row type run again on the same head: %d extra rows, %.0f row-min past the longest run of each" % tuple(o["repeat"]))
    L = [v["launched"] for v in pcs.values()]
    print("Per merged change: launches median %d, nine in ten at or under %d, most %d; heads tested median %d, most %d"
          % (med(L), sorted(L)[int(len(L) * 0.9)] if L else 0, max(L or [0]), med([len(v["heads"]) for v in pcs.values()]), max([len(v["heads"]) for v in pcs.values()] or [0])))
    by_base = collections.defaultdict(lambda: [0, 0, 0.0, 0.0])
    for v in pcs.values():
        bb = by_base["main" if v["base"] == "main" else v["base"]]
        bb[0] += 1; bb[1] += v["launched"]; bb[2] += v["min_final"]; bb[3] += v["min_earlier"]
    for base, (n, l, mf, me) in sorted(by_base.items(), key=lambda x: -x[1][1]):
        print("  base %-28s %3d changes  %5d launches (%.0f each)  final %6.0f min  earlier heads %6.0f min (%s of its minutes)"
              % (base[:28], n, l, l / n, mf, me, pct(me, mf + me)))
    hb = collections.Counter(min(len(v["heads"]), 6) for v in pcs.values())
    print("Changes by number of heads that had rows: " + ", ".join("%s%d: %d" % ("" if k < 6 else ">=", k, hb[k]) for k in sorted(hb)))
    one = [v for v in pcs.values() if len(v["heads"]) <= 1]
    many = [v for v in pcs.values() if len(v["heads"]) > 1]
    for name, grp in (("one head", one), ("more than one", many)):
        if grp:
            print("  %-14s %3d changes: rows each median %d; minutes each median %.0f"
                  % (name, len(grp), med([v["launched"] for v in grp]), med([v["min_final"] + v["min_earlier"] + v["min_union"] + v["min_other"] for v in grp])))
    U = [v["union"] for v in pcs.values()]
    print("Union rows per merged change: median %d, most %d" % (med(U), max(U or [0])))
    print("By kind and class (rows, row-minutes):")
    kinds = sorted({k for k, _ in o["by_kind_class"]}, key=lambda k: -sum(o["by_kind_class"][(k, x)][1] for x in ("final", "earlier", "union", "other")))
    for k in kinds:
        f, e, u, ot = (o["by_kind_class"][(k, x)] for x in ("final", "earlier", "union", "other"))
        print("  %-10s final %4d / %6.0f   earlier %4d / %6.0f   union %3d / %5.0f   other commit %3d / %5.0f" % (k, f[0], f[1], e[0], e[1], u[0], u[1], ot[0], ot[1]))
    print("Row types that spent the most minutes off the merged head (a replaced head, or another commit):")
    for stem, (n, m, wn, wm) in sorted(o["by_stem"].items(), key=lambda x: -x[1][3])[:12]:
        print("  %-44s %4d rows %6.0f min in all;  not on the merged head: %4d rows %6.0f min (%s)" % (stem[:44], n, m, wn, wm, pct(wm, m)))
    print("Changes with the most row-minutes on replaced heads:")
    for pr, v in sorted(pcs.items(), key=lambda x: -x[1]["min_earlier"])[:10]:
        print("  #%s base %-22s heads %2d  rows %3d  final %4.0f min  earlier %5.0f min  union rows %2d (%3.0f min)"
              % (pr, v["base"][:22], len(v["heads"]), v["launched"], v["min_final"], v["min_earlier"], v["union"], v["min_union"]))


if __name__ == "__main__":
    main()
