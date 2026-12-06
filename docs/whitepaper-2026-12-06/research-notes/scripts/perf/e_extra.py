#!/usr/bin/env python3
"""7. Before/after figures around dated changes (computed from the tables the other scripts wrote)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from a_load import *
anchor, merge, launch = load_anchors()
def table(rows, hdr):
    print("| " + " | ".join(hdr) + " |"); print("|" + "---|" * len(hdr))
    for r in rows: print("| " + " | ".join(str(x) for x in r) + " |")
# a) STOP mergeable UNKNOWN before/after the re-ask change
dl, _ = dated_lines_anchored("/var/tmp/example-lane/rr/automerge.log", anchor)
unk = [dt for dt, l in dl if " STOP " in l and "mergeable UNKNOWN" in l]; reask = [dt for dt, l in dl if " RE-ASK " in l]
merged = [dt for dt, l in dl if " AUTOMERGED " in l]
print("a) STOP 'mergeable UNKNOWN': n", len(unk), "first", unk[0].isoformat(), "last", unk[-1].isoformat(), "; RE-ASK lines: n", len(reask), "first", reask[0].isoformat())
cut = reask[0]
print(f"   before first RE-ASK ({cut:%d %b %H:%MZ}): {sum(1 for t in unk if t<cut)} such STOPs over {sum(1 for t in merged if t<cut)} merges; after: {sum(1 for t in unk if t>=cut)} over {sum(1 for t in merged if t>=cut)} merges")
byd = collections.Counter(t.astimezone(AEDT).date() for t in unk); print("   by AEDT day:", {str(k): v for k, v in sorted(byd.items())})
allstop = [(dt, l) for dt, l in dl if " STOP " in l]
print("   all STOP per AEDT day:", {str(k): v for k, v in sorted(collections.Counter(dt.astimezone(AEDT).date() for dt, _ in allstop).items())})
# b) signed -> merged for never-held PRs, by day (main)
rows = [l.rstrip("\n").split("\t") for l in open(f"{S}/merge-rows-main.tsv")][1:]
def mins(a, b): return (iso(b) - iso(a)).total_seconds() / 60
print("\nb) main loop: signed → merged (min), PRs never refused for a hold label, by AEDT day of merge")
bd = collections.defaultdict(list)
for r in rows:
    if r[3] and not r[5]: bd[iso(r[2]).astimezone(AEDT).date()].append(mins(r[3], r[2]))
table([(d.isoformat(), len(v), f"{pct(v,50):.0f}", f"{pct(v,75):.0f}", f"{pct(v,90):.0f}", f"{max(v):.0f}") for d, v in sorted(bd.items())], ["day", "n", "p50", "p75", "p90", "max"])
# c) launches per day 14 Nov - 5 Dec (launch.out)
lo = collections.Counter()
for l in open(f"{S}/rr-files.tsv"):
    p = l.rstrip("\n").split("\t")
    if p[0].endswith(".launch.out"): lo[datetime.datetime.fromtimestamp(float(p[2]), AEDT).date()] += 1
a = [v for d, v in lo.items() if datetime.date(2026, 11, 15) <= d <= datetime.date(2026, 11, 30)]; b = [v for d, v in lo.items() if datetime.date(2026, 12, 2) <= d <= datetime.date(2026, 12, 5)]
print(f"\nc) launch attempts per day from the fleet box: 15-30 Nov (old 32-core build host) n={len(a)} days, mean {sum(a)/len(a):.0f}, median {pct(a,50):.0f}, max {max(a)}; 2-5 Dec (two 96-core hosts) n={len(b)} days, mean {sum(b)/len(b):.0f}, median {pct(b,50):.0f}, max {max(b)}")
# d) lead time before/after 1 Dec for backend code etc. already in c_leadtime; daily head-commit->merged medians around the changes
P = [l.rstrip("\n").split("\t") for l in open(f"{S}/pr-table.tsv")]; H = P[0]; P = [dict(zip(H, p)) for p in P[1:]]
print("\nd) base main, by AEDT day of merge, 24 Nov - 6 Dec: n, head commit→merged p50/p90 (h), created→merged p50 (h), share by l6 loop / train2 label")
bd = collections.defaultdict(list)
for p in P:
    if p["base"] == "main": bd[iso(p["merged"]).astimezone(AEDT).date()].append(p)
rowsd = []
for d in sorted(bd):
    if d < datetime.date(2026, 11, 24): continue
    v = bd[d]; hm = [(iso(p["merged"]) - iso(p["head_commit"])).total_seconds() / 3600 for p in v if p["head_commit"]]; cm = [(iso(p["merged"]) - iso(p["created"])).total_seconds() / 3600 for p in v]
    rowsd.append((d.isoformat(), len(v), f"{pct(hm,50):.2f}", f"{pct(hm,90):.1f}", f"{pct(cm,50):.2f}", sum(1 for p in v if p["route"] == "l6 merge loop"), sum(1 for p in v if p["route"] == "train2 label"), sum(1 for p in v if p["type"] == "docs-only")))
table(rowsd, ["day", "n", "head commit→merged p50 h", "p90 h", "created→merged p50 h", "by l6 loop", "train2-labelled", "docs-only"])
# e) periods
def per(label, a, b):
    v = [p for p in P if p["base"] == "main" and a <= iso(p["merged"]).astimezone(AEDT).date() <= b]
    hm = [(iso(p["merged"]) - iso(p["head_commit"])).total_seconds() / 3600 for p in v if p["head_commit"]]
    nd = (b - a).days + 1
    return (label, f"{a} .. {b}", nd, len(v), f"{len(v)/nd:.1f}", f"{pct(hm,50):.2f}", f"{pct(hm,75):.2f}", f"{pct(hm,90):.1f}", f"{pct(hm,99):.0f}")
D = datetime.date
print("\ne) periods (base main): merges/day and head commit→merged (h)")
table([per("before any row runner", D(2026, 10, 6), D(2026, 11, 13)), per("old build host row runner, before train2 label", D(2026, 11, 14), D(2026, 11, 17)), per("train2 label era", D(2026, 11, 18), D(2026, 11, 30)),
       per("two 96-core hosts + l6 merge loop, to cut 33", D(2026, 12, 1), D(2026, 12, 3)), per("after cut 33, Program D services", D(2026, 12, 4), D(2026, 12, 5))], ["period", "dates (AEDT)", "days", "merges", "per day", "p50", "p75", "p90", "p99"])
