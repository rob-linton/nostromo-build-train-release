#!/usr/bin/env python3
"""4/6. Utilisation and loop-level events over time: observer checks.jsonl, sar-hourly.log, slot-mover.log, autocover.log,
main-tip-guard.log, signer rounds, signer TERM rows, node_c-cpu.log."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from a_load import *
anchor, merge, launch = load_anchors()
def table(rows, hdr):
    print("| " + " | ".join(hdr) + " |"); print("|" + "---|" * len(hdr))
    for r in rows: print("| " + " | ".join(str(x) for x in r) + " |")
def m(xs): return f"{sum(xs)/len(xs):.1f}" if xs else "-"
# 1. observer checks
C = [json.loads(l) for l in open("/home/reviewer/src/example-observer/reports/orchestrator/observer-train-loop-2026-12-02/checks.jsonl")]
print(f"## observer checks.jsonl: n={len(C)} checks, {C[0]['at'][:16]}Z .. {C[-1]['at'][:16]}Z")
iv = [(iso(C[i+1]['at']) - iso(C[i]['at'])).total_seconds() / 60 for i in range(len(C) - 1)]
print(f"interval between checks (min): median {pct(iv,50):.0f}, p90 {pct(iv,90):.0f}, max {max(iv):.0f}")
by = collections.defaultdict(list)
for c in C: by[iso(c["at"]).astimezone(AEDT).date()].append(c)
rows = []
for d in sorted(by):
    cs = by[d]; held = []; slots = []; wait = []; idle = []; load = []; l1 = []; l2 = []
    for c in cs:
        hs = c.get("hosts") or {}
        if len(hs) < 2 or any("held" not in h for h in hs.values()): continue
        held.append(sum(h["held"] for h in hs.values())); slots.append(sum(h["slots"] for h in hs.values())); wait.append(sum(h.get("waiting", 0) for h in hs.values()))
        idle += [h["idle"][-1] for h in hs.values() if h.get("idle")]
        ks = sorted(hs); l1.append(hs[ks[0]].get("load1")); l2.append(hs[ks[1]].get("load1"))
    rows.append((d.isoformat(), len(cs), len(held), m(slots), m(held), f"{100*sum(held)/max(1,sum(slots)):.0f}%" if held else "-", m(wait), f"{max(wait) if wait else '-'}", m(idle), m([x for x in l1 if x is not None]), m([x for x in l2 if x is not None]),
                 m([c["merged_60"] for c in cs if c.get("merged_60") is not None]), m([c["open"] for c in cs if c.get("open") is not None]), m([c["ready"] for c in cs if c.get("ready") is not None]), m([len(c.get("ready_green", [])) for c in cs]), m([len(c.get("ready_red", [])) for c in cs]), m([len(c.get("ready_nolog", [])) for c in cs])))
table(rows, ["day (AEDT)", "checks", "with both hosts read", "slots offered (mean)", "slots held (mean)", "held share", "rows waiting (mean)", "max waiting", "CPU idle % (mean of hosts)", "load1 host 1", "load1 host 2", "merged in last 60 min (mean)", "open PRs", "ready PRs", "ready+green", "ready+red", "ready, no test log"])
allheld = [(sum(h["held"] for h in c["hosts"].values()), sum(h["slots"] for h in c["hosts"].values())) for c in C if len(c.get("hosts") or {}) == 2 and all("held" in h for h in c["hosts"].values())]
print(f"all checks with both hosts: n={len(allheld)}; slots held mean {sum(a for a,_ in allheld)/len(allheld):.1f} of {sum(b for _,b in allheld)/len(allheld):.1f} offered ({100*sum(a for a,_ in allheld)/sum(b for _,b in allheld):.0f}%); median held {pct([a for a,_ in allheld],50):.0f}, p10 {pct([a for a,_ in allheld],10):.0f}, p90 {pct([a for a,_ in allheld],90):.0f}")
fl = collections.Counter()
for c in C:
    for f in c.get("flags", []): fl[f.split(":")[0]] += 1
print("flag kinds raised (checks raising each):", fl.most_common(14))
# 2. sar-hourly
print("\n## sar-hourly.log (10-minute sar averages per build host, sampled about hourly)")
sar = collections.defaultdict(list)
for l in open("/var/tmp/lane-nine/sar-hourly.log", errors="replace"):
    mm = re.match(r"(\S+Z) (interim\d) sar \S+ idle=(\S+) sys=(\S+) iowait=(\S+) disk=(\S+) load=(\S+) holders=(\d+) waiters=(\d+) oldest_wait_min=(\d+)", l)
    if mm: sar[mm.group(2)].append((iso(mm.group(1).replace("Z", ":00Z") if len(mm.group(1)) == 17 else mm.group(1)), mm.group(3), mm.group(7), int(mm.group(8)), int(mm.group(9)), int(mm.group(10))))
for h, v in sorted(sar.items()):
    idle = [float(x[1]) for x in v if x[1] != "?"]; load = [float(x[2]) for x in v if x[2] != "?"]
    print(f"{h}: n={len(v)} samples {v[0][0]:%d %b %H:%MZ}..{v[-1][0]:%d %b %H:%MZ}; idle% median {pct(idle,50):.1f} (p10 {pct(idle,10):.1f}, p90 {pct(idle,90):.1f}); load median {pct(load,50):.0f}, p90 {pct(load,90):.0f}, max {max(load):.0f} on 96 cores; samples with load>96: {sum(1 for x in load if x>96)}/{len(load)}; holders median {pct([x[3] for x in v],50):.0f}; waiters median {pct([x[4] for x in v],50):.0f}, p90 {pct([x[4] for x in v],90):.0f}, max {max(x[4] for x in v)}; oldest wait min median {pct([x[5] for x in v],50):.0f}, p90 {pct([x[5] for x in v],90):.0f}, max {max(x[5] for x in v)}")
# 3. slot mover
print("\n## slot-mover.log")
dl = dated_lines("/var/tmp/example-lane/rr/slot-mover.log")
ev = collections.defaultdict(collections.Counter); loads = collections.defaultdict(list); waited = []
for dt, l in dl:
    d = dt.astimezone(AEDT).date(); v = l.split()[1]
    if v == "STAY": continue
    ev[d][v] += 1
    mm = re.search(r"load5/cores worker_a=([\d.]+)/(\d+) worker_b=([\d.]+)/(\d+)", l)
    if mm and v == "PRIO-ROUND": loads[d].append((float(mm.group(1)), float(mm.group(3))))
    mm = re.match(r"\S+ MOVE \S+ queued (\d+) min", l)
    if mm: waited.append(int(mm.group(1)))
keys = ["ROUND", "MOVE", "MOVE-STEP", "MOVE-SKIP", "MOVE-LOST", "STALE", "PRIO-PROPOSE", "PRIO-MOVE", "PRIO-SKIP", "RECONCILE", "MOVER-CAP"]
print(f"{len(dl)} lines, {dl[0][0]:%Y-%m-%dT%H:%MZ} .. {dl[-1][0]:%Y-%m-%dT%H:%MZ} (after that the mover logs to the systemd journal)")
table([[d.isoformat()] + [ev[d][k] for k in keys] + ([f"{pct([a for a,_ in loads[d]],50):.0f}", f"{pct([b for _,b in loads[d]],50):.0f}", f"{100*sum(1 for a,b in loads[d] if a>90 or b>90)/len(loads[d]):.0f}%", f"{100*sum(1 for a,b in loads[d] if a>90 and b>90)/len(loads[d]):.0f}%"] if loads[d] else ["-"] * 4) for d in sorted(ev)],
      ["day (AEDT)"] + keys + ["load5 host1 median", "load5 host2 median", "rounds with a host over the 90 load hold", "rounds with both over"])
print(f"MOVE lines: minutes a row had been queued when moved: n={len(waited)}, median {pct(waited,50):.0f}, p90 {pct(waited,90):.0f}, max {max(waited)}")
# 4. autocover
print("\n## autocover.log (cover-row launcher)")
dl = dated_lines("/var/tmp/example-lane/rr/autocover.log")
ev = collections.defaultdict(collections.Counter)
for dt, l in dl:
    v = l.split()[1].rstrip(":"); d = dt.astimezone(AEDT).date()
    if v == "SKIP": v = "SKIP: " + ("cover already launched" if "already launched" in l else ("not open" if "not open" in l else "other"))
    if v == "HELD": v = "HELD: slotpick HOLD or no pick" if "slotpick HOLD" in l else "HELD: other"
    ev[d][v] += 1
keys = ["LAUNCH", "LAUNCH-BG", "HELD: slotpick HOLD or no pick", "HELD: other", "HELD-STALE", "NONE", "SKIP: cover already launched", "SKIP: not open", "SKIP: other", "TL-HOLD-INT", "RECHECK"]
print(f"{len(dl)} lines, {dl[0][0]:%Y-%m-%dT%H:%MZ} .. {dl[-1][0]:%Y-%m-%dT%H:%MZ}")
table([[d.isoformat()] + [ev[d][k] for k in keys] for d in sorted(ev)] + [["total"] + [sum(ev[d][k] for d in ev) for k in keys]], ["day (AEDT)"] + keys)
# 5. main-tip-guard
print("\n## main-tip-guard.log")
dl = dated_lines("/var/tmp/example-lane/rr/main-tip-guard.log")
ev = collections.defaultdict(collections.Counter); hold_at = None; holds = []
for dt, l in dl:
    w = l.split(); v = w[2].rstrip(":"); d = dt.astimezone(AEDT).date(); ev[d][v] += 1
    if v == "HOLD" and hold_at is None: hold_at = dt
    if v in ("RELEASED", "OK", "PRE-ACCEPTED") and hold_at is not None: holds.append((hold_at, dt)); hold_at = None
keys = ["OK", "HOLD", "RELEASED", "PRE-ACCEPTED", "COULD-NOT-LOOK"]
print(f"{len(dl)} lines, {dl[0][0]:%Y-%m-%dT%H:%MZ} .. {dl[-1][0]:%Y-%m-%dT%H:%MZ}")
table([[d.isoformat()] + [ev[d][k] for k in keys] for d in sorted(ev)] + [["total"] + [sum(ev[d][k] for d in ev) for k in keys]], ["day (AEDT)"] + ["GUARD " + k for k in keys])
hm = [(b - a).total_seconds() / 60 for a, b in holds]
print(f"hold episodes (first HOLD line → next RELEASED/OK): n={len(holds)}, total {sum(hm)/60:.1f} h, median {pct(hm,50):.0f} min, p90 {pct(hm,90):.0f}, max {max(hm):.0f}")
# 6. signer rounds
print("\n## signer rounds (autosign-timer.log)")
R = []
for l in open(f"{S}/signer-rounds.tsv"):
    p = l.rstrip("\n").split("\t"); R.append((iso(p[0]), int(p[2]), int(p[3]) if p[3] else None))
by = collections.defaultdict(list)
for r in R: by[r[0].astimezone(AEDT).date()].append(r)
table([(d.isoformat(), len(v), f"{pct([x[1] for x in v],50):.0f}", f"{pct([x[2] for x in v if x[2]],50)/60:.1f}" if any(x[2] for x in v) else "-", f"{pct([x[2] for x in v if x[2]],90)/60:.1f}" if any(x[2] for x in v) else "-", f"{max([x[2] for x in v if x[2]] or [0])/60:.1f}") for d, v in sorted(by.items())], ["day (AEDT)", "rounds started", "ready PRs graded per round (median)", "round duration p50 (min)", "p90", "max"])
gaps = [(R[i][0], R[i+1][0]) for i in range(len(R) - 1) if (R[i+1][0] - R[i][0]).total_seconds() > 3600]
print(f"rounds: n={len(R)}; start-to-start interval median {pct([(R[i+1][0]-R[i][0]).total_seconds()/60 for i in range(len(R)-1)],50):.0f} min, p90 {pct([(R[i+1][0]-R[i][0]).total_seconds()/60 for i in range(len(R)-1)],90):.0f}; intervals over 60 min: {len(gaps)}:", [(a.astimezone(AEDT).strftime('%d %b %H:%M'), b.astimezone(AEDT).strftime('%d %b %H:%M')) for a, b in gaps])
H = [l.rstrip("\n").split("\t") for l in open(f"{S}/signer-heads.tsv")]
sg = [h for h in H if h[4]]
fs = [(iso(h[4]) - iso(h[3])).total_seconds() / 60 for h in sg]
print(f"PR heads graded: {len(H)} (base main {sum(1 for h in H if h[2]=='main')}, integration {sum(1 for h in H if 'integration' in h[2])}); heads that reached SIGN: {len(sg)} ({100*len(sg)/len(H):.0f}%); first graded → first SIGN (min): median {pct(fs,50):.0f}, p75 {pct(fs,75):.0f}, p90 {pct(fs,90):.0f}, max {max(fs):.0f}; signed in the first round that saw the head: {sum(1 for x in fs if x==0)}")
# 7. TERM rows seen by the signer
term = set(); nostep = collections.Counter(); seen = set()
for l in open("/var/tmp/lane-nine/autosign-timer.log", errors="replace"):
    if "DETACHED-END rc=" in l:
        mm = re.search(r"(\S+)\.log ended DETACHED-END rc=(\w+) (with no step|after \d+ steps)", l)
        if mm and mm.group(1) not in seen:
            seen.add(mm.group(1)); nostep[(mm.group(2), "no step" if "no step" in mm.group(3) else "after steps")] += 1
print("\n## rows the signer read as ended abnormally (distinct row logs, 1 Dec 16:27Z onward; only rows at heads of ready PRs):", dict(nostep), "total", len(seen))
# 8. fleet box cpu
print("\n## node_c-cpu.log (the fleet box that runs the loops)")
ld = []; idle = []
for l in open("/var/tmp/lane-nine/node_c-cpu.log", errors="replace"):
    mm = re.match(r"(\S+Z) ([\d.]+) ([\d.]+) ([\d.]+)", l)
    if mm: ld.append((iso(mm.group(1)), float(mm.group(3))))
    mm = re.match(r"\s+us=(\d+) sy=(\d+) id=(\d+) wa=(\d+)", l)
    if mm: idle.append((int(mm.group(3)), int(mm.group(4))))
print(f"n={len(ld)} samples {ld[0][0]:%d %b %H:%MZ}..{ld[-1][0]:%d %b %H:%MZ}; load5 median {pct([x[1] for x in ld],50):.1f}, p90 {pct([x[1] for x in ld],90):.1f}, max {max(x[1] for x in ld):.1f}; idle% median {pct([x[0] for x in idle],50):.0f}, p10 {pct([x[0] for x in idle],10):.0f}; iowait% median {pct([x[1] for x in idle],50):.0f}, p90 {pct([x[1] for x in idle],90):.0f}")
