#!/usr/bin/env python3
"""Read-only extraction of small train state files into TSVs in the scratch folder:
 gated-ok receipts (head, mtime, first line), union status files (tree, mtime, status, tag), launch records (tag, t, sha, slot, script),
 launch.out file names + mtimes (already in rr-files.tsv), signer log (first SIGN / first verdict per PR head; round times)."""
import os, sys, re, json, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
G = "/var/tmp/example-lane/gated-ok"
with open(f"{S}/gated-ok.tsv", "w") as o:
    for n in sorted(os.listdir(G)):
        p = os.path.join(G, n)
        if not re.fullmatch(r"[0-9a-f]{40}", n) or not os.path.isfile(p): continue
        try: first = open(p, errors="replace").readline().rstrip("\n")
        except OSError: continue
        m = re.match(r"#(\d+) ([0-9a-f]{40}) (\S+) (.*)", first)
        o.write(f"{n}\t{os.path.getmtime(p):.0f}\t{m.group(1) if m else ''}\t{m.group(3) if m else ''}\t{(m.group(4) if m else first)[:160]}\n")
U = "/var/tmp/lane-nine/union"
with open(f"{S}/union-status.tsv", "w") as o:
    for n in sorted(os.listdir(U)):
        p = os.path.join(U, n)
        if not re.fullmatch(r"[0-9a-f]{40}", n) or not os.path.isfile(p): continue
        first = open(p, errors="replace").readline().rstrip("\n").split()
        o.write(f"{n}\t{os.path.getmtime(p):.0f}\t{first[0] if first else ''}\t{first[1] if len(first) > 1 else ''}\n")
L = "/var/tmp/example-lane/rr/launch"
with open(f"{S}/launch-records.tsv", "w") as o:
    for n in sorted(os.listdir(L)):
        if not n.endswith(".json"): continue
        try: d = json.load(open(os.path.join(L, n), errors="replace"))
        except Exception: continue
        env = d.get("env", "")
        o.write("\t".join(str(x) for x in (d.get("tag", n[:-5]), d.get("t", ""), d.get("sha", ""), d.get("slot", ""), os.path.basename(d.get("script", "")), d.get("heavy", ""),
                                           "U_CHAT=1" in env, (d.get("args", "") or "")[:80].replace("\t", " "))) + "\n")
# signer log
first_sign = {}; first_seen = {}; last_refuse_before_sign = {}; rounds = []; cur = None; nver = 0
with open("/var/tmp/lane-nine/autosign-timer.log", errors="replace") as f:
    for l in f:
        if l.startswith("== 2026"):
            m = re.match(r"== (\S+Z) round (\d+) ready: (.*)", l)
            if m: cur = iso(m.group(1)); rounds.append([cur, int(m.group(2)), len(m.group(3).split()), None])
        elif l.startswith("== round"):
            m = re.match(r"== round (\d+) done in (\d+) s", l)
            if m and rounds: rounds[-1][3] = int(m.group(2))
        elif l.startswith("#") and cur:
            m = re.match(r"#(\d+) ([0-9a-f]{8}) base=(\S+) (SIGN|REFUSE)", l)
            if not m: continue
            nver += 1; k = (int(m.group(1)), m.group(2))
            if k not in first_seen: first_seen[k] = (cur, m.group(3))
            if m.group(4) == "SIGN" and k not in first_sign: first_sign[k] = cur
            if m.group(4) == "REFUSE" and k not in first_sign: last_refuse_before_sign[k] = cur
with open(f"{S}/signer-heads.tsv", "w") as o:
    for k, (t, b) in sorted(first_seen.items()):
        o.write(f"{k[0]}\t{k[1]}\t{b}\t{t.isoformat()}\t{first_sign[k].isoformat() if k in first_sign else ''}\t{last_refuse_before_sign[k].isoformat() if k in last_refuse_before_sign else ''}\n")
with open(f"{S}/signer-rounds.tsv", "w") as o:
    for r in rounds: o.write(f"{r[0].isoformat()}\t{r[1]}\t{r[2]}\t{r[3] if r[3] is not None else ''}\n")
print("gated-ok", sum(1 for _ in open(f"{S}/gated-ok.tsv")), "union-status", sum(1 for _ in open(f"{S}/union-status.tsv")), "launch-records", sum(1 for _ in open(f"{S}/launch-records.tsv")),
      "signer heads", len(first_seen), "signed heads", len(first_sign), "rounds", len(rounds), "verdict lines", nver)
