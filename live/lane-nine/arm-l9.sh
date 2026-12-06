#!/bin/bash
# arm-l9.sh <worker_a|worker_b> <name> <head40>[:<base40>]: launch one parallel arm as wait-gen3.sh does (free lock .a-.d),
# through hostselchain-par-l9.sh (an explicit base = post-merge arm on a merge commit's first parent). Log run-<name>-par.log.
# ARM_DRY=1 prints the command instead of launching. Detaches with setsid; returns at once.
AH=$1; P=$2; H=$3; HA=/var/tmp/example-lane/arm_worker
case $AH in worker_a) LK=/tmp/l6-arm_worker-par-i1;; worker_b) LK=/tmp/l6-arm_worker-par-i2;; worker_c) echo "worker_c TERMINATED (Captain 2 Dec 21:36 AEDT): no third build host"; exit 3;; *) echo bad host; exit 2;; esac
case $P in *[!a-z0-9]*|"") echo "bad name"; exit 2;; esac
[ -f $HA/hostselchain-par-l9.sh ] || { echo "missing chain script"; exit 2; }
CMD="bash $HA/hostselchain-par-l9.sh $AH $P:$H > $HA/run-$P-par.log 2>&1 9>&-"
[ "${ARM_DRY:-0}" = 1 ] && { echo "DRY: lock $LK.[a-d]; $CMD"; exit 0; }
setsid bash -c "while :; do for k in a b c d; do exec 9>$LK.\$k; flock -n 9 && break 2; exec 9>&-; done; sleep 30; done; $CMD" </dev/null >/dev/null 2>&1 &
echo "ARM-LAUNCHED #$P ${H:0:8} on $AH"
