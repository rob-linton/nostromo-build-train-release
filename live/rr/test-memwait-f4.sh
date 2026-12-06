#!/bin/bash
# test-memwait-f4.sh: XO GO F4. The MemAvailable floor counts the /dev/shm the RAM PG can still grow into: effective = MemAvailable
# minus min(free /dev/shm, L6_SHM_RESERVE_G=32). Runs the exact snippet (MEMWAIT_SNIP overrides) with a fake meminfo and
# L6_SHMFREE_G. Exit 0 = PASS. (test-memwait.sh keeps the original four cases, run with L6_SHMFREE_G=0.)
set -u; S=${MEMWAIT_SNIP:-/var/tmp/example-lane/rr/l6-memwait.snip}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
mi(){ printf 'MemTotal: 193000000 kB\nMemAvailable: %s kB\n' $(( $1 * 1048576 )) > $T/mi; }
run(){ out=$(timeout 15 env L6_MEMINFO=$T/mi L6_MEM_SLEEP=1 L6_MEM_CAP=3 L6_SHMFREE_G=$1 bash -c "$(cat $S); echo STEP-RAN" 2>&1); }
ok(){ if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out=$out)"; bad=1; fi; }
mi 45; run 90; ok "45G available, shm 90G free (reserve 32): effective 13G < 20G floor -> waits (to the cap here)" 'echo "$out" | grep -qE "^MEM-WAIT-CAP 3s avail=13G floor=20G: proceeding$" && echo "$out" | grep -q STEP-RAN'
mi 60; run 90; ok "60G available, shm 90G free: effective 28G -> no wait" '[ "$out" = STEP-RAN ]'
mi 45; run 10; ok "45G available, shm only 10G free: effective 35G -> no wait" '[ "$out" = STEP-RAN ]'
mi 25; run 0; ok "25G available, shm full (0 free): effective 25G -> no wait" '[ "$out" = STEP-RAN ]'
[ $bad = 0 ] && echo TEST-MEMWAIT-F4 PASS || echo TEST-MEMWAIT-F4 FAIL; exit $bad
