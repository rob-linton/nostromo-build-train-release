#!/usr/bin/env python3
"""1. Throughput (merges to main per day/week, train merge loop vs other) and 5. gaps in merges longer than 3 h."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from a_load import *
NOW = datetime.datetime.fromtimestamp(os.path.getmtime(f"{S}/main-log.tsv"), UTC)
git = [c for c in load_git(f"{S}/main-log.tsv") if c["cd"] >= W0]
git.sort(key=lambda c: c["cd"])
tm = train_merges()
prs, counts = load_prs()
print("PR pull files (nodes, issueCount):", counts)
print(f"window {W0.isoformat()} .. {NOW.astimezone(AEDT).isoformat()} ; first-parent commits on origin/main in window: {len(git)}; with (#N) in subject: {sum(1 for c in git if c['pr'])}; committer=GitHub: {sum(1 for c in git if c['committer']=='GitHub')}")
tmain = {s for s, v in tm.items() if v[0] == "main"}
print("AUTOMERGED lines -> main in automerge.log:", len(tmain), "; of them on origin/main first-parent in window:", sum(1 for c in git if c["sha"] in tmain))
first_train = min(c["cd"] for c in git if c["sha"] in tmain)
print("first train-loop merge to main:", first_train.isoformat(), first_train.astimezone(AEDT).isoformat())
# mergedBy histogram (login hashed to role-free labels: just counts of distinct values)
mb = collections.Counter()
for c in git:
    p = prs.get(c["pr"]) if c["pr"] else None
    mb[("pr-known" if p else "no-pr-data")] += 1
print("join git->gh:", dict(mb))
by = collections.Counter((p.get("mergedBy") or {}).get("login") for p in prs.values() if p["baseRefName"] == "main")
print("distinct mergedBy logins on main PRs:", len(by), "; counts (anonymised):", sorted(by.values(), reverse=True))
lab = collections.Counter(l["name"] for p in prs.values() for l in p["labels"]["nodes"])
print("labels on merged PRs:", lab.most_common(15))
bases = collections.Counter(p["baseRefName"] if p["baseRefName"] in ("main", "integration/ExampleOrg-agents") else "other base (stacked)" for p in prs.values())
print("merged PRs by base:", dict(bases))

def table(rows, hdr):
    print("| " + " | ".join(hdr) + " |"); print("|" + "---|" * len(hdr))
    for r in rows: print("| " + " | ".join(str(x) for x in r) + " |")

# per day
day = collections.Counter(); dayt = collections.Counter()
for c in git:
    d = c["cd"].astimezone(AEDT).date(); day[d] += 1
    if c["sha"] in tmain: dayt[d] += 1
intday = collections.Counter(); intdayt = collections.Counter()
tint = {v[1] for s, v in tm.items() if v[0] != "main"}
for p in prs.values():
    if p["baseRefName"] == "integration/ExampleOrg-agents":
        d = iso(p["mergedAt"]).astimezone(AEDT).date(); intday[d] += 1
        if p["number"] in tint: intdayt[d] += 1
print("\n### per day (AEDT)")
d = W0.date(); rows = []
while d <= NOW.astimezone(AEDT).date():
    rows.append((d.isoformat(), d.strftime("%a"), day[d], dayt[d], day[d] - dayt[d], intday[d], intdayt[d])); d += datetime.timedelta(days=1)
table(rows, ["day (AEDT)", "dow", "merges to main", "by train merge loop", "other", "merges to integration branch (PRs)", "of them by chat merge loop"])
vals = [r[2] for r in rows[:-1]]
print(f"\nper-day merges to main, {len(vals)} complete days: mean {sum(vals)/len(vals):.1f}, median {pct(vals,50):.0f}, p10 {pct(vals,10):.0f}, p90 {pct(vals,90):.0f}, min {min(vals)}, max {max(vals)}; zero-merge days {sum(1 for v in vals if v==0)}")
print("\n### per week (Mon-Sun, AEDT)")
wk = collections.defaultdict(lambda: [0, 0, 0, 0, set()])
for c in git:
    w = week_of(c["cd"]); wk[w][0] += 1; wk[w][4].add(c["cd"].astimezone(AEDT).date())
    if c["sha"] in tmain: wk[w][1] += 1
for p in prs.values():
    if p["baseRefName"] == "integration/ExampleOrg-agents":
        w = week_of(iso(p["mergedAt"])); wk[w][2] += 1
        if p["number"] in tint: wk[w][3] += 1
rows = []
for w in sorted(wk):
    v = wk[w]; nd = 7
    if w == week_of(W0): nd = 7 - W0.astimezone(AEDT).weekday()
    if w == week_of(NOW): nd = NOW.astimezone(AEDT).weekday() + 1
    rows.append((w.isoformat(), nd, v[0], f"{v[0]/nd:.1f}", v[1], v[0] - v[1], v[2], v[3]))
table(rows, ["week starting (Mon, AEDT)", "days in window", "merges to main", "per day", "by train merge loop", "other", "merges to integration", "by chat merge loop"])

# gaps > 3h
print("\n### gaps between consecutive merges to main longer than 3 h")
ts = [c["cd"] for c in git]
gaps = [(ts[i], ts[i + 1], (ts[i + 1] - ts[i]).total_seconds() / 3600) for i in range(len(ts) - 1) if (ts[i + 1] - ts[i]).total_seconds() > 3 * 3600]
gaps.append((ts[-1], NOW, (NOW - ts[-1]).total_seconds() / 3600)) if (NOW - ts[-1]).total_seconds() > 3 * 3600 else None
print(f"n gaps >3h: {len(gaps)}; >6h: {sum(1 for g in gaps if g[2] > 6)}; >12h: {sum(1 for g in gaps if g[2] > 12)}; total hours in gaps >3h: {sum(g[2] for g in gaps):.1f} of {(NOW - W0).total_seconds()/3600:.0f} h window")
table([(a.astimezone(AEDT).strftime("%a %d %b %H:%M"), b.astimezone(AEDT).strftime("%a %d %b %H:%M"), f"{h:.1f}", a.strftime("%Y-%m-%dT%H:%MZ"), b.strftime("%Y-%m-%dT%H:%MZ")) for a, b, h in gaps],
      ["last merge before (AEDT)", "next merge (AEDT)", "gap h", "from UTC", "to UTC"])
gw = collections.defaultdict(lambda: [0, 0.0, 0.0])
for a, b, h in gaps:
    w = week_of(a); gw[w][0] += 1; gw[w][1] += h; gw[w][2] = max(gw[w][2], h)
print("\n### gaps per week")
table([(w.isoformat(), gw[w][0], f"{gw[w][1]:.1f}", f"{gw[w][2]:.1f}") for w in sorted(wk)], ["week starting (Mon, AEDT)", "gaps >3 h", "hours in such gaps", "longest h"])
# hour-of-day profile
hod = collections.Counter(c["cd"].astimezone(AEDT).hour for c in git)
print("\nmerges to main by hour of day (AEDT), whole window:", " ".join(f"{h:02d}:{hod[h]}" for h in range(24)))
# inter-merge interval distribution
iv = [(ts[i + 1] - ts[i]).total_seconds() / 60 for i in range(len(ts) - 1)]
print(f"inter-merge interval (min), n={len(iv)}: median {pct(iv,50):.1f}, p90 {pct(iv,90):.1f}, p99 {pct(iv,99):.1f}, max {max(iv):.0f}")
