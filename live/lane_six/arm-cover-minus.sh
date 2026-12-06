#!/bin/bash
# arm-cover-minus.sh <host> <PR> <head40>: arm (arm-par), then coversplit the arm's cover list MINUS gates already launched
# by hand at this head (tests-lane, test-build-train: launched first per XO/L9 5 Dec). Own tool, not a train script.
set -u; RR=/var/tmp/example-lane/rr; h=$1 p=$2 H=$3; cd $RR
echo "ARM$p-START $(date -u +%TZ)"; bash arm-par.sh $h $p $H 2>&1 | tail -n 4 | cut -c1-220; echo "ARM$p-END $(date -u +%TZ)"
k=$(timeout 120 python3 armcover-list.py $p $H 2>&1 | tail -n 1)
case "$k" in scripts/*) ;; *) echo "NO-COVERS #$p ${H:0:8} ($k)"; exit 0;; esac
r=""; for g in $k; do b=${g%%+*}; case "$b" in scripts/check-tests-lane.sh|scripts/test-lakekeeper-warehouse-heal.sh|scripts/test-build-train.sh)
  ls $RR/launch/ | grep -qE "^cover${p}$( [ $b = scripts/check-tests-lane.sh ] && echo gf384 || echo g0b91 )-${H:0:8}-" && { echo "SKIP-ALREADY $g"; continue; };; esac; r="$r $g"; done
[ -n "${r# }" ] || { echo "NO-COVERS-LEFT #$p"; exit 0; }
echo "COVERS #$p:$r"; bash queue-X-coversplit.sh $p $H "${r# }" > /tmp/lane_six/cover$p-${H:0:8}.out 2>&1; echo "COVER-END rc=$? $(date -u +%TZ)"
grep -E 'COVERSPLIT|DETACHED-LAUNCH|ERROR' /tmp/lane_six/cover$p-${H:0:8}.out | cut -c1-200
