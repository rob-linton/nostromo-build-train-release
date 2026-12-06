#!/usr/bin/env python3
"""3/4/6. Row-level analysis.
 Part A: finished-row table with durations and step exit codes (L8's collector, /var/tmp/l8-train-plan/data-rc/interim{1,2}.tsv):
         outcomes, queue wait, run time, slot-hours by kind, final/superseded head share, per-commit times, reruns, flaky signal, busy slots.
 Part B: launch records on the fleet box (rr/launch/*.json, 1-5 Dec UTC) and launch.out file names (14 Nov-5 Dec): rows launched per day by kind,
         rows per PR head, share of launches on superseded heads, repeat launches."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from a_load import *
def table(rows, hdr):
    print("| " + " | ".join(hdr) + " |"); print("|" + "---|" * len(hdr))
    for r in rows: print("| " + " | ".join(str(x) for x in r) + " |")
# PR state as of this pull (6 Dec): merged (pr-table), open, closed-unmerged
PR = {}
for i, l in enumerate(open(f"{S}/pr-table.tsv")):
    if i == 0: hdr = l.rstrip("\n").split("\t"); continue
    p = dict(zip(hdr, l.rstrip("\n").split("\t"))); PR[int(p["pr"])] = dict(state="MERGED", head=p["head_oid"], merged=iso(p["merged"]), headc=iso(p["head_commit"]) if p["head_commit"] else None, draft=False)
for x in json.load(open(f"{S}/gh/open-prs.json")): PR.setdefault(x["number"], dict(state="OPEN", head=x["headRefOid"], draft=x["isDraft"], merged=None, headc=None))
for x in json.load(open(f"{S}/gh/closed-unmerged-prs.json")): PR.setdefault(x["number"], dict(state="CLOSED", head=x["headRefOid"], draft=False, merged=None, headc=None))
def prnum(tag):
    m = re.search(r"(?<!\d)(1[0-9]{4})(?!\d)", tag.split("-")[0])
    return int(m.group(1)) if m else None
def kind(tag, labels=""):
    if tag.startswith("l9union"): return "merged-result check (union)"
    if "check-tests-lane" in labels: return "whole-backend tests-lane"
    if "check-vector-security" in labels: return "vector security suites"
    if tag.startswith("cover"): return "cover row (other gates)"
    if re.match(r"(cut|int)\d*pp", tag): return "release proof"
    if tag.startswith("gated"): return "gated feature row"
    if re.match(r"l\d", tag): return "lane's own row"
    return "other named row"
def what(tag, sha):
    n = prnum(tag)
    if tag.startswith("l9union"): return "merged-result tree"
    if not n: return "no change number in the row name"
    p = PR.get(n)
    if not p: return "change not in the pull (not merged since 6 Oct, not open, not closed since 14 Nov)"
    final = p["head"].startswith(sha[:12])
    if p["state"] == "MERGED": return "merged change, the commit that merged" if final else "merged change, an earlier (superseded) commit"
    if p["state"] == "CLOSED": return "closed without merging"
    return ("open on 6 Dec, current commit" if final else "open on 6 Dec, superseded commit")
print("# PART A: finished rows with durations (collector snapshot of 3 Dec, both build hosts)")
rows = []
for f in sorted(glob.glob("/var/tmp/l8-train-plan/data-rc/interim*.tsv")):
    host = os.path.basename(f)[:-4]
    for l in open(f, errors="replace"):
        p = l.rstrip("\n").split("\t")
        if len(p) < 9 or not p[2] or not p[3]: continue
        try: st = iso(p[2]).timestamp(); secs = int(p[4] or 0); birth = int(p[1])
        except ValueError: continue
        rcs = {}
        for x in p[8].split(","):
            if "=" in x:
                k, v = x.rsplit("=", 1)
                try: rcs.setdefault(k, []).append(int(v))
                except ValueError: pass
        tag = p[7][:-4] if p[7].endswith(".log") else p[7]
        q = birth if 0 < birth <= st else st
        rows.append(dict(host=host, slot=p[0], q=q, st=st, secs=secs, sha=p[3], labels=p[6], tag=tag, rcs=rcs, legacy=p[0] == "legacy"))
t0 = min(r["st"] for r in rows); t1 = max(r["st"] + r["secs"] for r in rows)
tot = sum(r["secs"] for r in rows) / 3600
print(f"rows {len(rows)} (legacy-slot rows {sum(1 for r in rows if r['legacy'])}); first start {datetime.datetime.fromtimestamp(t0,UTC):%Y-%m-%dT%H:%MZ}, last end {datetime.datetime.fromtimestamp(t1,UTC):%Y-%m-%dT%H:%MZ} ({(t1-t0)/3600:.1f} h); slot-hours {tot:.0f}; distinct slots {len({(r['host'],r['slot']) for r in rows})}; distinct commits {len({r['sha'] for r in rows})}; rows per commit {len(rows)/len({r['sha'] for r in rows}):.2f}")
print("only rows with both a START and an END line are in the table: rows cancelled while queued and rows still running at collection are absent")
def outcome(r):
    allrc = [x for v in r["rcs"].values() for x in v]
    if not allrc: return "no step recorded (ended before any step, or log without step lines)"
    last = [v[-1] for v in r["rcs"].values()]
    if any(x not in (0, 143) for x in last): return "red (a step's last exit code non-zero)"
    if any(x == 143 for x in last): return "TERM (a step ended rc=143, no other red)"
    return "green (every step's last exit code 0)"
for r in rows: r["out"] = outcome(r); r["kind"] = kind(r["tag"], r["labels"]); r["what"] = what(r["tag"], r["sha"])
oc = collections.Counter(r["out"] for r in rows); osh = collections.Counter()
for r in rows: osh[r["out"]] += r["secs"] / 3600
print("\n## A1 row outcomes (n rows, share of rows, slot-hours, share of slot-hours)")
table([(k, v, f"{100*v/len(rows):.1f}%", f"{osh[k]:.0f}", f"{100*osh[k]/tot:.1f}%") for k, v in oc.most_common()], ["outcome", "rows", "share", "slot-h", "share of slot-h"])
print("\noutcome by row kind (share of the kind's rows):")
kinds = [k for k, _ in collections.Counter(r["kind"] for r in rows).most_common()]
outs = [k for k, _ in oc.most_common()]
table([[k, sum(1 for r in rows if r["kind"] == k)] + [f"{100*sum(1 for r in rows if r['kind']==k and r['out']==o)/sum(1 for r in rows if r['kind']==k):.0f}%" for o in outs] for k in kinds], ["kind", "rows"] + [o.split(" (")[0] for o in outs])
steps = [(k, x) for r in rows for k, v in r["rcs"].items() for x in v]
sc = collections.Counter("rc=0" if x == 0 else ("rc=143 (TERM)" if x == 143 else ("rc=137 (KILL)" if x == 137 else ("rc=124 (timeout)" if x == 124 else "other non-zero"))) for _, x in steps)
print(f"\nstep exit codes, n={len(steps)} step results:", {k: f"{v} ({100*v/len(steps):.1f}%)" for k, v in sc.most_common()})
rc_hist = collections.Counter(x for _, x in steps if x != 0); print("non-zero exit codes:", rc_hist.most_common(10))
print("\n## A2 queue wait (queued = log file birth → REMOTE-RUN START) and run time, minutes")
def st(label, xs):
    return [label, len(xs)] + [f"{pct(xs,p):.1f}" for p in (50, 75, 90, 99)] + [f"{max(xs):.0f}", f"{sum(xs)/len(xs):.1f}"]
W = [(r["st"] - r["q"]) / 60 for r in rows]; Rn = [r["secs"] / 60 for r in rows]
table([st("wait, all rows", W)] + [st("wait, " + k, [(r["st"] - r["q"]) / 60 for r in rows if r["kind"] == k]) for k in kinds], ["", "n", "p50", "p75", "p90", "p99", "max", "mean"])
print(f"rows that waited over 10 min: {100*sum(1 for w in W if w>10)/len(W):.0f}%; over 60 min: {100*sum(1 for w in W if w>60)/len(W):.0f}%")
table([st("run, all rows", Rn)] + [st("run, " + k, [r["secs"] / 60 for r in rows if r["kind"] == k]) for k in kinds], ["", "n", "p50", "p75", "p90", "p99", "max", "mean"])
print("\n## A3 slot-hours by row kind")
ks = collections.Counter(); kn = collections.Counter()
for r in rows: ks[r["kind"]] += r["secs"] / 3600; kn[r["kind"]] += 1
table([(k, f"{v:.0f}", f"{100*v/tot:.1f}%", kn[k], f"{60*v/kn[k]:.0f}") for k, v in ks.most_common()], ["kind", "slot-h", "share", "rows", "mean min"])
print("\n## A4 slot-hours by what the row tested (PR state as of 6 Dec 2026)")
ws = collections.Counter(); wn = collections.Counter()
for r in rows: ws[r["what"]] += r["secs"] / 3600; wn[r["what"]] += 1
table([(k, f"{v:.0f}", f"{100*v/tot:.1f}%", wn[k], f"{100*wn[k]/len(rows):.1f}%") for k, v in ws.most_common()], ["what", "slot-h", "share of slot-h", "rows", "share of rows"])
print("\n## A5 per commit (all its rows): first row queued → last row finished, minutes; and cover rows per (PR, commit)")
by = collections.defaultdict(list)
for r in rows: by[r["sha"]].append(r)
span = [(max(x["st"] + x["secs"] for x in v) - min(x["q"] for x in v)) / 60 for v in by.values()]
print(f"commits {len(by)}: span median {pct(span,50):.0f}, p90 {pct(span,90):.0f}, max {max(span):.0f}; rows per commit mean {len(rows)/len(by):.2f}, median {pct([len(v) for v in by.values()],50):.0f}, p90 {pct([len(v) for v in by.values()],90):.0f}, max {max(len(v) for v in by.values())}")
cv = collections.defaultdict(list)
for r in rows:
    if r["tag"].startswith("cover") and prnum(r["tag"]): cv[(prnum(r["tag"]), r["sha"])].append(r)
cs = [(max(x["st"] + x["secs"] for x in v) - min(x["q"] for x in v)) / 60 for v in cv.values()]; cw = [sum(x["secs"] for x in v) / 60 for v in cv.values()]
print(f"cover rows: {sum(len(v) for v in cv.values())} rows over {len(cv)} (PR, commit) heads; first queued → last finished median {pct(cs,50):.0f} min, p90 {pct(cs,90):.0f}; slot-minutes of work per head median {pct(cw,50):.0f}, p90 {pct(cw,90):.0f}; rows per head median {pct([len(v) for v in cv.values()],50):.0f}")
cwait = [(r["st"] - r["q"]) / 60 for v in cv.values() for r in v]
print(f"cover-row queue wait: median {pct(cwait,50):.0f} min, p90 {pct(cwait,90):.0f}, p99 {pct(cwait,99):.0f} (n={len(cwait)})")
print("\n## A6 repeat runs of the same step on the same commit, and the red-then-green (flaky) signal")
sl = collections.defaultdict(list)
for r in rows:
    for k, v in r["rcs"].items(): sl[(r["sha"], k)].append((r["st"], v[-1], r["secs"] / max(1, len(r["rcs"])), r["tag"]))
multi = {k: sorted(v) for k, v in sl.items() if len(v) > 1}
rep_h = sum(x[2] for v in multi.values() for x in v[1:]) / 3600
rg = []; gr = []
for k, v in multi.items():
    reds = [x for x in v if x[1] not in (0, 143)]; greens = [x for x in v if x[1] == 0]
    if reds and greens:
        if min(x[0] for x in reds) < max(x[0] for x in greens): rg.append(k)
        if min(x[0] for x in greens) < max(x[0] for x in reds): gr.append(k)
print(f"(commit, step) pairs: {len(sl)}; run more than once: {len(multi)} ({100*len(multi)/len(sl):.1f}%); repeat runs {sum(len(v)-1 for v in multi.values())}; slot-hours in repeats (row time split evenly over its steps) {rep_h:.0f} ({100*rep_h/tot:.1f}%)")
print(f"pairs with a red run followed by a green run of the SAME step on the SAME commit: {len(rg)} ({100*len(rg)/len(multi):.1f}% of repeated pairs, {100*len(rg)/len(sl):.2f}% of all pairs); green then red: {len(gr)}")
print("  by step (red→green pairs):", collections.Counter(re.sub(r"\[.*", "", k[1]) for k in rg).most_common(12))
anyred = sum(1 for k, v in sl.items() if any(x[1] not in (0, 143) for x in v))
print(f"  (commit, step) pairs with at least one red run: {anyred}; of them later green on the same commit: {len(rg)} ({100*len(rg)/max(1,anyred):.1f}%)")
print("\n## A7 busy slots per minute (exact occupancy from row start/end), trimmed 5 h at each edge")
lo = int(t0 + 5 * 3600); hi = int(t1 - 5 * 3600); occ = collections.Counter(); sl_seen = collections.defaultdict(set)
for r in rows:
    a = max(r["st"], lo); b = min(r["st"] + r["secs"], hi); m = int(a // 60)
    while m * 60 < b:
        occ[m] += (min(b, (m + 1) * 60) - max(a, m * 60)) / 60; m += 1
mins = [occ.get(m, 0) for m in range(lo // 60, hi // 60)]
print(f"window {datetime.datetime.fromtimestamp(lo,UTC):%d %b %H:%MZ} .. {datetime.datetime.fromtimestamp(hi,UTC):%d %b %H:%MZ}: mean {sum(mins)/len(mins):.1f}, median {pct(mins,50):.1f}, p10 {pct(mins,10):.1f}, p90 {pct(mins,90):.1f}, max {max(mins):.1f}; untrimmed mean busy = slot-hours / window hours = {tot/((t1-t0)/3600):.1f}")
with open(f"{S}/rows-finished.tsv", "w") as o:
    o.write("host\tslot\tqueued_epoch\tstart_epoch\tsecs\tsha\ttag\tkind\toutcome\twhat\n")
    for r in rows: o.write("\t".join(str(x) for x in (r["host"], r["slot"], int(r["q"]), int(r["st"]), r["secs"], r["sha"], r["tag"], r["kind"], r["out"], r["what"])) + "\n")

print("\n# PART B: launch records (rr/launch/*.json), every row queued from the fleet box")
LR = []
for l in open(f"{S}/launch-records.tsv"):
    p = l.rstrip("\n").split("\t")
    if not p[1]: continue
    LR.append(dict(tag=p[0], t=float(p[1]), sha=p[2], slot=p[3], script=p[4]))
def kind2(r):
    t = r["tag"]
    if r["script"] == "queue-X-l9union.sh": return "merged-result check (union)"
    if t.startswith("cover"): return "cover row"
    if t.startswith("gated") or r["script"].startswith("queue-X-gated"): return "gated feature row"
    if r["script"] == "queue-X-chatfull.sh": return "chat full-suite row"
    if re.match(r"l\d", t): return "lane's own row"
    return "other named row"
print(f"launches {len(LR)}; {datetime.datetime.fromtimestamp(min(r['t'] for r in LR),UTC):%Y-%m-%dT%H:%MZ} .. {datetime.datetime.fromtimestamp(max(r['t'] for r in LR),UTC):%Y-%m-%dT%H:%MZ}; distinct slots {len({r['slot'] for r in LR})}; distinct commits {len({r['sha'] for r in LR})}")
days = sorted({datetime.datetime.fromtimestamp(r["t"], AEDT).date() for r in LR}); k2 = [k for k, _ in collections.Counter(kind2(r) for r in LR).most_common()]
dk = collections.Counter((datetime.datetime.fromtimestamp(r["t"], AEDT).date(), kind2(r)) for r in LR)
print("\n## B1 rows launched per day (AEDT) by kind")
table([[d.isoformat(), sum(dk[(d, k)] for k in k2)] + [dk[(d, k)] for k in k2] + [len({r["sha"] for r in LR if datetime.datetime.fromtimestamp(r["t"], AEDT).date() == d})] for d in days], ["day (AEDT)", "launches"] + k2 + ["distinct commits"])
nu = [r for r in LR if kind2(r) != "merged-result check (union)"]
bysha = collections.defaultdict(list)
for r in nu: bysha[r["sha"]].append(r)
xs = [len(v) for v in bysha.values()]
print(f"\n## B2 launches per commit (unions excluded): commits {len(bysha)}, mean {sum(xs)/len(xs):.2f}, median {pct(xs,50):.0f}, p90 {pct(xs,90):.0f}, p99 {pct(xs,99):.0f}, max {max(xs)}")
ph = collections.defaultdict(set); pl = collections.Counter()
for r in nu:
    n = prnum(r["tag"])
    if n: ph[n].add(r["sha"]); pl[n] += 1
hs = [len(v) for v in ph.values()]
print(f"PR numbers named in row tags: {len(ph)}; commits (heads) tested per PR: mean {sum(hs)/len(hs):.2f}, median {pct(hs,50):.0f}, p90 {pct(hs,90):.0f}, max {max(hs)}; launches per PR: median {pct(list(pl.values()),50):.0f}, p90 {pct(list(pl.values()),90):.0f}, max {max(pl.values())}")
print("\n## B3 launches by what they tested (PR state as of 6 Dec 2026; counts of launches, not time)")
wc = collections.Counter(what(r["tag"], r["sha"]) for r in LR)
table([(k, v, f"{100*v/len(LR):.1f}%") for k, v in wc.most_common()], ["what", "launches", "share"])
mg = [r for r in LR if what(r["tag"], r["sha"]).startswith("merged change")]
late = sum(1 for r in mg if "superseded" in what(r["tag"], r["sha"]) and PR[prnum(r["tag"])]["headc"] and r["t"] > PR[prnum(r["tag"])]["headc"].timestamp())
sup = sum(1 for r in mg if "superseded" in what(r["tag"], r["sha"]))
print(f"merged changes only: launches {len(mg)}, on the commit that merged {len(mg)-sup} ({100*(len(mg)-sup)/len(mg):.1f}%), on a superseded commit {sup} ({100*sup/len(mg):.1f}%); superseded-commit launches queued AFTER the final head's commit time: {late} ({100*late/max(1,sup):.0f}% of superseded)")
byd = collections.defaultdict(lambda: [0, 0])
for r in mg:
    d = datetime.datetime.fromtimestamp(r["t"], AEDT).date(); byd[d][0] += 1; byd[d][1] += "superseded" in what(r["tag"], r["sha"])
table([(d.isoformat(), v[0], v[1], f"{100*v[1]/v[0]:.0f}%") for d, v in sorted(byd.items())], ["day (AEDT)", "launches for since-merged changes", "on superseded commits", "share"])
print("\n## B4 repeat launches: same row name (tag without its slot suffix) launched more than once")
base = collections.Counter(r["tag"].rsplit("-", 1)[0] for r in LR)
rep = {k: v for k, v in base.items() if v > 1}
print(f"distinct row names {len(base)}; launched more than once {len(rep)} ({100*len(rep)/len(base):.1f}%); extra launches {sum(v-1 for v in rep.values())} ({100*sum(v-1 for v in rep.values())/len(LR):.1f}% of all launches); max launches of one name {max(base.values())}")
cb = collections.Counter(r["tag"].rsplit("-", 1)[0] for r in LR if r["tag"].startswith("cover"))
print(f"cover rows: names {len(cb)}, launched more than once {sum(1 for v in cb.values() if v>1)} ({100*sum(1 for v in cb.values() if v>1)/len(cb):.1f}%), extra launches {sum(v-1 for v in cb.values() if v>1)}")
print("\n## B5 launch.out files in rr/ (one per launch attempt from this box; 14 Nov - 6 Dec), per week and name family")
fam = collections.defaultdict(collections.Counter); tot2 = collections.Counter()
for l in open(f"{S}/rr-files.tsv"):
    p = l.rstrip("\n").split("\t")
    if not p[0].endswith(".launch.out"): continue
    dt = datetime.datetime.fromtimestamp(float(p[2]), UTC); w = week_of(dt); t = p[0]
    k = "union" if t.startswith("l9union") else ("cover" if t.startswith("cover") else ("gated" if t.startswith("gated") else ("pre-merge (pre-)" if t.startswith("pre-") else ("lane rows (l<N>…)" if re.match(r"l\d", t) else "other"))))
    fam[w][k] += 1; tot2[w] += 1
fk = ["cover", "lane rows (l<N>…)", "gated", "union", "pre-merge (pre-)", "other"]
table([[w.isoformat(), tot2[w]] + [fam[w][k] for k in fk] for w in sorted(fam)], ["week starting (Mon, AEDT)", "launch.out files"] + fk)
