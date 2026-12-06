#!/usr/bin/env python3
"""report.py: the build train's tables from the v3 state store and event log (WP2). Reads only.

usage: report.py [--since <hours>] [--json]          (default: the last 24 hours)

Every table states its n and its window. A table with nothing to show prints "no data yet": nothing is estimated.
Times are UTC. Sources: the events table (a mirror of events/YYYY-MM-DD.jsonl) and the tables rows, changes,
head_moves, unions, refusals in <TRAIN_V3_STATE>/state.db.
"""
import argparse
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import trainlib as T   # noqa: E402

# ---- cost: the one place to edit -------------------------------------------------------------------------------------
COST = {
    "usd_per_host_month": 5182,       # one build host, all in (compute + disk), USD per month
    "of_which_disk_usd": 1098,        # the disk part of the line above; it is paid whether the host runs or is stopped
    "hours_per_month": 730,
}
# ----------------------------------------------------------------------------------------------------------------------

NO_DATA = "no data yet"
KILLED_RC = (137, 143)


def q(c, sql, args=()):
    """A query that returns [] when the store or the table does not exist yet."""
    if c is None:
        return []
    try:
        return c.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []


def ev(c, kind, t0=0, t1=None):
    out = []
    for r in q(c, "SELECT t, subject, data FROM events WHERE kind=? AND t>=? AND t<=? ORDER BY t, id", (kind, t0, t1 or 1 << 62)):
        try:
            d = json.loads(r["data"] or "{}")
        except ValueError:
            d = {}
        d["t"], d["subject"] = r["t"], r["subject"]
        out.append(d)
    return out


def pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def fmt(x, nd=0):
    if x is None:
        return "-"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def mins(a, b):
    return (b - a) / 60.0 if a is not None and b is not None and b >= a else None


def stats_row(label, xs, nd=0):
    xs = [x for x in xs if x is not None]
    return [label, len(xs), fmt(pct(xs, 50), nd), fmt(pct(xs, 90), nd), fmt(max(xs) if xs else None, nd)]


def section(title, header, rows, note, extra=None):
    return {"title": title, "header": header, "rows": rows, "note": note, "extra": extra or []}


# ---- sections --------------------------------------------------------------------------------------------------------

def merges_in(c, t0, t1):
    seen, out = set(), []
    for m in ev(c, "merge.merged", t0, t1):
        k = (m["subject"], m.get("sha"))
        if k in seen:
            continue
        seen.add(k)
        m["pr"] = int(m["subject"])
        out.append(m)
    return out


def s_merges(c, t0, t1, win, merges):
    by = {}
    for m in merges:
        by[m.get("target") or "?"] = by.get(m.get("target") or "?", 0) + 1
    rows = [[k, v] for k, v in sorted(by.items(), key=lambda kv: -kv[1])]
    return section("Merges per target", ["target", "merges"], rows, f"n={len(merges)} merges; {win}; source: merge.merged events")


def s_lead(c, t0, t1, win, merges):
    enters = {}
    for e in ev(c, "queue.enter"):
        enters.setdefault(int(e["subject"]), []).append(e)
    signs = {}
    for s in ev(c, "signer.verdict"):
        if s.get("verdict") == "SIGN":
            k = (int(s["subject"]), (s.get("head") or "")[:8])
            signs[k] = min(signs.get(k, s["t"]), s["t"])
    held = {}
    for r in q(c, "SELECT pr, MIN(first_seen) AS f FROM refusals WHERE reason='hold-label' GROUP BY pr"):
        held[r["pr"]] = r["f"]
    q2m, s2m, unknown_entry = [], [], 0
    for m in merges:
        h8 = (m.get("head8") or "")[:8]
        es = [e for e in enters.get(m["pr"], []) if (e.get("head") or "").startswith(h8) and e["t"] <= m["t"]]
        real = [e for e in es if not e.get("initial")]
        if es and not real:
            unknown_entry += 1
        m["q2m"] = mins(max(e["t"] for e in real), m["t"]) if real else None
        st = signs.get((m["pr"], h8))
        m["s2m"] = mins(st, m["t"]) if st is not None else None
        m["held"] = m["pr"] in held and held[m["pr"]] <= m["t"]
        q2m.append(m["q2m"])
        s2m.append(m["s2m"])
    rows = [stats_row("queue entered -> merged", q2m), stats_row("first signer SIGN (same head) -> merged", s2m)]
    lead = section("Merged changes: lead times (minutes)", ["interval", "n", "p50", "p90", "max"],
                   rows if merges else [], f"n={len(merges)} merged changes; {win}; head-commit time is not in the store, so the "
                   f"intervals start at the queue and at the signer; {unknown_entry} merged change(s) were already queued when the "
                   f"collector first read the queue (entry time unknown, not counted)")
    nh = sum(1 for m in merges if m["held"])
    first_ref = q(c, "SELECT MIN(first_seen) AS f FROM refusals")
    since = T.iso(first_ref[0]["f"]) if first_ref and first_ref[0]["f"] else None
    hrows = []
    if merges and since:
        for label, sel in (("held by a hold label at least once", True), ("never held", False)):
            ms = [m for m in merges if m["held"] == sel]
            a = [m["s2m"] for m in ms if m["s2m"] is not None]
            b = [m["q2m"] for m in ms if m["q2m"] is not None]
            hrows.append([label, len(ms), f"{100.0 * len(ms) / len(merges):.0f}%", len(a), fmt(pct(a, 50)), len(b), fmt(pct(b, 50))])
    hold = section("Merged changes: held by a hold label or not", ["group", "merged", "share", "n with a SIGN time",
                                                                    "median SIGN -> merged (min)", "n with a queue time",
                                                                    "median queued -> merged (min)"], hrows,
                   f"n={len(merges)} merged changes, {nh} held; {win}; a change counts as held when the merge loop refused it for a "
                   f"hold label before it merged; the refusal record begins {since or '(no refusals recorded)'}")
    return lead, hold


