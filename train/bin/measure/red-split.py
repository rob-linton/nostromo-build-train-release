#!/usr/bin/env python3
"""red-split.py <red-steps.tsv>: split red train rows into real, inherited, mixed and PR-less. Read-only.

Input: red-steps-remote.sh output (tag, label, rc, failing tests comma-list, error lines |-list), run on the host
through rcmd-l6.sh. A failure signature is (label, failing test) or (label, error line) or (label, rc).
INHERITED: the signature also fails in a PR-less row whose sha is on that PR's base branch, or fails on >=3 PRs
with the same base. Also lists real failures re-run at the SAME commit with nothing changed (waste).
Needs: gh, a clone at /var/tmp/bt-narrow-all with origin/main and origin/integration/ExampleOrg-agents fetched.
"""
import collections, os, sqlite3, subprocess, sys

TSV = sys.argv[1]; CLONE = os.environ.get("TRAIN_CLONE", "/var/tmp/bt-narrow-all")
c = sqlite3.connect("file:" + os.path.expanduser("~/train-v3/state.db") + "?mode=ro", uri=True)
meta = {t: (str(pr) if pr else "", sha, secs or 0) for t, pr, sha, secs in c.execute("select tag,pr,sha,secs from rows")}
rows = collections.defaultdict(list)
for line in open(TSV):
    p = line.rstrip("\n").split("\t")
    if len(p) < 5 or p[0] not in meta: continue
    t, lab, rc, fails, errs = p
    rows[t] += ([(lab, "test:" + f) for f in fails.split(",") if f]
                or [(lab, "err:" + e) for e in errs.split("|") if e and "could not compile" not in e] or [(lab, "rc" + rc)])
base = {}
for pr in sorted({meta[t][0] for t in rows if meta[t][0]}):
    base[pr] = subprocess.run(["gh", "pr", "view", pr, "-R", "ExampleOrg/sample_project", "--json", "baseRefName", "-q", ".baseRefName"],
                              capture_output=True, text=True).stdout.strip() or "?"
def branch_of(sha):
    out = subprocess.run(["git", "-C", CLONE, "branch", "-r", "--contains", sha], capture_output=True, text=True).stdout
    return "main" if "origin/main" in out else "integration/ExampleOrg-agents" if "integration/ExampleOrg-agents" in out else None
base_red = collections.defaultdict(set); by_pr = collections.defaultdict(lambda: collections.defaultdict(set))
for t, sigs in rows.items():
    pr, sha, _ = meta[t]
    if not pr:
        b = branch_of(sha)
        if b: base_red[b].update(sigs)
    else:
        for s in sigs: by_pr[base[pr]][s].add(pr)
res = collections.Counter(); hrs = collections.Counter(); inh = collections.Counter(); inh_pr = collections.defaultdict(set)
rep = collections.defaultdict(list)
for t, sigs in rows.items():
    pr, sha, secs = meta[t]
    if not pr: res["PR-less"] += 1; hrs["PR-less"] += secs; continue
    b = base[pr]; ih = [s for s in set(sigs) if s in base_red[b] or len(by_pr[b][s]) >= 3]
    k = "inherited" if len(ih) == len(set(sigs)) else "mixed" if ih else "real"
    res[k] += 1; hrs[k] += secs
    for s in ih: inh[(b, s[0], s[1][:80])] += 1; inh_pr[(b, s[0], s[1][:80])].add(pr)
    if k == "real":
        for s in set(sigs): rep[(pr, sha, s)].append(t)
for k in res: print(f"{k:10s} rows {res[k]:4d}  row-h {hrs[k]/3600:5.1f}")
print("inherited signatures (rows, PRs) -> each wants ONE owning fix:")
for x, n in inh.most_common(15): print(f"  {n:3d} {len(inh_pr[x]):2d}  {x}")
same = {k: v for k, v in rep.items() if len(v) > 1}
print(f"real reds re-run at the SAME commit: {sum(len(v)-1 for v in same.values())} extra rows")
for (pr, sha, s), v in list(same.items())[:6]: print(f"  #{pr} {sha[:8]} {s[0]} {s[1][:60]}: {v}")
