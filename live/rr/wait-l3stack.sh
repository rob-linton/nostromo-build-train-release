#!/bin/bash
# L6 1 Dec: wait for green CI on a stacked L3 PR at an exact head, then queue rows, B gate rows, vec (slot l, serial), gated rows, select arm (serialised by a local flock).
# usage: wait-l3stack.sh PR HEAD BASE ROWSLOT BSLOT
set -u; P=$1 H=$2 B=$3 RS=$4 BS=$5; cd /home/reviewer/src/sample_project6
for i in $(seq 1 80); do cur=$(gh pr view $P --json headRefOid --jq .headRefOid 2>/dev/null); [ -z "$cur" ] && { sleep 60; continue; }
 [ "$cur" = "$H" ] || { echo "HEAD-MOVED #$P $cur"; exit 3; }
 o=$(gh pr checks $P 2>/dev/null | awk -F'\t' '{print $2}')
 if [ -n "$o" ] && ! echo "$o" | grep -qx pending; then
  echo "$o" | grep -qxE 'fail|cancel' && { echo "CI-RED #$P: $(gh pr checks $P | grep -E 'fail|cancel' | cut -f1 | tr '\n' ';')"; exit 4; }
  echo "CI-GREEN #$P $(date -u +%TZ)"; cd /var/tmp/example-lane/rr
  L=/tmp/l6-launch-$P.txt; : > $L
  L6_SLOT=$RS bash queue-X-l3-$P.sh $H >> $L 2>&1
  L6_SLOT=$BS L6_TAGSFX=$P bash queue-B-14872.sh l3s1423 $H $B >> $L 2>&1
  L6_SLOT=l L6_TAGSFX=$P bash queue-D-14872.sh vec $H $B >> $L 2>&1
  for s in "m:^T:sample_project-api\[embedded|^T:vectordrop" "o:^T:sampleci-|^T:sample_project-arrow|^T:sample_project-embed|^T:ExampleOrg-support"; do sl=${s%%:*}; re=${s#*:}; L6_SLOT=$sl L6_GATED_ONLY="$re" L6_TAGSFX=$P bash queue-X-gated.sh $H $B >> $L 2>&1; done
  grep -E 'DETACHED-LAUNCH|ERROR|GATED-NONE' $L | cut -c1-120
  grep -E 'DETACHED-LAUNCH rc=0' $L | awk '{print $1}' >> tags-interim.txt
  flock /tmp/l6-arm_worker.lock bash /var/tmp/example-lane/arm_worker/hostselchain.sh worker_a $P:$H > /var/tmp/example-lane/arm_worker/run-$P.log 2>&1
  grep -E 'SUMMARY|PUSH-FAIL' /var/tmp/example-lane/arm_worker/run-$P.log; exit 0; fi
 sleep 120; done; echo TIMEOUT