def s_unions(c, t0, t1, win):
    launches = ev(c, "union.launch", t0, t1)
    ok = [l for l in launches if l.get("ok")]
    failed = len(launches) - len(ok)
    outcome = {}
    for s in ev(c, "union.status"):
        if s.get("tag") and s.get("status") != "PENDING":
            outcome.setdefault(s["tag"], []).append((s["t"], s["status"]))
    cur = {r["tree"]: r["line"] for r in q(c, "SELECT tree, line FROM unions")}
    by = {}
    for l in ok:
        res = [st for t, st in outcome.get(l.get("tag"), []) if t >= l["t"] - 5]
        if res:
            o = res[-1]
        elif (cur.get(l.get("tree")) or "").startswith("PENDING " + (l.get("tag") or "\0")):
            o = "PENDING (still running)"
        else:
            o = "no recorded outcome (status file replaced or never written)"
        by[o] = by.get(o, 0) + 1
    rows = [[k, v, f"{100.0 * v / len(ok):.0f}%"] for k, v in sorted(by.items(), key=lambda kv: -kv[1])]
    a = section("Union launches by final status", ["final status of the launched row", "launches", "share"], rows,
                f"n={len(ok)} rows launched; {win}; plus {failed} launch attempt(s) that queued nothing (load hold, launch error); "
                f"source: union.launch events joined to union.status events by tag")
    per = {}
    for l in ok:
        per[int(l["subject"])] = per.get(int(l["subject"]), 0) + 1
    rows2 = []
    if per:
        xs = list(per.values())
        rows2 = [[len(per), len(ok), f"{sum(xs) / len(xs):.1f}", fmt(pct(xs, 50), 1), max(xs),
                  ", ".join(f"#{p} ({n})" for p, n in sorted(per.items(), key=lambda kv: -kv[1])[:5])]]
    b = section("Union launches per change", ["changes", "launches", "mean", "median", "max", "most launched"], rows2,
                f"n={len(per)} changes; {win}")
    return a, b


def s_signer(c, t0, t1, win):
    rounds = [r for r in ev(c, "signer.round", t0, t1)]
    done = [r for r in rounds if r.get("secs") is not None]
    starts = sorted(set(r["started"] for r in rounds if r.get("started")))
    cycles = [b - a for a, b in zip(starts, starts[1:])]
    rows = []
    if rounds:
        rows = [[len(rounds), len(done), fmt(pct([r["secs"] for r in done], 50)), fmt(pct([r["secs"] for r in done], 90)),
                 len(cycles), fmt(pct(cycles, 50)), fmt(pct(cycles, 90))]]
    return section("Signer rounds", ["rounds", "finished", "median round (s)", "p90 round (s)", "cycles", "median cycle (s)",
                                     "p90 cycle (s)"], rows,
                   f"n={len(rounds)} rounds; {win}; a cycle is one round's start to the next round's start")


