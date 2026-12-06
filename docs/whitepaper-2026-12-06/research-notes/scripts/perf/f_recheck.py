#!/usr/bin/env python3
"""Re-check of the earlier per-commit and cover-row figures on each row-table snapshot."""
import sys, os, glob, collections, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
for d in ("/var/tmp/l8-kept/dry", "/var/tmp/l8-place", "/var/tmp/l8-train-plan/data", "/var/tmp/l8-train-plan/data-rc"):
    rows = []
    for f in glob.glob(d + "/interim*.tsv"):
        for l in open(f, errors="replace"):
            p = l.rstrip("\n").split("\t")
            if len(p) < 8 or not p[2] or not p[3]: continue
            try: st = iso(p[2]).timestamp(); secs = int(p[4] or 0); b = int(p[1])
            except ValueError: continue
            rows.append((min(b, st) if b > 0 else st, st, secs, p[3], p[7]))
    if not rows: print(d, "no parsable rows (other column layout)"); continue
    by = collections.defaultdict(list)
    for r in rows: by[r[3]].append(r)
    span = [(max(x[1] + x[2] for x in v) - min(x[0] for x in v)) / 60 for v in by.values()]
    w = [(r[1] - r[0]) / 60 for r in rows]
    cv = collections.defaultdict(list)
    for r in rows:
        m = re.match(r"cover(\d{5})", r[4])
        if m: cv[(m.group(1), r[3])].append(r)
    cs = [(max(x[1] + x[2] for x in v) - min(x[0] for x in v)) / 60 for v in cv.values()]; cw = [sum(x[2] for x in v) / 60 for v in cv.values()]; cq = [(x[1] - x[0]) / 60 for v in cv.values() for x in v]
    cpr = collections.defaultdict(list)
    for (pr, sha), v in cv.items(): cpr[pr] += v
    ps = [(max(x[1] + x[2] for x in v) - min(x[0] for x in v)) / 60 for v in cpr.values()]; pw = [sum(x[2] for x in v) / 60 for v in cpr.values()]
    print(f"{d}: rows {len(rows)}, commits {len(by)}, rows/commit {len(rows)/len(by):.2f}; per-commit span median {pct(span,50):.0f} p90 {pct(span,90):.0f} max {max(span):.0f}; wait all rows median {pct(w,50):.1f} p90 {pct(w,90):.0f}; cover rows {len(cq)}: wait median {pct(cq,50):.0f} p90 {pct(cq,90):.0f}; per (PR,commit) n={len(cv)} span median {pct(cs,50):.0f}, work median {pct(cw,50):.0f} slot-min; per PR (all its commits) n={len(cpr)} span median {pct(ps,50):.0f}, work median {pct(pw,50):.0f}")
import json
C = [json.loads(l) for l in open("/home/reviewer/src/example-observer/reports/orchestrator/observer-train-loop-2026-12-02/checks.jsonl")]
g = [(iso(C[i]['at']), iso(C[i+1]['at'])) for i in range(len(C)-1) if (iso(C[i+1]['at'])-iso(C[i]['at'])).total_seconds() > 3600]
print("observer check gaps over 60 min:", [(a.astimezone(AEDT).strftime('%d %b %H:%M'), b.astimezone(AEDT).strftime('%d %b %H:%M')) for a, b in g])
