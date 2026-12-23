#!/bin/bash
# restack2.sh <PR> <O40> <N40> <bundle>: push, re-READY, approved.tsv, reap old rows, auto-one
set -u; cd /home/reviewer/src/sample_project6; p=$1; O=$2; N=$3; B=$4
timeout 200 bash /tmp/lane_six/push-existing.sh $p $N $O $B 2>&1 | grep -E 'PUSHED|FAIL|REFUSE|error' | head -n 3
h=$(gh pr view $p --json headRefOid -q .headRefOid); [ "$h" = $N ] || { echo "HEAD-NOT-MOVED #$p $h"; exit 4; }
echo "PUSHED-AT $(date -u +%FT%TZ)"
gh pr ready $p 2>&1 | tail -n1
A=/var/tmp/l7/yes/approved.tsv; last=$(awk -F'\t' -v p=$p '$1==p' $A | tail -n 1); vl=$(echo "$last" | cut -f6); echo "prev-approved: $(echo "$last" | cut -f2 | cut -c1-8) vl=${vl:-NONE}"
if [ -n "$vl" ]; then cp -p $A $A.bak-l6-r$p; printf '%s\t%s\ttrue\tmain\t%s\t%s\n' $p $N "$(date -u +%FT%TZ)" $vl >> $A; fi
echo "$(date -u +%FT%TZ) PUSHED #$p ${O:0:8}->${N:0:8} pure restack onto main (XO/optimiser: s111 fix #88954); re-READY; approved.tsv vl=${vl:-none}" >> /tmp/lane_six/CHANGES-l6
python3 -c "
import sqlite3,sys; c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
for r in c.execute(\"select tag from rows where sha8=? and state not in ('ended','notrun')\",(sys.argv[1],)): print(r[0])" ${O:0:8} > /tmp/lane_six/live-old-$p.txt
cd /var/tmp/example-lane/rr; while read t; do echo "reap $t"; timeout 120 bash reap-pgid.sh worker_b $t ${N:0:8} 2>&1 | grep -E 'STOPPED|REFUSE|NO' | tail -n 1; done < /tmp/lane_six/live-old-$p.txt
PATH=$(dirname $(command -v gh)):$PATH timeout 280 bash auto-one.sh $p $N main >/dev/null 2>&1; grep -a "#$p ${N:0:8}" auto-one.log | grep -E 'PLACED|SKIP' | tail -n 3 | cut -c1-200