def s_rows(c, t0, t1, win, now):
    rows = q(c, "SELECT * FROM rows WHERE COALESCE(ended_at, started_at, queued_at, launched_at, 0) >= ? OR state IN ('queued','running')",
             (t0,))
    rows = [dict(r) for r in rows]
    for r in rows:
        if r["secs"] is not None:
            r["hours"] = r["secs"] / 3600.0
        elif r["state"] == "running" and r["started_at"]:
            r["hours"] = max(0, now - r["started_at"]) / 3600.0
        else:
            r["hours"] = 0.0
    total_h = sum(r["hours"] for r in rows)
    kinds = {}
    for r in rows:
        k = kinds.setdefault(r["kind"] or "?", {"n": 0, "h": 0.0, "ended": 0, "red": 0, "killed": 0})
        k["n"] += 1
        k["h"] += r["hours"]
        if r["state"] == "ended":
            try:
                steps = json.loads(r["steps"]) if r["steps"] else []
            except ValueError:
                steps = []
            k["ended"] += 1
            if r["rc"] in KILLED_RC:
                k["killed"] += 1
            elif (r["rc"] or 0) != 0 or any(isinstance(st, list) and st and st[0] != 0 for st in steps):
                k["red"] += 1

    def krow(name, v):
        return [name, v["n"], f"{v['h']:.1f}", v["ended"], v["red"], v["killed"], f"{100.0 * v['red'] / v['ended']:.0f}%" if v["ended"] else "-"]
    krows = [krow(k, v) for k, v in sorted(kinds.items(), key=lambda kv: -kv[1]["h"])]
    if krows:
        krows.append(krow("all", {f: sum(v[f] for v in kinds.values()) for f in ("n", "h", "ended", "red", "killed")}))
    a = section("Rows by kind", ["kind", "rows", "slot-hours", "ended", "red", "ended by a signal", "red share of ended"], krows,
                f"n={len(rows)} rows; {win}; a row is in the window when it ended, started or was queued in it, or is queued or "
                f"running now; slot-hours = seconds run / 3600 (a running row counts up to now); red = a step with a non-zero "
                f"result or a non-zero row result; ended by a signal = row result 137 or 143 (stopped from outside, counted apart "
                f"from red); rows that never ran (state notrun) have no result")
    states = {}
    for r in rows:
        s = states.setdefault(r["state"] or "?", [0, 0.0])
        s[0] += 1
        s[1] += r["hours"]
    b = section("Rows by state", ["state", "rows", "slot-hours"], [[k, v[0], f"{v[1]:.1f}"] for k, v in sorted(states.items())],
                f"n={len(rows)} rows; {win}")
    waits = {}
    for r in rows:
        if r["started_at"] and r["queued_at"] and r["started_at"] >= t0:
            waits.setdefault(r["kind"] or "?", []).append((r["started_at"] - r["queued_at"]) / 60.0)
    wrows = [stats_row(k, v, 1) for k, v in sorted(waits.items(), key=lambda kv: -len(kv[1]))]
    allw = [x for v in waits.values() for x in v]
    if wrows:
        wrows.append(stats_row("all", allw, 1))
    w = section("Queue wait by kind (minutes, started_at - queued_at)", ["kind", "n", "p50", "p90", "max"], wrows,
                f"n={len(allw)} rows that started in the window with both times recorded; {win}; queued_at is the time the row "
                f"was handed to a build host, so this is the wait on the host only: the time a launcher holds a row back before "
                f"dispatch (load hold, pacing) is not in the rows table (see admission.sample events)")
    # what was tested
    changes = {r["pr"]: dict(r) for r in q(c, "SELECT * FROM changes")}
    moves = {}
    for r in q(c, "SELECT pr, old_head, new_head, seen_at FROM head_moves ORDER BY seen_at"):
        moves.setdefault(r["pr"], []).append(dict(r))
    order = ["current head of an open change", "earlier head of an open change: row started before the head moved",
             "earlier head of an open change: row started after the head moved",
             "earlier head of an open change: row never started", "merged at that head", "merged at another head", "closed",
             "unknown: the change is not in the record", "unknown: open change at another head, no head move recorded for this commit"]
    cls = {k: [0, 0.0] for k in order}
    n_pr = 0
    for r in rows:
        sha = r["sha"] or r["sha8"]
        if not r["pr"] or not sha:
            continue
        n_pr += 1
        ch = changes.get(r["pr"])

        def same(a, b=sha):
            return bool(a) and (a.startswith(b) or b.startswith(a))
        if ch is None:
            k = order[7]
        elif ch["state"] == "MERGED":
            k = order[4] if same(ch["head"]) else order[5]
        elif ch["state"] == "CLOSED":
            k = order[6]
        elif same(ch["head"]):
            k = order[0]
        else:
            mv = [m for m in moves.get(r["pr"], []) if same(m["old_head"])]
            if not mv:
                k = order[8]
            elif not r["started_at"]:
                k = order[3]
            else:
                k = order[1] if r["started_at"] < mv[0]["seen_at"] else order[2]
        cls[k][0] += 1
        cls[k][1] += r["hours"]
    th = sum(v[1] for v in cls.values())
    trows = [[k, cls[k][0], f"{cls[k][1]:.1f}", f"{100.0 * cls[k][1] / th:.0f}%" if th else "-"] for k in order if cls[k][0]]
    first_move = q(c, "SELECT MIN(seen_at) AS f FROM head_moves")
    fm = T.iso(first_move[0]["f"]) if first_move and first_move[0]["f"] else "(no head move recorded yet)"
    t = section("Rows by what was tested", ["the row's commit is", "rows", "slot-hours", "share of slot-hours"], trows,
                f"n={n_pr} rows that name a change and a commit (of {len(rows)}); {win}; judged against the change record as it is "
                f"now; head moves are recorded from {fm}, so a head replaced before that reads as unknown; the change record "
                f"holds changes open at or after the collector's first pass, so a change merged or closed before it is unknown")
    return a, b, w, t


