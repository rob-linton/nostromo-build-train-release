#!/bin/bash
# lean-watch.sh [hours=6]: XO disk ruling 5. For every (head, step label) run on both a NUMBERED slot (digits, 2b-2g: lean flags
# since they were made) and a LETTERED slot in the window, print DIFFER when the step rc differs (0 vs non-zero). Exit 1 on any.
H=${1:-6}; BH=/var/tmp/lane-fleet/bh.sh
R='cd ~/review_lane/detached 2>/dev/null || exit 0; for f in $(find . -maxdepth 1 -name "*.log" -mmin -'$((H*60))' -printf "%f\n"); do grep -q "disk still at or over 90%" $f && continue; grep -qs "No space left on device" $f $(grep -oE "RAW=[^ ]+" $f | cut -d= -f2) && continue; m=$(stat -c %W $f); grep -oE "^== rc=[0-9]+ T:[^ ]+" $f | sed "s|^|$m $f |"; done'
{ for h in worker_a worker_b; do timeout 200 $BH $h run "$R" 2>/dev/null; done; } | python3 -c '
import sys,re,collections,os
SINCE=int(os.environ.get("LEAN_SINCE","1796139300"))
g=collections.defaultdict(lambda:{"num":set(),"let":set()})
for l in sys.stdin:
    m=re.match(r"(\d+) (\S+)-([0-9a-f]{8})-([a-z0-9]{1,2})\.log == rc=(\d+) (T:\S+)",l)
    if not m: continue
    born,tag,h8,slot,rc,lab=m.groups(); kind="let" if re.fullmatch(r"[a-z]",slot) else "num"
    if kind=="let" and int(born) < SINCE: continue   # lettered slots got the lean flags at SINCE (CHANGES #65)
    g[(h8,lab)][kind].add(("ok" if rc=="0" else "red", tag+"-"+slot))
bad=0; both=0
for (h8,lab),v in sorted(g.items()):
    if not v["num"] or not v["let"]: continue
    both+=1; rn={x[0] for x in v["num"]}; rl={x[0] for x in v["let"]}
    if rn!=rl: bad+=1; print("DIFFER",h8,lab,"numbered",sorted(v["num"]),"lettered",sorted(v["let"]))
print(f"LEAN-WATCH pairs={both} differ={bad}"); sys.exit(1 if bad else 0)'
