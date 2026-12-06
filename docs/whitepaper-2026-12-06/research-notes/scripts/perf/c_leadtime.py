#!/usr/bin/env python3
"""2. Lead time per merged PR (base main): created->merged, ready->merged, head commit->merged, last push->merged;
by week, by change type, by merge route. Writes pr-table.tsv for the other scripts."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from a_load import *
git = load_git(f"{S}/main-log.tsv"); files = load_numstat(f"{S}/main-numstat.txt")
gitint = load_git(f"{S}/int-log.tsv"); filesint = load_numstat(f"{S}/int-numstat.txt")
bysha = {c["sha"]: c for c in git}; bypr = {c["pr"]: c for c in git if c["pr"]}
tm = train_merges(); prs, _ = load_prs()
logins = collections.Counter((p.get("mergedBy") or {}).get("login") for p in prs.values())
order = [l for l, _ in logins.most_common()]; alias = {l: f"account {chr(65+i)}" for i, l in enumerate(order)}
rows = []
for n, p in sorted(prs.items()):
    m = iso(p["mergedAt"])
    if m < W0: continue
    mc = (p.get("mergeCommit") or {}).get("oid")
    fl = files.get(mc) if mc in files else (filesint.get(mc) if mc in filesint else None)
    if fl is None and n in bypr: fl = files.get(bypr[n]["sha"])
    typ = classify(fl) if fl is not None else "unknown (merge commit not on branch history)"
    hc = p["last"]["nodes"][0]["commit"] if p["last"]["nodes"] else None
    hct = iso(hc["committedDate"]) if hc else None
    fpn = p["fp"]["nodes"]; fpt = iso(fpn[0]["createdAt"]) if fpn and fpn[0] else None
    rrn = p["rr"]["nodes"]; rrt = iso(rrn[0]["createdAt"]) if rrn and rrn[0] else None
    lastpush = max([t for t in (hct, fpt) if t and t <= m], default=None)
    labs = [l["name"] for l in p["labels"]["nodes"]]
    route = "l6 merge loop" if mc in tm else ("train2 label" if "train2" in labs else "other")
    rows.append(dict(pr=n, base=p["baseRefName"], created=iso(p["createdAt"]), merged=m, ready=rrt, headc=hct, fpush=fpt, lastpush=lastpush,
                     nfp=p["fp"]["filteredCount"], nrr=p["rr"]["filteredCount"], ncommits=p["commits"]["totalCount"], add=p["additions"], dele=p["deletions"], nfiles=p["changedFiles"],
                     typ=typ, route=route, by=alias.get((p.get("mergedBy") or {}).get("login"), "?"), labs=labs, mc=mc, head=p["headRefOid"]))
with open(f"{S}/pr-table.tsv", "w") as f:
    f.write("pr\tbase\tcreated\tmerged\tready\thead_commit\tlast_force_push\tn_force_push\tn_ready_events\tcommits\tadditions\tdeletions\tfiles\ttype\troute\tmerged_by\tlabels\tmerge_commit\thead_oid\n")
    for r in rows:
        f.write("\t".join(str(x) for x in (r["pr"], r["base"], r["created"].isoformat(), r["merged"].isoformat(), r["ready"].isoformat() if r["ready"] else "", r["headc"].isoformat() if r["headc"] else "",
                r["fpush"].isoformat() if r["fpush"] else "", r["nfp"], r["nrr"], r["ncommits"], r["add"], r["dele"], r["nfiles"], r["typ"], r["route"], r["by"], ",".join(r["labs"]), r["mc"], r["head"])) + "\n")
main = [r for r in rows if r["base"] == "main"]; integ = [r for r in rows if r["base"] == "integration/ExampleOrg-agents"]
print(f"merged PRs in window: {len(rows)} (base main {len(main)}, integration {len(integ)}, other {len(rows)-len(main)-len(integ)})")
def H(a, b): return (b - a).total_seconds() / 3600 if a and b else None
def table(rows, hdr):
    print("| " + " | ".join(hdr) + " |"); print("|" + "---|" * len(hdr))
    for r in rows: print("| " + " | ".join(str(x) for x in r) + " |")
def f(x): return "-" if x != x else (f"{x:.2f}" if x < 10 else f"{x:.1f}")
def line(label, rs):
    out = [label, len(rs)]
    for a in ("created", "ready_or_created", "headc", "lastpush"):
        xs = []
        for r in rs:
            st = (r["ready"] or r["created"]) if a == "ready_or_created" else r[a]
            h = H(st, r["merged"])
            if h is not None and h >= 0: xs.append(h)
        out += [f(pct(xs, 50)), f(pct(xs, 75)), f(pct(xs, 90)), f(pct(xs, 99))]
    return out
HDR = ["group", "n", "created→merged p50 (h)", "p75", "p90", "p99", "ready→merged p50", "p75", "p90", "p99", "head commit→merged p50", "p75", "p90", "p99", "last push→merged p50", "p75", "p90", "p99"]
print("\n### all (base main), whole window"); table([line("all", main)], HDR)
neg = sum(1 for r in main if r["headc"] and r["headc"] > r["merged"]); nohc = sum(1 for r in main if not r["headc"])
print(f"head commit dated after the merge (excluded from head-commit column): {neg}; no head commit: {nohc}; PRs with >=1 force-push event: {sum(1 for r in main if r['nfp'])}; with a ready-for-review event: {sum(1 for r in main if r['nrr'])}")
print("\n### by week (base main; week of merge, Mon-Sun AEDT)")
wk = collections.defaultdict(list)
for r in main: wk[week_of(r["merged"])].append(r)
table([line(w.isoformat(), wk[w]) for w in sorted(wk)], HDR)
print("\n### by change type (base main, whole window)")
ty = collections.defaultdict(list)
for r in main: ty[r["typ"]].append(r)
table([line(t, ty[t]) for t in sorted(ty, key=lambda t: -len(ty[t]))], HDR)
print("\nchange-type share and size (base main): type, n, share, median files, median additions+deletions")
table([(t, len(ty[t]), f"{100*len(ty[t])/len(main):.1f}%", f"{pct([r['nfiles'] for r in ty[t]],50):.0f}", f"{pct([r['add']+r['dele'] for r in ty[t]],50):.0f}") for t in sorted(ty, key=lambda t: -len(ty[t]))], ["type", "n", "share", "median files", "median lines changed"])
print("\n### by change type by period (base main): before 14 Nov / 14-30 Nov (row runner in use, merges by other routes) / 1-6 Dec (l6 merge loop era)")
def era(r):
    d = r["merged"].astimezone(AEDT).date()
    return "A 6 Oct-13 Nov" if d < datetime.date(2026, 11, 14) else ("B 14-30 Nov" if d < datetime.date(2026, 12, 1) else "C 1-6 Dec")
et = collections.defaultdict(list)
for r in main: et[(era(r), r["typ"])].append(r)
table([line(f"{e} / {t}", et[(e, t)]) for e, t in sorted(et)], HDR)
print("\n### by merge route (base main)")
rt = collections.defaultdict(list)
for r in main: rt[r["route"]].append(r)
table([line(k, rt[k]) for k in sorted(rt)], HDR)
print("\nroute x era:")
re_ = collections.defaultdict(list)
for r in main: re_[(era(r), r["route"])].append(r)
table([line(f"{e} / {t}", re_[(e, t)]) for e, t in sorted(re_)], HDR)
print("\nmerged-by account x route (accounts anonymised; A = most merges):", dict(collections.Counter((r["by"], r["route"]) for r in main)))
print("merged-by account by week:")
bw = collections.defaultdict(collections.Counter)
for r in main: bw[week_of(r["merged"])][r["by"]] += 1
for w in sorted(bw): print("  ", w, dict(bw[w]))
l2 = [r for r in main if "train2" in r["labs"]]
print("train2-labelled merged PRs: n", len(l2), "first merged", min(r["merged"] for r in l2).astimezone(AEDT).isoformat(), "last", max(r["merged"] for r in l2).astimezone(AEDT).isoformat())
bw2 = collections.Counter(week_of(r["merged"]) for r in l2); print("  by week:", {str(k): v for k, v in sorted(bw2.items())})
print("\n### integration branch (base integration/ExampleOrg-agents)"); table([line("all", integ)] + [line(str(w), [r for r in integ if week_of(r['merged']) == w]) for w in sorted({week_of(r['merged']) for r in integ})], HDR)
print("\n### rework signals (base main) by week: median commits per PR, share with >=1 force-push, median force-pushes among those")
table([(w.isoformat(), len(wk[w]), f"{pct([r['ncommits'] for r in wk[w]],50):.0f}", f"{100*sum(1 for r in wk[w] if r['nfp'])/len(wk[w]):.0f}%", f"{pct([r['nfp'] for r in wk[w] if r['nfp']],50):.0f}", f"{pct([r['nfp'] for r in wk[w]],90):.0f}") for w in sorted(wk)], ["week", "n", "median commits", "share force-pushed", "median force-pushes (if any)", "p90 force-pushes"])
