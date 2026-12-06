#!/bin/bash
# test-prune-loop.sh: XO ruling on review M1. The chain is rerun when a chain row is stuck (NONE/CANCELLED) even with no tip or
# queue move, and the marker advances only after a SUCCESSFUL chain run (a failed run is retried on the next pass).
set -u; L=${L:-/var/tmp/lane-nine/union-prune-loop.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
ok() { pass=$((pass+1)); echo "PASS $1"; }; no() { fail=$((fail+1)); echo "FAIL $1"; }
mkdir -p $T/u; echo q > $T/q; A=$(printf 'a%.0s' $(seq 40))
printf 'echo "run ${UNION_CHAIN_BRANCH:-integration}" >> %s/chainruns; [ -e %s/chainfail ] && { echo CHAIN-ERROR fetch; exit 2; }; [ "${UNION_CHAIN_BRANCH:-}" = main ] && [ -e %s/mainfail ] && { echo CHAIN-ERROR fetch; exit 2; }; echo "CHAIN members=1 launched=0"\n' $T $T $T > $T/chain.sh
echo q > $T/qm
echo 'true' > $T/prune.sh; printf 'cat %s/st\n' $T > $T/st.sh
once() { UPL_ONCE=1 UPL_U=$T/u UPL_CHAIN=$T/chain.sh UPL_PRUNE=$T/prune.sh UPL_STATUS=$T/st.sh UPL_Q=$T/q UPL_QM=$T/qm UPL_TIPS="t1 t2" bash $L >/dev/null 2>&1; }
runs() { grep -c "^run integration$" $T/chainruns 2>/dev/null || echo 0; }; mruns() { grep -c "^run main$" $T/chainruns 2>/dev/null || echo 0; }
echo "1 h $A sim" > $T/u/chain-integration.txt; echo "PENDING x" > $T/st
once; [ "$(runs)" = 1 ] && ok "first pass runs the chain" || no "first pass runs=$(runs)"
once; [ "$(runs)" = 1 ] && ok "no move, nothing stuck: no rerun" || no "idle rerun runs=$(runs)"
echo NONE > $T/st; once; [ "$(runs)" = 2 ] && ok "a chain row NONE (launch failed/cleared): chain rerun without a tip move" || no "stuck NONE runs=$(runs)"
echo "CANCELLED x" > $T/st; once; [ "$(runs)" = 3 ] && ok "a chain row CANCELLED: chain rerun" || no "stuck CANCELLED runs=$(runs)"
echo "PENDING x" > $T/st; rm -f $T/u/.prune-loop.last; touch $T/chainfail; once; once; [ "$(runs)" = 5 ] && ok "a FAILED chain run does not advance the marker: retried next pass" || no "failed run runs=$(runs)"
rm -f $T/chainfail; once; once; [ "$(runs)" = 6 ] && ok "after a successful run the marker advances (no further rerun)" || no "after success runs=$(runs)"
# XO 3 Dec 01:5x (S8.9): main's queue is chained in the same pass, right after integration
[ "$(mruns)" = "$(runs)" ] && ok "MAIN: every pass that runs the integration chain runs the main chain too" || no "main runs=$(mruns) int=$(runs)"
touch $T/mainfail; echo more >> $T/qm; once; once; r1=$(runs); [ "$r1" = 8 ] && ok "MAIN: a FAILED main chain run does not advance the marker (both retried)" || no "main fail runs=$r1"
rm -f $T/mainfail; once; once; [ "$(runs)" = 9 ] && ok "MAIN: after both succeed the marker advances" || no "after main success runs=$(runs)"
echo more2 >> $T/qm; once; [ "$(runs)" = 10 ] && ok "MAIN: a main queue change reruns the chains" || no "main queue move runs=$(runs)"
: > $T/u/chain-integration.txt; echo "7 h $A sim" > $T/u/chain-main.txt; echo NONE > $T/st; once; [ "$(runs)" = 11 ] && ok "MAIN: a stuck main chain row (NONE) reruns the chains" || no "main stuck runs=$(runs)"
echo "test-prune-loop: $pass passed, $fail failed"; [ $fail = 0 ]
