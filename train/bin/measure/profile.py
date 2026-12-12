#!/usr/bin/env python3
"""profile.py [hours=26] [steps.tsv]: where the build train's machine time goes. Read-only.

Reads ~/train-v3/state.db (mode=ro). With a steps.tsv from step-scope-remote.sh (tag, label, tests passed,
tests failed, filtered, cargo build secs, crates compiled), it also splits compile from test and finds rebuilds.
Prints: row-hours by row type, rows per PR head, re-runs of steps already green at the same head, rows launched
for an old head, red rows, slot use, and (with the tsv) compile share, lint share and dependency rebuilds.
"""
import collections, json, sqlite3, statistics as St, sys, time

H = float(sys.argv[1]) if len(sys.argv) > 1 else 26
TSV = sys.argv[2] if len(sys.argv) > 2 else None
c = sqlite3.connect("file:" + __import__("os").path.expanduser("~/train-v3/state.db") + "?mode=ro", uri=True)
now = time.time(); lo = now - H * 3600
R = c.execute("select tag,kind,pr,sha8,state,coalesce(secs,0),launched_at,started_at,ended_at,steps,host,slot,stem "
              "from rows where launched_at>=?", (lo,)).fetchall()


def typ(kind, stem, steps):
    s = steps or ""
    if kind in ("gated", "cover", "union"): return kind
    if "check-full-surface" in s: return "full-surface"
    if "check-bin-target" in s: return "bin-target"
    if stem.startswith(("l6nr", "l6nq", "l6one")): return "narrow/one"
    if "T:check-" in s: return "other check-*"
    return "other/diagnostic"


tot = sum(r[5] for r in R)
heads = {(r[2], r[3]) for r in R if r[2]}
prs = {r[2] for r in R if r[2]}
print(f"window {H:.0f} h: rows {len(R)}, row-h {tot/3600:.0f}, PRs {len(prs)}, PR heads {len(heads)}, "
      f"rows per head {sum(1 for r in R if r[2])/max(len(heads),1):.1f}")
T = collections.Counter(); Th = collections.Counter()
for r in R:
    t = typ(r[1], r[12] or "", r[9]); T[t] += 1; Th[t] += r[5]
print("\nrow-hours by row type:")
for t, n in Th.most_common():
    print(f"  {t:18s} rows {T[t]:5d}  row-h {n/3600:6.1f} ({100*n/max(tot,1):4.1f}%)")

# re-runs of a step already green at the same head
lab = collections.defaultdict(list)
for r in R:
    if r[4] != "ended": continue
    st = json.loads(r[9] or "[]"); n = max(len(st), 1)
    for s in st: lab[(r[3], s[1])].append((s[0], r[6], r[5] / n, r[1]))
L = collections.Counter(); Lh = collections.Counter(); K = collections.Counter()
for (sha, l), v in lab.items():
    g = sorted((x for x in v if x[0] == 0), key=lambda x: x[1])
    for x in g[1:]: L[l] += 1; Lh[l] += x[2]; K[x[3]] += 1
print(f"\nre-runs of steps already green at that head: {sum(L.values())}, ~{sum(Lh.values())/3600:.1f} row-h, by kind {dict(K)}")
for l, n in Lh.most_common(6): print(f"  {l:45s} {L[l]:4d}  ~{n/3600:.1f} h")

# rows launched for a head after the PR already had a newer head
first = collections.defaultdict(dict)
for r in R:
    if r[2]: first[r[2]][r[3]] = min(first[r[2]].get(r[3], 9e18), r[6])
st = [r for r in R if r[2] and any(t > first[r[2]][r[3]] and r[6] > t + 60 for s, t in first[r[2]].items() if s != r[3])]
print(f"rows launched after the PR had a newer head: {len(st)}, row-h {sum(r[5] for r in st)/3600:.1f}")

red = [r for r in R if r[4] == "ended" and any(s[0] != 0 for s in json.loads(r[9] or "[]"))]
print(f"rows with a red step: {len(red)} ({100*len(red)/max(len(R),1):.0f}%), row-h {sum(r[5] for r in red)/3600:.1f}"
      "  (split real from inherited reds by hand)")
print(f"not-run (cancelled or moved): {sum(1 for r in R if r[4]=='notrun')}")

# slot use, last 4 h
lo4 = now - 4 * 3600; busy = collections.defaultdict(float)
for host, slot, a, b in c.execute("select host,slot,started_at,coalesce(ended_at,?) from rows where started_at is not null "
                                  "and coalesce(ended_at,?)>? and started_at<?", (now, now, lo4, now)):
    busy[(host, slot)] += max(0, min(b, now) - max(a, lo4))
if busy:
    print(f"slot use, last 4 h: {len(busy)} slots, {100*sum(busy.values())/(len(busy)*4*3600):.0f}% busy")

if TSV:
    tags = {r[0] for r in R}; cat = collections.Counter(); tests = collections.Counter(); nc = []; big = 0.0; allt = 0.0
    for line in open(TSV):
        t, l, p, f, ft, ct, n = line.rstrip("\n").split("\t")
        if t not in tags: continue
        ct = float(ct); n = int(n); k = ("lint" if l.startswith("T:clippy") else "named tests" if "named" in l
                                         else "gate check" if l.startswith("T:check-") else "wide/feature")
        cat[k] += ct; tests[k] += int(p)
        if ct > 0:
            allt += ct; nc.append(n)
            if n >= 30: big += ct
    print(f"\ncargo build time in the logs: {allt/3600:.1f} h")
    for k, v in cat.most_common(): print(f"  {k:14s} build {v/3600:6.1f} h ({100*v/max(allt,1):4.1f}%)  tests run {tests[k]}")
    if nc:
        print(f"  median crates compiled per cargo step {St.median(nc)}; steps compiling >=30 crates hold "
              f"{100*big/max(allt,1):.0f}% of build time (dependency rebuilds: get cargo's fingerprint reasons before fixing)")
