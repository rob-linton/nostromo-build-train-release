#!/usr/bin/env bash
# The loop's step() writes one steps-mem.tsv line per step (label, start, MemAvailable at start, its minimum, swap max, end)
# and leaves the result-file line format unchanged.
set -u
D=$(cd "$(dirname "$0")/../node_d" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; fails=0
R=$T; b=x; mkdir -p "$R/x/backend"; L=$T/logs; mkdir -p "$L"; res=$T/r.res; ran=0; prc=0
tick() { :; }
eval "$(sed -n '/^counts() {/,/^}/p' "$D/sched-loop.sh")"
eval "$(sed -n '/^step() {/,/^}/p' "$D/sched-loop.sh")"
step demo "$L/demo.log" bash -c 'echo "test result: ok. 3 passed; 0 failed"; sleep 6'
l=$(cat "$L/steps-mem.tsv" 2>/dev/null); echo "steps-mem: $l"
[ "$(echo "$l" | awk -F'\t' '{print NF}')" = 6 ] && [ "$(echo "$l" | cut -f1)" = demo ] && echo "PASS one 6-field line per step" || { echo "FAIL steps-mem line"; fails=1; }
[ "$(echo "$l" | awk -F'\t' '{print ($4<=$3 && $6>=$2+6)}')" = 1 ] && echo "PASS min <= start, end after the step" || { echo "FAIL values"; fails=1; }
grep -qP '^0\tT:demo\t3\t0\t' "$res.part" && echo "PASS result line unchanged" || { echo "FAIL result line: $(cat "$res.part")"; fails=1; }
pgrep -f "sleep 5" -P $$ >/dev/null && { echo "FAIL sampler left running"; fails=1; } || echo "PASS sampler stopped"
echo "NODE_D-STEPMEM-TEST: $([ $fails = 0 ] && echo PASS || echo FAIL)"; exit $fails
