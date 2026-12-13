#!/usr/bin/env python3
"""prepush_rows.py <from UTC> <to UTC>: read-only. Pre-push proof rows: hand rows with no PR number, at a commit that is not
(yet) any PR's head, old or new, in ~/train-v3/state.db, and not a scheduled or cut row (cr*, gatedcr*). Rows STARTED in the
window, counted per hour: rows, distinct commits, row-hours (start to end, or to now), and green/red by steps (a step rc not
0 or 143 is red). Made 13 Dec 2026 for the XO's ruling "lanes push first; the PR rows are the proof" (pre-push rows only for a
set more than half done, migration/auth/tenancy/keys/secrets changes, or a numbered red's reproduction): measure before and
after. Note: a proof whose commit is pushed LATER becomes a PR head and drops out of this count on a later run."""
import calendar, collections, json, os, re, sqlite3, sys, time
ts = lambda s: calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))
t0, t1 = ts(sys.argv[1]), ts(sys.argv[2]); now = time.time()
c = sqlite3.connect("file:" + os.path.expanduser("~/train-v3/state.db") + "?mode=ro", uri=True)
heads = set(h for (h,) in c.execute("select head from changes where head is not null"))
heads |= set(h for (h,) in c.execute("select new_head from head_moves")) | set(h for (h,) in c.execute("select old_head from head_moves"))
per = collections.defaultdict(lambda: dict(rows=0, shas=set(), h=0.0, green=0, red=0))
for tag, sha, sa, ea, steps in c.execute("select tag, sha, started_at, ended_at, steps from rows where pr is null and started_at>=? and started_at<?", (t0, t1)):
    if re.match(r"(gated)?cr", tag or "") or not sha or sha in heads: continue
    hr = time.strftime("%H:00Z", time.gmtime(sa)); p = per[hr]
    p["rows"] += 1; p["shas"].add(sha); p["h"] += ((ea or now) - sa) / 3600
    try: s = [x for x in json.loads(steps or "[]") if isinstance(x, list) and len(x) > 1]
    except ValueError: s = []
    if ea and s: p["red" if any(x[0] not in (0, None, 143) for x in s) else "green"] += 1
tot = dict(rows=0, shas=set(), h=0.0, green=0, red=0)
print("hour (start) | rows | commits | row-h | green | red")
for hr in sorted(per):
    p = per[hr]; print(f"{hr} | {p['rows']:3d} | {len(p['shas']):3d} | {p['h']:5.1f} | {p['green']:3d} | {p['red']:3d}")
    for k in ("rows", "h", "green", "red"): tot[k] += p[k]
    tot["shas"] |= p["shas"]
hrs = max((t1 - t0) / 3600, 1e-9)
print(f"total {tot['rows']} rows, {len(tot['shas'])} commits, {tot['h']:.1f} row-h over {hrs:.1f} h = {tot['h']/hrs:.1f} row-h/h; green {tot['green']}, red {tot['red']}")