def s_hosts(c, t0, t1, win, merges):
    per = {}
    for s in ev(c, "host.sample", t0, t1):
        per.setdefault(s["subject"], []).append(s)

    def mean(xs):
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None
    rows = [[h, len(v), T.iso(v[0]["t"]), T.iso(v[-1]["t"]), fmt(mean([s.get("load5") for s in v]), 1),
             fmt(mean([s.get("running") for s in v]), 1), fmt(mean([s.get("queued") for s in v]), 1)] for h, v in sorted(per.items())]
    n = sum(len(v) for v in per.values())
    a = section("Machine sample", ["host", "samples", "first sample", "last sample", "mean load5", "mean rows running", "mean rows queued"], rows,
                f"n={n} samples; {win}; source: host.sample events (one per host per collector round); the means cover only the time between "
                f"the first and last sample")
    hours = (t1 - t0) / 3600.0
    crows = []
    if per:
        each = COST["usd_per_host_month"] * hours / COST["hours_per_month"]
        disk = COST["of_which_disk_usd"] * hours / COST["hours_per_month"]
        total = each * len(per)
        crows = [[len(per), f"{hours:.1f}", f"{each:.0f}", f"{disk:.0f}", f"{total:.0f}", len(merges),
                  f"{total / len(merges):.0f}" if merges else NO_DATA + " (no merges in the window)"]]
    b = section("Cost per merged change (machine cost only)",
                ["hosts that reported", "window hours", "USD per host", "of which disk", "USD total", "merges",
                 "USD per merged change"], crows,
                f"n={len(per)} hosts; {win}; machine cost only: USD {COST['usd_per_host_month']} per build host per month (of which "
                f"disk USD {COST['of_which_disk_usd']}), prorated to the window for each host that reported a sample in it; no "
                f"model, people, storage-elsewhere or GitHub cost is in this figure")
    return a, b


# ---- output ----------------------------------------------------------------------------------------------------------

def render(sections, head):
    out = [head, ""]
    for s in sections:
        out.append(f"## {s['title']}")
        out.append("")
        if s["rows"]:
            out.append("| " + " | ".join(str(x) for x in s["header"]) + " |")
            out.append("|" + "---|" * len(s["header"]))
            for r in s["rows"]:
                out.append("| " + " | ".join(str(x) for x in r) + " |")
        else:
            out.append(NO_DATA)
        out.append("")
        out.append(f"_{s['note']}_")
        out.append("")
    return "\n".join(out)


def build(c, hours, now=None):
    now = now or T.now()
    t0, t1 = int(now - hours * 3600), now
    win = f"window {T.iso(t0)} to {T.iso(t1)} ({hours:g} h)"
    merges = merges_in(c, t0, t1)
    lead, hold = s_lead(c, t0, t1, win, merges)
    ua, ub = s_unions(c, t0, t1, win)
    ra, rb, rw, rt = s_rows(c, t0, t1, win, now)
    ha, hb = s_hosts(c, t0, t1, win, merges)
    sections = [hb, s_merges(c, t0, t1, win, merges), lead, hold, ua, ub, s_signer(c, t0, t1, win), ra, rb, rw, rt, ha]
    span = q(c, "SELECT COUNT(*) AS n, MIN(t) AS a, MAX(t) AS b FROM events")
    if span and span[0]["n"]:
        rec = f"{span[0]['n']} events in the store, dated {T.iso(span[0]['a'])} to {T.iso(span[0]['b'])}"
    else:
        rec = "the store holds no events yet"
    head = (f"# Build train report\n\nGenerated {T.iso(now)}; {win}; store {T.STATE}; {rec}. Times are UTC. A window that starts "
            f"before a collector's first pass is only as complete as that collector's backfill.")
    return sections, head


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", type=float, default=24.0, help="window length in hours (default 24)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    c = None
    path = os.path.join(T.STATE, "state.db")
    if os.path.exists(path):
        try:
            c = T.db(path, readonly=True)
            c.execute("SELECT 1 FROM sqlite_master").fetchone()
        except sqlite3.Error:
            c = None
    sections, head = build(c, a.since)
    if a.json:
        print(json.dumps({"head": head, "sections": sections}, indent=1))
    else:
        print(render(sections, head))
    return 0


if __name__ == "__main__":
    sys.exit(main())
