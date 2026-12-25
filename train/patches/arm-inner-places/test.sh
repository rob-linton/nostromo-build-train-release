#!/bin/bash
# old: with places a-d taken a fifth arm sleeps. new: it runs at once; with all 8 taken it still waits; worker_a stays at 4.
# Runs copies with every live path replaced; touches nothing live.
T=$(mktemp -d); trap 'rm -r "${T:?}"' EXIT; mkdir $T/arm_worker; printf 'echo "RAN SUMMARY $*"\n' > $T/arm_worker/hostselchain-par.sh; F=0
mk(){ sed -e "s#/var/tmp/example-lane/arm_worker#$T/arm_worker#; s#/tmp/l6-arm_worker-par-#$T/lk-#g; s#^python3 .*#:#" "$1" > $T/$2; grep -qE '/var/tmp/poc|/tmp/l6-' $T/$2 && { echo "live path left"; exit 9; }; }
mk $(dirname $0)/old.sh old; mk ${1:-$(dirname $0)/arm-par.sh} new
hold(){ for k in $2; do flock $T/lk-$1.$k sleep 6 & done; sleep 0.5; }
t(){ o=$(timeout 3 bash $T/$1 $2 1 aa 2>&1); case "$o" in *RAN*) r=ran;; *) r=waited;; esac; if [ $r = $3 ]; then echo "PASS $4"; else echo "FAIL $4 ($r)"; F=1; fi; }
hold i2 "a b c d"; t old worker_b waited "old: fifth arm waits"; t new worker_b ran "new: fifth arm runs"; wait
hold i2 "a b c d e f g h"; t new worker_b waited "new: ninth arm waits"; wait
hold i1 "a b c d"; t new worker_a waited "worker_a stays at four"; wait
[ $F = 0 ] && echo "RESULT: PASS" || echo "RESULT: FAIL"; exit $F
