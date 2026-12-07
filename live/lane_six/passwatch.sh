#!/bin/bash
# passwatch.sh <after-line>: wait for the next placer pass after line N of tlplace.out; census at its first line and at its end; summarise; exit.
set -u; O=/tmp/lane_six/tlplace/tlplace.out; RR=/var/tmp/example-lane/rr; N=$1
cen() { cd $RR; for h in worker_a worker_b; do f=/tmp/lane_six/free-i${h#interim}.sh; o=$(timeout 60 bash ssh-interim.sh $h < $f 2>/dev/null); fr=$(echo "$o" | sed -n 2p); echo "  CENSUS $(date -u +%TZ) $h load1=$(echo "$o" | head -n1) free=$(echo $fr | wc -w) [${fr:-none}]"; done; }
for i in $(seq 1 120); do [ $(wc -l < $O) -gt $N ] && break; sleep 10; done
echo "PASS first line: $(sed -n "$((N+1))p" $O | cut -c1-120)"; cen
for i in $(seq 1 400); do sed -n "$((N+1)),\$p" $O | grep -qE 'REPASS|TLPLACE-END|STOP file|NO-PICK' && break; sleep 15; done
E=$(sed -n "$((N+1)),\$p" $O | grep -nE 'REPASS|TLPLACE-END|STOP file|NO-PICK' | head -n1 | cut -d: -f1); E=$((N+E))
echo "PASS lines $((N+1))-$E end: $(sed -n "${E}p" $O | cut -c1-120)"
sed -n "$((N+1)),${E}p" $O | awk '{print $2}' | sort | uniq -c | sed 's/^/  KIND /'
sed -n "$((N+1)),${E}p" $O | grep SKIP-NOTDUE | sed -E 's/.*why=//' | cut -c1-48 | sed -E 's/\([0-9]+ min ago\)/(N min ago)/' | sort | uniq -c | sed 's/^/  WHY /'
sed -n "$((N+1)),${E}p" $O | grep -E 'START |WC-DUE|LOOKFAIL|FALLBACK|NO-PICK|LAUNCH-FAILED' | cut -c1-200 | sed 's/^/  ITEM /'
cen; echo "NEXT-N=$E"
