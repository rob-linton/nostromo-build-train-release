#!/bin/bash
# L6 1 Dec (XO ruling S8.9 lever 1): rows launch AT PUSH, not at CI green; a CI red (or head move) cancels that head's
# QUEUED rows and stops a not-yet-started arm. wait-gen2.sh stays unedited for running waiters.
# usage: wait-gen3.sh PR HEAD ARMHOST(worker_a|worker_b|none) CMDFILE
# CMDFILE lines run in rr/ (each a queue launch, may use $H); launched tags go to tags-interim.txt.
# Exit: 0 CI GREEN (arm graded if any), 3 HEAD-MOVED, 4 CI-RED, 5 TIMEOUT. A row already STARTED is never killed here:
# it is listed as RUNNING-NOT-CANCELLED for the operator (TERM its own timeout pgid by hand if needed).
set -u; P=$1 H=$2 AH=$3 CF=$4; RR=/var/tmp/example-lane/rr; HA=/var/tmp/example-lane/arm_worker
STOP=/tmp/l6-wg3-stop-$P-${H:0:12}; rm -f $STOP; L=/tmp/l6-launch-$P-${H:0:8}.txt; : > $L
cd /home/reviewer/src/sample_project6
cur=$(gh pr view $P --json headRefOid --jq .headRefOid 2>/dev/null)
[ "$cur" = "$H" ] || { echo "HEAD-MOVED-AT-START #$P ${cur:-?}"; exit 3; }
echo "LAUNCH-AT-PUSH #$P ${H:0:8} $(date -u +%TZ)"
cd $RR
# L6 1 Dec 11:3xZ (XO/observer, slotpick fix with L9): picks score a queued job at 15 min, not 6.
export SLOTPICK_JOB_MIN=${SLOTPICK_JOB_MIN:-15}
while IFS= read -r c; do [ -z "$c" ] && continue; H=$H bash -c "H=$H; $c" >> $L 2>&1; done < $CF
grep -E 'DETACHED-LAUNCH|ERROR|GATED-NONE' $L | cut -c1-110
TAGS=$(grep -E 'DETACHED-LAUNCH rc=0' $L | awk '{print $1}'); [ -n "$TAGS" ] && printf '%s\n' $TAGS >> tags-interim.txt
# L6 1 Dec 10:0xZ (XO lever 6 switch after MATCH 48/48): PARALLEL runner, up to 2 arms per host (lock .a/.b).
# L6 1 Dec 12:15Z (XO interims-hot order 2): worker_b takes 4 arms (.a-.d). 13:0xZ (XO order 3): worker_a also 4.
case $AH in worker_a) LK=/tmp/l6-arm_worker-par-i1;; worker_b) LK=/tmp/l6-arm_worker-par-i2;; *) LK=;; esac
if [ -n "$LK" ]; then
 ( while :; do KS="a b c d"; for k in $KS; do exec 9>$LK.$k; flock -n 9 && break 2; exec 9>&-; done; sleep 30; done
   [ -e $STOP ] && { echo ARM-SKIPPED-STOP; exit 0; }
   bash $HA/hostselchain-par.sh $AH $P:$H > $HA/run-$P-par.log 2>&1 9>&-; grep -E 'SUMMARY|PUSH-FAIL|SHIP-FAIL' $HA/run-$P-par.log ) &
fi
cancel_rows() {
 touch $STOP
 for t in $TAGS; do r=$(bash $RR/ec2-cancel-queued.sh $t 2>&1 | tail -n 1)
  case "$r" in *REFUSE*started*) echo "RUNNING-NOT-CANCELLED $t";; *TERMed*|*DETACHED-END*) echo "CANCELLED $t"; echo "$t" >> $RR/seen-1730.txt;; *) echo "CANCEL-? $t: ${r:0:100}";; esac; done
}
cd /home/reviewer/src/sample_project6
for i in $(seq 1 80); do
 cur=$(gh pr view $P --json headRefOid --jq .headRefOid 2>/dev/null); [ -z "$cur" ] && { sleep 60; continue; }
 [ "$cur" = "$H" ] || { echo "HEAD-MOVED #$P $cur"; cancel_rows; wait; exit 3; }
 o=$(gh pr view $P --json statusCheckRollup 2>/dev/null | python3 $RR/ci-grade.py 2>/dev/null)
 if [ -n "$o" ] && [ "$o" != PENDING ] && [ "$o" != NONE ]; then
  case $o in GREEN) echo "CI-GREEN #$P $(date -u +%TZ)"; wait; exit 0;;
   *) echo "CI-RED #$P: ${o#RED:}"; cancel_rows; wait; exit 4;; esac
 fi
 sleep 120; done
echo TIMEOUT; wait; exit 5
