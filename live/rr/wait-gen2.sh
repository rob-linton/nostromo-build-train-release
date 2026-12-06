#!/bin/bash
# L6 1 Dec: generic waiter (v2: CI graded by ci-grade.py, latest non-cancelled entry per check; wait-gen.sh kept unedited for running waiters). usage: wait-gen.sh PR HEAD ARMHOST(worker_a|worker_b|none) CMDFILE
# CMDFILE lines are run in rr/ (each a queue launch, may use $H); launched tags (first field of DETACHED-LAUNCH rc=0) go to tags-interim.txt.
set -u; P=$1 H=$2 AH=$3 CF=$4; cd /home/reviewer/src/sample_project6
for i in $(seq 1 80); do cur=$(gh pr view $P --json headRefOid --jq .headRefOid 2>/dev/null); [ -z "$cur" ] && { sleep 60; continue; }
 [ "$cur" = "$H" ] || { echo "HEAD-MOVED #$P $cur"; exit 3; }
 o=$(gh pr view $P --json statusCheckRollup 2>/dev/null | python3 /var/tmp/example-lane/rr/ci-grade.py 2>/dev/null)
 if [ -n "$o" ] && [ "$o" != PENDING ] && [ "$o" != NONE ]; then
  case $o in GREEN) ;; *) echo "CI-RED #$P: ${o#RED:}"; exit 4;; esac
  echo "CI-GREEN #$P $(date -u +%TZ)"; cd /var/tmp/example-lane/rr; L=/tmp/l6-launch-$P.txt; : > $L
  while IFS= read -r c; do [ -z "$c" ] && continue; H=$H bash -c "H=$H; $c" >> $L 2>&1; done < $CF
  grep -E 'DETACHED-LAUNCH|ERROR|GATED-NONE' $L | cut -c1-110; grep -E 'DETACHED-LAUNCH rc=0' $L | awk '{print $1}' >> tags-interim.txt
  case $AH in worker_a) LK=/tmp/l6-arm_worker.lock;; worker_b) LK=/tmp/l6-arm_worker2.lock;; *) exit 0;; esac
  flock $LK bash /var/tmp/example-lane/arm_worker/hostselchain.sh $AH $P:$H > /var/tmp/example-lane/arm_worker/run-$P.log 2>&1
  grep -E 'SUMMARY|PUSH-FAIL' /var/tmp/example-lane/arm_worker/run-$P.log; exit 0; fi
 sleep 120; done; echo TIMEOUT
