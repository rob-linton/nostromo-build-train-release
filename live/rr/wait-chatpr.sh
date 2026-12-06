#!/bin/bash
# L6 1 Dec: wait for green CI on PR at exact head, then FULL chat suite (slot CS), gated rows vs base (GS slot, if any), select arm on ARMHOST (flock per host).
# usage: wait-chatpr.sh PR HEAD BASE CS GS ARMHOST
set -u; P=$1 H=$2 B=$3 CS=$4 GS=$5 AH=$6; cd /home/reviewer/src/sample_project6
for i in $(seq 1 80); do cur=$(gh pr view $P --json headRefOid --jq .headRefOid 2>/dev/null); [ -z "$cur" ] && { sleep 60; continue; }
 [ "$cur" = "$H" ] || { echo "HEAD-MOVED #$P $cur"; exit 3; }
 o=$(gh pr checks $P 2>/dev/null | awk -F'\t' '{print $2}')
 if [ -n "$o" ] && ! echo "$o" | grep -qx pending; then
  echo "$o" | grep -qxE 'fail|cancel' && { echo "CI-RED #$P: $(gh pr checks $P | grep -E 'fail|cancel' | cut -f1 | tr '\n' ';')"; exit 4; }
  echo "CI-GREEN #$P $(date -u +%TZ)"; cd /var/tmp/example-lane/rr; L=/tmp/l6-launch-$P.txt; : > $L
  L6_CHATTAG=l2pb${P}chat L6_SLOT=$CS bash queue-X-chatfull.sh $H >> $L 2>&1
  n=$(python3 gated-rows.py /home/reviewer/src/sample_project6 $B $H | wc -l); [ "$n" -gt 0 ] && L6_SLOT=$GS L6_TAGSFX=$P bash queue-X-gated.sh $H $B >> $L 2>&1
  grep -E 'DETACHED-LAUNCH|ERROR|GATED' $L | cut -c1-120; grep -E 'DETACHED-LAUNCH rc=0' $L | awk '{print $1}' >> tags-interim.txt
  case $AH in worker_a) LK=/tmp/l6-arm_worker.lock;; *) LK=/tmp/l6-arm_worker2.lock;; esac
  flock $LK bash /var/tmp/example-lane/arm_worker/hostselchain.sh $AH $P:$H > /var/tmp/example-lane/arm_worker/run-$P.log 2>&1
  grep -E 'SUMMARY|PUSH-FAIL' /var/tmp/example-lane/arm_worker/run-$P.log; exit 0; fi
 sleep 120; done; echo TIMEOUT
