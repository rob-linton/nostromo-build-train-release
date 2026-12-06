#!/usr/bin/env python3
"""3/4. Union (merged-result) checks: launches, outcomes, launch->PASS time, relaunches, defers, load holds, dead-pending."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from a_load import *
anchor, merge, launchmt = load_anchors()
def table(rows, hdr):
    print("| " + " | ".join(hdr) + " |"); print("|" + "---|" * len(hdr))
    for r in rows: print("| " + " | ".join(str(x) for x in r) + " |")
L = {}
for l in open(f"{S}/launch-records.tsv"):
    p = l.rstrip("\n").split("\t")
    if p[4] == "queue-X-l9union.sh" and p[1]: L[p[0]] = dict(tag=p[0], t=float(p[1]), sha=p[2], slot=p[3], chat=p[6] == "True")
ust = {}
for l in open(f"{S}/union-status.tsv"):
    p = l.rstrip("\n").split("\t"); ust[p[0]] = (float(p[1]), p[2], p[3])
bytag = {v[2]: (k, v[0], v[1]) for k, v in ust.items() if v[2]}
cancel = {}; stopfail = collections.Counter()
for l in open("/var/tmp/lane-nine/union/prune.log", errors="replace"):
    m = re.match(r"(\S+Z) (CANCEL|CANCEL-FAILED|STOP-FAILED|STOP-CANCELLED-STARTED) ([0-9a-f]{40}) (\S+?):? ", l)
    if m:
        if m.group(2) == "CANCEL": cancel.setdefault(m.group(4), iso(m.group(1)))
        if m.group(2) == "STOP-CANCELLED-STARTED": cancel.setdefault(m.group(4), iso(m.group(1))); stopfail["stopped while running"] += 1
        stopfail[m.group(2)] += 1
print(f"union launch records (rr/launch/*.json, script queue-X-l9union.sh): {len(L)}; window {datetime.datetime.fromtimestamp(min(v['t'] for v in L.values()),UTC):%Y-%m-%dT%H:%MZ} .. {datetime.datetime.fromtimestamp(max(v['t'] for v in L.values()),UTC):%Y-%m-%dT%H:%MZ}")
print("status files (union/<tree40>):", len(ust), dict(collections.Counter(v[1] for v in ust.values())))
print("prune.log events:", dict(stopfail), "; distinct tags cancelled:", len(cancel))
def kind(tag):
    if tag.startswith("l9uniontip"): return "tip check (integration tip)"
    if tag.startswith("l9unionc"): return "chained union"
    return "single union (tip + one change)"
out = collections.defaultdict(collections.Counter); dur = collections.defaultdict(list); perday = collections.defaultdict(collections.Counter); durday = collections.defaultdict(list)
rows = []
for tag, v in L.items():
    k = kind(tag); st = None
    if tag in bytag and bytag[tag][2] in ("PASS", "PASS-BATCH"): st = "PASS (green)"
    elif tag in bytag and bytag[tag][2] == "FAIL": st = "FAIL (red)"
    elif tag in cancel or (tag in bytag and bytag[tag][2] == "CANCELLED"): st = "CANCELLED (pruned: tree no longer a queued merge result, or stopped)"
    elif tag in bytag and bytag[tag][2] == "PENDING": st = "PENDING at read time"
    else: st = "superseded/unknown (status file names another row or none)"
    out[k][st] += 1; out["all"][st] += 1
    d = datetime.datetime.fromtimestamp(v["t"], AEDT).date(); perday[d][st] += 1
    if st.startswith("PASS"):
        m = (bytag[tag][1] - v["t"]) / 60
        if 0 <= m < 24 * 60: dur[k].append(m); dur["all"].append(m); durday[d].append(m)
    if st.startswith("CANCELLED") and tag in cancel:
        m = (cancel[tag].timestamp() - v["t"]) / 60
        if m >= 0: dur["cancelled: launch→cancel"].append(m)
    rows.append((tag, v["t"], k, st))
sts = sorted({s for c in out.values() for s in c})
print("\noutcome of each union launch (a launch = one row queued on a slot):")
table([[k, sum(out[k].values())] + [f"{out[k][s]} ({100*out[k][s]/sum(out[k].values()):.0f}%)" for s in sts] for k in ("all", "single union (tip + one change)", "chained union", "tip check (integration tip)") if out[k]], ["kind", "launches"] + sts)
print("\nby day of launch (AEDT):")
table([[d.isoformat(), sum(perday[d].values())] + [perday[d][s] for s in sts] + ([f"{pct(durday[d],50):.0f}", f"{pct(durday[d],90):.0f}"] if durday[d] else ["-", "-"]) for d in sorted(perday)], ["day", "launches"] + sts + ["launch→PASS p50 min", "p90"])
print("\nlaunch → PASS written to the status file (minutes; includes the wait for the slot and the status poll):")
table([[k, len(dur[k])] + [f"{pct(dur[k],p):.0f}" for p in (50, 75, 90, 99)] + [f"{max(dur[k]):.0f}"] for k in dur], ["kind", "n", "p50", "p75", "p90", "p99", "max"])
# per PR relaunch counts
perpr = collections.defaultdict(list)
for tag, t, k, st in rows:
    m = re.match(r"l9union(?:c|tip)?(\d+)", tag)
    if m and not tag.startswith("l9uniontip"): perpr[int(m.group(1))].append((t, st))
cnt = collections.Counter(len(v) for v in perpr.values())
print(f"\nunion launches per PR (single + chained; n={len(perpr)} PRs): " + ", ".join(f"{k} launch(es): {cnt[k]} PRs" for k in sorted(cnt)))
xs = [len(v) for v in perpr.values()]
print(f"  mean {sum(xs)/len(xs):.2f}, median {pct(xs,50):.0f}, p90 {pct(xs,90):.0f}, max {max(xs)}; PRs with more than one launch: {sum(1 for x in xs if x>1)} ({100*sum(1 for x in xs if x>1)/len(xs):.0f}%)")
# chain logs
for name, path in (("main chain (union/chain-main.log)", "/var/tmp/lane-nine/union/chain-main.log"), ("integration chain (union/chain.log)", "/var/tmp/lane-nine/union/chain.log")):
    dl, _ = dated_lines_anchored(path, anchor)
    ev = collections.defaultdict(collections.Counter); perpr2 = collections.defaultdict(set); holds = collections.Counter(); errs = collections.Counter()
    for dt, l in dl:
        d = dt.astimezone(AEDT).date(); v = l.split()[1]
        if v == "LAUNCH":
            m = re.match(r"\S+ LAUNCH #(\d+) k=(\d+)", l); pr = int(m.group(1))
            if "UNION-TREE" in l and "TAG" in l:
                ev[d]["LAUNCH ok"] += 1; perpr2[pr].add(l.split("TAG ")[-1])
            else:
                if "HOLD" in l: ev[d]["LAUNCH refused: load hold"] += 1
                else:
                    ev[d]["LAUNCH error (other)"] += 1; e = re.sub(r"[0-9a-f]{7,}", "H", l.split("UNION-ERROR", 1)[-1])[:70]; errs[e] += 1
        else: ev[d][v] += 1
    keys = sorted({k for c in ev.values() for k in c})
    print(f"\n{name}: {len(dl)} lines, {dl[0][0]:%Y-%m-%dT%H:%MZ} .. {dl[-1][0]:%Y-%m-%dT%H:%MZ}")
    table([[d.isoformat()] + [ev[d][k] for k in keys] for d in sorted(ev)] + [["total"] + [sum(ev[d][k] for d in ev) for k in keys]], ["day (AEDT)"] + keys)
    c2 = collections.Counter(len(v) for v in perpr2.values())
    print("  distinct successful launches per PR in this chain:", ", ".join(f"{k}: {c2[k]} PRs" for k in sorted(c2)), f"(n={len(perpr2)} PRs; relaunched at least once: {sum(1 for v in perpr2.values() if len(v)>1)})")
    if errs: print("  other launch errors:", errs.most_common(4))
# dead-pending in prune-loop
n = collections.Counter()
for l in open("/var/tmp/lane-nine/union/prune-loop.log", errors="replace"):
    for k in ("DEAD-PENDING", "CHAIN members=1 ", "PRUNE-BUSY", "CHAIN-BUSY", "chain row stuck"):
        if k in l: n[k] += 1
print("\nprune-loop.log counts:", dict(n))
with open(f"{S}/union-rows.tsv", "w") as o:
    o.write("tag\tlaunch_utc\tkind\toutcome\n")
    for tag, t, k, st in sorted(rows, key=lambda r: r[1]): o.write(f"{tag}\t{datetime.datetime.fromtimestamp(t,UTC):%Y-%m-%dT%H:%M:%SZ}\t{k}\t{st}\n")
