#!/bin/bash
# arm-then-cover.sh <host> <PR> <head40>: arm, then hand-launch the covers armcover-list names the moment the arm lands (XO 4 Dec: no autocover wait for Kestrel).
set -u; RR=/var/tmp/example-lane/rr; h=$1 p=$2 H=$3; cd $RR
echo "ARM$p-START $(date -u +%TZ)"; bash arm-par.sh $h $p $H 2>&1 | tail -n 4 | cut -c1-220; echo "ARM$p-END $(date -u +%TZ)"
k=$(timeout 120 python3 armcover-list.py $p $H 2>&1 | tail -n 1)
case "$k" in scripts/*) ;; *) echo "NO-COVERS #$p ${H:0:8} ($k)"; exit 0;; esac
echo "COVERS #$p: $k"; bash queue-X-coversplit.sh $p $H "$k" > /tmp/lane_six/cover$p-${H:0:8}.out 2>&1; echo "COVER-END rc=$? $(date -u +%TZ)"
grep -E 'COVERSPLIT|DETACHED-LAUNCH|ERROR' /tmp/lane_six/cover$p-${H:0:8}.out | cut -c1-200
