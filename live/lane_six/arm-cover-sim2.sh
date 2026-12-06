#!/bin/bash
# L6 (XO 02:29/02:50, L9): arm a C11 member on its SIM ref, then launch its cover list MINUS check-tests-lane, test-build-train
# and test-sampleci-console (simc11 console rows cover it). Mode noc = arm only. usage: arm-cover-sim.sh <host> <PR> <sim40> [noc]
set -u; RR=/var/tmp/example-lane/rr; h=$1 p=$2 H=$3 m=${4:-}; cd $RR
echo "ARM$p-START $(date -u +%TZ)"; bash arm-par.sh $h $p $H 2>&1 | tail -n 4 | cut -c1-220; echo "ARM$p-END $(date -u +%TZ)"
[ "$m" = noc ] && { echo "ARM-ONLY #$p"; exit 0; }
k=$(timeout 120 python3 armcover-list.py $p $H 2>&1 | tail -n 1)
case "$k" in scripts/*) ;; *) echo "NO-COVERS #$p ${H:0:8} ($k)"; exit 0;; esac
r=""; for g in $k; do case "${g%%+*}" in scripts/check-tests-lane.sh|scripts/test-build-train.sh|scripts/test-sampleci-console.sh) echo "SKIP $g";; *) r="$r $g";; esac; done
[ -n "${r# }" ] || { echo "NO-COVERS-LEFT #$p"; exit 0; }
echo "COVERS #$p:$r"; bash queue-X-coversplit.sh $p $H "${r# }" sim$p > /tmp/lane_six/cover$p-${H:0:8}.out 2>&1; echo "COVER-END rc=$? $(date -u +%TZ)"
grep -E 'COVERSPLIT|DETACHED-LAUNCH|ERROR' /tmp/lane_six/cover$p-${H:0:8}.out | cut -c1-200
