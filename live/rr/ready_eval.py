#!/usr/bin/env python3
"""ready_eval.py <pr> <head40> <run>: reads the train2 daemon journal (-o cat) on stdin; prints READY-OK or NO-READY.
READY-OK only if (1) a line has the daemon's own READY form, anchored at the start:
  `<YYYY-MM-DDTHH:MM:SSZ> notice lane=<lane> pr=<pr>: READY: #<pr> at <head40> (green in run <run>,`
(so a `notice held (daemon stopping) ...` line never counts), and (2) NO later line withdraws or reds that PR:
  `WITHDRAWN: #<pr>` (any sha form), `#<pr> at <head8> rode again and is RED`, `SIDE SOLO #<pr>`, any later line naming
  #<pr> or pr=<pr>: with RED or SPLIT as a word, or a later `launched run=<other run> members=...#<pr>` (fail closed: an
  over-broad veto only stops the chain). Limit: the journal is the only source; a check of the daemon's per-run results
  would be stronger. XO 29 Nov (pilot reviews: MED1, MED2, then H1, H2, MED3)."""
import re, sys
pr, head, run = sys.argv[1:4]
if not (pr.isdigit() and re.fullmatch(r"[0-9a-f]{40}", head) and re.fullmatch(r"train2-union-\d{8}T\d{6}Z", run)):
    print("NO-READY (bad arguments)"); sys.exit(0)
P = re.escape(pr); H = re.escape(head)
ready = re.compile(rf"^\d{{4}}-\d\d-\d\dT\d\d:\d\d:\d\dZ notice lane=\S+ pr={P}: READY: #{P} at {H} \(green in run {re.escape(run)},")
veto = [re.compile(rf"WITHDRAWN: #{P}\b"),                       # any sha form (the carried-mate WITHDRAWN prints 8 chars)
        re.compile(rf"#{P} at {re.escape(head[:8])}\w* rode again and is RED"),
        re.compile(rf"#{P}\b.*\b(?:RED|SPLIT)\b"), re.compile(rf"\b(?:RED|SPLIT)\b.*#{P}\b"),
        re.compile(rf"\bpr={P}:.*\b(?:RED|SPLIT)\b"),               # the daemon's RED / SPLIT notices name the PR as pr=N
        re.compile(rf"SIDE SOLO #{P}\b")]
# A later union that includes the PR (any run other than RUN): with side solo off a SPLIT prints no per-PR line, so a
# re-ride is refused outright (fail closed; a green re-ride writes no new READY line either). Pilot review MED3.
relaunch = re.compile(rf"launched run=(\S+) members=\S*#{P}\b")
lines = sys.stdin.read().splitlines()
idx = next((i for i, l in enumerate(lines) if ready.match(l)), None)
if idx is None: print("NO-READY (no READY line)"); sys.exit(0)
for l in lines[idx + 1:]:
    if any(v.search(l) for v in veto): print("NO-READY (vetoed after READY: " + l[:120] + ")"); sys.exit(0)
    m = relaunch.search(l)
    if m and m.group(1) != run: print("NO-READY (rode again in a later union " + m.group(1) + ")"); sys.exit(0)
print("READY-OK")
