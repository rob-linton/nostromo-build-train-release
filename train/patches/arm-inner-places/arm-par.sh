#!/bin/bash
# L6 1 Dec: one PARALLEL arm outside a waiter, same 2-per-host locks as wait-gen3. usage: arm-par.sh <worker_a|worker_b> PR HEAD40
set -u; AH=$1 P=$2 H=$3; HA=/var/tmp/example-lane/arm_worker
case $AH in worker_a) LK=/tmp/l6-arm_worker-par-i1;; worker_b) LK=/tmp/l6-arm_worker-par-i2;; *) echo BAD-HOST; exit 2;; esac
# Optimiser 26 Dec: 8 places on worker_b, was 4 (a-d); 8 is the number of private redis places on the host (remote-arm-par.sh:74).
# autoarm.sh allowed more, but only 4 ever ran: the rest slept here holding an outer place, and the first to wake went next, whatever crit-prs.txt says.
KA="a b c d"; [ "$AH" = worker_b ] && KA="a b c d e f g h"
while :; do KS=$KA; for k in $KS; do exec 9>$LK.$k; flock -n 9 && break 2; exec 9>&-; done; sleep 30; done
bash $HA/hostselchain-par.sh $AH $P:$H > $HA/run-$P-par.log 2>&1 9>&-
grep -E 'SUMMARY|PUSH-FAIL|SHIP-FAIL' $HA/run-$P-par.log
python3 /var/tmp/example-lane/rr/grade-arm.py $HA/l6-15029-res-worker_b.json $HA/l6-$P-res-$AH-par.json 2>&1 | tail -n 3
