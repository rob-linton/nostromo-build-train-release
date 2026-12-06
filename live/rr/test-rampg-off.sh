#!/bin/bash
# test-rampg-off.sh: XO 2 Dec (PG-down avoid per row, not per host). Composes a real step through slot<L>-q.sh (SLOTQ= overrides,
# launch replaced by a dump), then RUNS the composed text with stubs (pg_isready, df at /dev/shm 100%, HOME). Exit 0 = PASS.
set -u; Q=${SLOTQ:-/var/tmp/example-lane/rr/slotb-q.sh}; T=$(mktemp -d); trap 'rm -rf $T' EXIT; bad=0
sed 's|nohup python3 detached-rr.py "$tag" remote-run[^;]*< /dev/null|printf "%s" "$c" > '$T'/c.txt|' "$Q" > $T/q.sh
[ "$(grep -c detached-rr $T/q.sh)" = 0 ] || { echo "HARNESS: launch not replaced"; exit 2; }
(cd /var/tmp/example-lane/rr; . $T/q.sh; q drytest-aaaaaaaa-b aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 'T:pg|echo PGHOST=$SAMPLECI_TEST_PG_HOST OFF=${L6_RAMPG_OFF:-0}' >/dev/null 2>&1)
[ -s $T/c.txt ] || { echo "HARNESS: nothing composed"; exit 2; }
mkdir -p $T/bin $T/home/demo/raw/rampg $T/wt/backend
printf '#!/bin/bash\nif [ "$*" = "--output=pcent /dev/shm" ]; then echo Use%%; echo " 100%%"; else /bin/df "$@"; fi\n' > $T/bin/df
printf '#!/bin/bash\n[ -e %s/pgup ]\n' $T > $T/bin/pg_isready; printf '#!/bin/bash\nexec /bin/sleep 0.01\n' > $T/bin/sleep; chmod +x $T/bin/*
run() { (cd $T/wt; HOME=$T/home PATH=$T/bin:$PATH CARGO_TARGET_DIR=/home/builduser/review_lane-b/remote-target-l6 L6_MEM_FLOOR_G=0 timeout 20 bash $T/c.txt 2>&1); }
ok() { if [ "$2" = 1 ]; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
touch $T/pgup; o=$(run)
ok "PG up, no flag: the row uses the RAM PG (no RAMPG-OFF)" $(echo "$o" | grep -q "PGHOST=127.0.0.12 OFF=0" && ! echo "$o" | grep -q RAMPG-OFF && echo 1 || echo 0)
touch $T/home/demo/raw/rampg/HOLD; o=$(run)
ok "HOLD: RAMPG-OFF (hold), disk PG, and SHM 100% STILL holds the row (the disk PG keeps its DSM in /dev/shm: l9diskpgprobe2)" $(echo "$o" | grep -q "RAMPG-OFF (hold)" && echo "$o" | grep -q "PGHOST=127.0.0.2 OFF=1" && echo "$o" | grep -q "SHM-WAIT pct=100" && echo 1 || echo 0)
(cd /var/tmp/example-lane/rr; . $T/q.sh; L6_RAMPG_PROOF=1 q drytest-aaaaaaaa-b aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 'T:pg|echo PGHOST=$SAMPLECI_TEST_PG_HOST OFF=${L6_RAMPG_OFF:-0}' >/dev/null 2>&1); o=$(run)
ok "HOLD + a proof row (L6_RAMPG_PROOF=1 at launch): the row uses the RAM PG" $(echo "$o" | grep -q "PGHOST=127.0.0.12 OFF=0" && echo 1 || echo 0)
touch $T/home/demo/raw/rampg/AVOID; o=$(run)
ok "proof row + guard AVOID flag: still RAMPG-OFF (the override skips HOLD only)" $(echo "$o" | grep -q "RAMPG-OFF (guard-flag)" && echo 1 || echo 0)
(cd /var/tmp/example-lane/rr; . $T/q.sh; q drytest-aaaaaaaa-b aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 'T:pg|echo PGHOST=$SAMPLECI_TEST_PG_HOST OFF=${L6_RAMPG_OFF:-0}' >/dev/null 2>&1)
rm $T/home/demo/raw/rampg/HOLD; o=$(run)
ok "guard AVOID flag: RAMPG-OFF (guard-flag), disk PG" $(echo "$o" | grep -q "RAMPG-OFF (guard-flag)" && echo "$o" | grep -q "PGHOST=127.0.0.2 OFF=1" && echo 1 || echo 0)
rm $T/home/demo/raw/rampg/AVOID $T/pgup; o=$(run)
ok "PG not answering: RAMPG-OFF (not-ready), disk PG" $(echo "$o" | grep -q "RAMPG-OFF (not-ready)" && echo "$o" | grep -q "PGHOST=127.0.0.2 OFF=1" && echo 1 || echo 0)
touch $T/pgup; o=$(L6_PG_HOST=127.0.0.2 run 2>&1); true
[ $bad = 0 ] && echo "TEST-RAMPG-OFF: PASS" || { echo "$o" | tail -n 12; echo "TEST-RAMPG-OFF: FAIL"; }; exit $bad
