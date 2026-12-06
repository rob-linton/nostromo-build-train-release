#!/bin/bash
# test-memwait.sh: the slot rows' MemAvailable floor (XO 2 Dec GO: a WAIT, never a failure; cap 30 min then proceed).
# Runs the exact snippet the wrappers insert before each step (rr/l6-memwait.snip; MEMWAIT_SNIP overrides) on a fake
# meminfo whose value a background writer changes. Both ways + cap + unreadable. Exit 0 = PASS.
set -u; S=${MEMWAIT_SNIP:-/var/tmp/example-lane/rr/l6-memwait.snip}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
mi(){ printf 'MemTotal: 193000000 kB\nMemAvailable: %s kB\n' $(( $1 * 1048576 )) > $T/mi; }
run(){ out=$(timeout 15 env L6_SHMFREE_G=0 L6_MEMINFO=$T/mi L6_MEM_SLEEP=1 L6_MEM_CAP=${CAP:-6} bash -c "$(cat $S); echo STEP-RAN" 2>&1); rc=$?; }
ok(){ if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (rc=$rc out=$out)"; bad=1; fi; }
mi 55; t0=$(date +%s); run; ok "memory above floor: no wait, step runs, no MEM-WAIT line" '[ $rc = 0 ] && [ "$out" = STEP-RAN ] && [ $(( $(date +%s)-t0 )) -lt 2 ]'
mi 12; ( sleep 2; mi 40 ) & run; wait; ok "below floor then frees: waits, logs MEM-WAIT <s>, then the step runs" 'echo "$out" | grep -qE "^MEM-WAIT [0-9]+s avail=40G floor=20G$" && echo "$out" | grep -q STEP-RAN && ! echo "$out" | grep -q CAP'
mi 5; CAP=3 run; ok "stays below floor: waits only to the cap, logs MEM-WAIT-CAP, then the step STILL runs" 'echo "$out" | grep -qE "^MEM-WAIT-CAP 3s avail=5G floor=20G: proceeding$" && echo "$out" | grep -q STEP-RAN'
rm -f $T/mi; run; ok "meminfo unreadable: never blocks, step runs" 'echo "$out" | grep -q STEP-RAN && ! echo "$out" | grep -q MEM-WAIT'
[ $bad = 0 ] && echo TEST-MEMWAIT PASS || echo TEST-MEMWAIT FAIL; exit $bad
