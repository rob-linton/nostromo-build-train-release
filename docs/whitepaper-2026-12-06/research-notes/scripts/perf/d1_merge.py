#!/usr/bin/env python3
"""3/4. Merge-loop internals from automerge.log (main) and automerge-l9.log (integration): events per day, refusal reasons,
STOP events, loop silences, signed->merged, union-launch->merged."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from a_load import *
anchor, merge, launch = load_anchors()
def table(rows, hdr):
    print("| " + " | ".join(hdr) + " |"); print("|" + "---|" * len(hdr))
    for r in rows: print("| " + " | ".join(str(x) for x in r) + " |")
def reason(l):
    r = re.sub(r"^\S+ REFUSE #\d+ ", "", l)
    if "HOLD" in r and "slotpick" in r: return "union launch refused: load hold (slotpick HOLD)"
    if r.startswith("head moved"): return "head moved (new push after sign)"
    if "hold label" in r: return "hold label (train-hold / hold)"
    if r.startswith("union check pending"): return "union check pending"
    if r.startswith("union check launched"):
        return "union check launched this pass" if "UNION-TREE" in r else "union launch error (" + ("control pending" if "control pending" in r else "other") + ")"
    if r.startswith("not its turn") or r.startswith("chain order") or "IN-ORDER" in r: return "order: an earlier member must merge first"
    if r.startswith("CI PENDING"): return "CI pending"
    if r.startswith("draft"): return "draft"
    if r.startswith("state MERGED") or r.startswith("state CLOSED"): return "already merged/closed"
    if r.startswith("sim: merge-tree"): return "merge conflict (merge-tree rc!=0)"
    if r.startswith("needs a green"): return "needs a green gate row"
    if r.startswith("no grading receipt"): return "no signer receipt"
    if r.startswith("gh view failed"): return "GitHub API read failed"
    if r.startswith("stack carry"): return "stack carry: owner rebases"
    if "union" in r and ("FAIL" in r or "red" in r.lower()): return "union check red"
    return "other: " + re.sub(r"[0-9a-f]{7,}", "H", re.sub(r"#\d+", "#N", r))[:50]
gated = {}
for l in open(f"{S}/gated-ok.tsv"):
    p = l.rstrip("\n").split("\t"); gated[p[0]] = (datetime.datetime.fromtimestamp(float(p[1]), UTC), p[2], p[3])
fs = {}
for l in open(f"{S}/signer-heads.tsv"):
    p = l.rstrip("\n").split("\t"); fs[(int(p[0]), p[1])] = (iso(p[3]), iso(p[4]) if p[4] else None)
prt = {}
for i, l in enumerate(open(f"{S}/pr-table.tsv")):
    if i == 0: hdr = l.rstrip("\n").split("\t"); continue
    p = dict(zip(hdr, l.rstrip("\n").split("\t"))); prt[int(p["pr"])] = p
ust = {}
for l in open(f"{S}/union-status.tsv"):
    p = l.rstrip("\n").split("\t"); ust[p[0][:8]] = (float(p[1]), p[2], p[3])
for name, path in (("MAIN merge loop (rr/automerge.log)", "/var/tmp/example-lane/rr/automerge.log"), ("INTEGRATION merge loop (rr/automerge-l9.log)", "/var/tmp/example-lane/rr/automerge-l9.log")):
    dl, dis = dated_lines_anchored(path, anchor)
    print(f"\n## {name}: {len(dl)} lines, {dl[0][0]:%Y-%m-%dT%H:%MZ} .. {dl[-1][0]:%Y-%m-%dT%H:%MZ}")
    ev = collections.defaultdict(collections.Counter); rs = collections.Counter(); rsd = collections.defaultdict(collections.Counter)
    stops = []; first_line = {}; last_hold = {}; uok = {}; ulaunch = {}; merged = []
    prev = None; silences = []
    for dt, l in dl:
        d = dt.astimezone(AEDT).date(); w = l.split()
        v = w[1] if len(w) > 1 else "?"
        if prev and (dt - prev).total_seconds() > 900: silences.append((prev, dt))
        prev = dt
        m = re.match(r"\S+ \S+ #(\d+)", l); pr = int(m.group(1)) if m else None
        if pr and pr not in first_line: first_line[pr] = dt
        if v == "AUTOMERGED":
            m = re.match(r"\S+ AUTOMERGED #(\d+) (\w+) -> (\S+) ([0-9a-f]{40})", l)
            ev[d]["AUTOMERGED -> " + ("main" if m.group(3) == "main" else "integration")] += 1
            merged.append((dt, int(m.group(1)), m.group(2), m.group(3), m.group(4)))
        elif v == "REFUSE":
            r = reason(l); rs[r] += 1; rsd[d][r] += 1; ev[d]["REFUSE"] += 1
            if "hold label" in l: last_hold[pr] = dt
            m2 = re.search(r"union check launched on merged tree (\w+): UNION-TREE", l)
            if m2: ulaunch.setdefault(pr, []).append(dt)
        elif v == "STOP":
            ev[d]["STOP"] += 1; stops.append((dt, l))
        elif v == "UNION-OK":
            ev[d][v] += 1; uok.setdefault(pr, dt)
        else: ev[d][v] += 1
    keys = ["AUTOMERGED -> main", "AUTOMERGED -> integration", "STOP", "REFUSE", "UNION-OK", "TREE-EQ", "DOCS-MD-ONLY", "RE-ASK", "WITHDRAWN", "TIP-CHECK", "TIP-RELAUNCH", "TIP-OK", "BATCH-LANDED", "STACK-CARRY", "CWT-OK"]
    keys = [k for k in keys if any(ev[d][k] for d in ev)]
    print("\nevents per day (AEDT day of the event):"); table([[d.isoformat()] + [ev[d][k] for k in keys] for d in sorted(ev)] + [["total"] + [sum(ev[d][k] for d in ev) for k in keys]], ["day (AEDT)"] + keys)
    print(f"\nREFUSE reasons, n={sum(rs.values())} refusal lines (one per queue member per ~2 min pass, so a count of passes, not of PRs):")
    table([(k, v, f"{100*v/sum(rs.values()):.1f}%") for k, v in rs.most_common(18)], ["reason", "lines", "share"])
    print("\nload-hold refusals per day:", {d.isoformat(): rsd[d]["union launch refused: load hold (slotpick HOLD)"] for d in sorted(rsd) if rsd[d]["union launch refused: load hold (slotpick HOLD)"]})
    print(f"\nSTOP events n={len(stops)}:")
    sc = collections.Counter()
    for dt, l in stops:
        r = re.sub(r"^\S+ STOP #\d+ ", "", l); r = re.sub(r"[0-9a-f]{7,}", "H", r); r = re.sub(r"\d+", "N", r); sc[r[:90]] += 1
    table([(k, v) for k, v in sc.most_common(12)], ["STOP reason (numbers folded)", "n"])
    print(f"\nlog silences longer than 15 min (no line written; the loop writes a REFUSE per member per pass while a queue exists): n={len(silences)}, total {sum((b-a).total_seconds() for a,b in silences)/3600:.1f} h")
    table([(a.astimezone(AEDT).strftime("%a %d %b %H:%M"), b.astimezone(AEDT).strftime("%a %d %b %H:%M"), f"{(b-a).total_seconds()/60:.0f}") for a, b in silences if (b - a).total_seconds() > 1800], ["from (AEDT)", "to (AEDT)", "minutes"])
    # signed -> merged
    rows = []
    for dt, pr, h8, br, msha in merged:
        g = next((v for k, v in gated.items() if k.startswith(h8)), None)
        s = fs.get((pr, h8))
        t_sign = s[1] if s and s[1] else None
        t_rec = g[0] if g else None
        signed = min([t for t in (t_sign, t_rec) if t and t <= dt], default=None)
        p = prt.get(pr)
        rows.append(dict(pr=pr, merged=dt, sign_log=t_sign, receipt=t_rec, signed=signed, first=first_line.get(pr), hold=last_hold.get(pr), uok=uok.get(pr), ul=ulaunch.get(pr), typ=p["type"] if p else "?", br=br,
                         lastpush=(iso(p["head_commit"]) if p and p["head_commit"] else None), created=iso(p["created"]) if p else None))
    def mins(a, b): return (b - a).total_seconds() / 60 if a and b and b >= a else None
    def st(label, xs):
        xs = [x for x in xs if x is not None]
        return [label, len(xs)] + ([f"{pct(xs,p):.0f}" for p in (50, 75, 90, 99)] + [f"{max(xs):.0f}"] if xs else ["-"] * 5)
    print(f"\ntimings for the {len(rows)} AUTOMERGED changes (minutes):")
    T = [st("first SIGN in signer log (same head) → merged", [mins(r["sign_log"], r["merged"]) for r in rows]),
         st("signer receipt file mtime (gated-ok/<head>) → merged", [mins(r["receipt"], r["merged"]) for r in rows]),
         st("signed (earlier of the two) → merged", [mins(r["signed"], r["merged"]) for r in rows]),
         st("first line about the PR in the merge-loop log → merged", [mins(r["first"], r["merged"]) for r in rows]),
         st("last hold-label refusal → merged (PRs that were held)", [mins(r["hold"], r["merged"]) for r in rows]),
         st("signed → merged, PRs never refused for a hold label", [mins(r["signed"], r["merged"]) for r in rows if not r["hold"]]),
         st("signed → merged, PRs refused for a hold label at least once", [mins(r["signed"], r["merged"]) for r in rows if r["hold"]]),
         st("head commit → signed", [mins(r["lastpush"], r["signed"]) for r in rows]),
         st("UNION-OK first logged → merged", [mins(r["uok"], r["merged"]) for r in rows]),
         st("head commit → merged (same PRs)", [mins(r["lastpush"], r["merged"]) for r in rows])]
    table(T, ["interval", "n", "p50", "p75", "p90", "p99", "max"])
    print("\nsigned → merged by day of merge (AEDT), minutes:")
    bd = collections.defaultdict(list)
    for r in rows: bd[r["merged"].astimezone(AEDT).date()].append(r)
    table([st(d.isoformat(), [mins(r["signed"], r["merged"]) for r in bd[d]]) + [sum(1 for r in bd[d] if r["hold"])] for d in sorted(bd)], ["day merged (AEDT)", "n with sign time", "p50", "p75", "p90", "p99", "max", "of the day's merges, n once held by label"])
    print("\nsigned → merged by change type, minutes:")
    bt = collections.defaultdict(list)
    for r in rows: bt[r["typ"]].append(r)
    table([st(t, [mins(r["signed"], r["merged"]) for r in bt[t]]) for t in sorted(bt, key=lambda t: -len(bt[t]))], ["type", "n", "p50", "p75", "p90", "p99", "max"])
    nomatch = sum(1 for r in rows if not r["signed"])
    print(f"merged changes with no sign time found (no receipt for the head and no SIGN line): {nomatch}")
    with open(f"{S}/merge-rows-{'main' if 'MAIN' in name else 'int'}.tsv", "w") as o:
        o.write("pr\tbranch\tmerged\tsigned\tfirst_log_line\tlast_hold_refusal\tunion_ok\ttype\n")
        for r in rows: o.write("\t".join(str(x) for x in (r["pr"], r["br"], r["merged"].isoformat(), r["signed"].isoformat() if r["signed"] else "", r["first"].isoformat() if r["first"] else "", r["hold"].isoformat() if r["hold"] else "", r["uok"].isoformat() if r["uok"] else "", r["typ"])) + "\n")
