#!/bin/bash
# L6: w-lift-v.sh <PR> <head40> "<spec>" "<note>": wait for a CLEAN verdict line at <head40>, then run w-lift-gen.sh.
P=$1 H=$2; for i in $(seq 1 360); do v=$(grep -nP "^$P\t$H\tCLEAN\t" /var/tmp/lane-nine/review-verdicts.tsv | tail -1 | cut -d: -f1); [ -n "$v" ] && break; sleep 30; done
[ -n "$v" ] || { echo "TIMEOUT no verdict #$P ${H:0:8}"; exit 1; }; echo "VERDICT line $v"; exec bash /tmp/lane_six/w-lift-gen.sh "$1" "$2" "$3" "$4 + verdict line $v"
