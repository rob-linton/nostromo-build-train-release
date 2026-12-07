#!/bin/bash
# evidence-one-install.sh <out-dir>: the whole evidence for the one install (the picker lines in
# slotpick.sh.install2-on-000000000000 and the engine pick.py of THIS checkout), one run at a time, low priority.
# Reads the live picker and lane 6's suites; writes only under <out-dir>. Prints summary lines; whole outputs are kept.
O=$1; B=$(cd "$(dirname "$0")/.." && pwd); RR=/var/tmp/example-lane/rr; mkdir -p "$O" || exit 9; cd "$B" || exit 9
V2=$B/slotpick.sh.install2-on-000000000000; BASE=$B/slotpick.sh.base-000000000000; export SCHED_V3_ENGINE=$B/pick.py
echo "== start $(date -u +%FT%TZ); new picker $(sha256sum $V2 | cut -c1-12); engine $(sha256sum pick.py | cut -c1-12) (commit $(git -C $B log --format=%h -1), branch $(git -C $B branch --show-current)); live picker $(sha256sum $RR/slotpick.sh | cut -c1-12); lane 6's frozen file $(sha256sum $BASE | cut -c1-12)"
[ "$(sha256sum $RR/slotpick.sh | cut -c1-12)" = "$(sha256sum $BASE | cut -c1-12)" ] && echo "the live picker IS lane 6's frozen file: every 'against the live picker' line below is against 000000000000" || echo "WARNING: the live picker is not the base this install was built on"
echo "lines that differ between the live picker and the new one: $(diff $RR/slotpick.sh $V2 | command grep -c '^[<>]') (at: $(diff $RR/slotpick.sh $V2 | command grep '^[0-9]' | tr '\n' ' '))"
t() { local n=$1; shift; nice -n 19 "$@" > $O/$n.out 2>&1; echo "$n: rc=$? $(tail -n 1 $O/$n.out | cut -c1-120)"; }
t test_decide python3 -B tests/test_decide.py; t test_place python3 -B tests/test_place.py; t test_head python3 -B tests/test_head.py
t shadow-tie python3 -B tests/shadow-tie.py; t shadow-handed python3 -B tests/shadow-handed.py; t rule-switch python3 -B tests/rule-switch-test.py
t place-e2e bash tests/place-e2e.sh; t head-e2e bash tests/head-e2e.sh; t place-mutants python3 -B tests/place-mutants.py; t head-mutants python3 -B tests/head-mutants.py
t shadow-trim bash tests/shadow-trim.sh; t shadow-trim-on-the-6-Dec-picker bash tests/shadow-trim.sh $B/slotpick.sh.handover-on-97b3c0d2; echo "   (expected rc=1: the reproduction of the ledger-cut difference on the picker of 6 Dec)"
t avoidd-engine bash tests/avoidd-engine.sh; t switch-on-test python3 -B tests/switch-on-test.py
t handover-test bash tests/handover-test.sh; echo "   (its repeat row runs ${HANDOVER_REPEAT:-300} times)"; CALLERS_REPEAT=300 t callers-test-repeat-300 bash tests/callers-test.sh
t callers-test-on-the-live-file bash tests/callers-test.sh $RR/slotpick.sh; echo "   (expected rc=1: the live file still has the first hand-over lines, which set the engine aside for bare calls)"
t lockhold bash tests/lockhold.sh "$BASE" "$V2" 150; command grep -E 'before|after|difference' $O/lockhold.out | cut -c1-140
d() { local n=$1; shift; nice -n 19 python3 -B tests/diff-test.py "$@" > $O/$n.out 2>&1; command grep -E '^(DIFF-TEST|engine side|scenarios whose|DIVERGE)' $O/$n.out | cut -c1-260; }
L="--bash $RR/slotpick.sh"
echo "== differential: the engine (through its shim) against the live picker, rule files absent $(date -u +%TZ)"
d absent-41 $L --n 250 --seed 41; d absent-77 $L --n 400 --seed 77; d absent-31 $L --n 300 --seed 31
echo "== the same with the age-cut scenarios weighted in (keep settings, lines either side of the keep, the 20000-line backstop) $(date -u +%TZ)"
d trimage-4242 $L --n 300 --seed 4242 --trim-age 60; d trimage-91 $L --n 300 --seed 91 --trim-age 60
echo "== the same with the open-ledger scenarios weighted in (a ledger whose last line has no final newline: the call's own first line lands on it) $(date -u +%TZ)"
d ledopen-5 $L --n 250 --seed 5 --led-open 80; d ledopen-91 $L --n 250 --seed 91 --led-open 40 --trim-age 40
echo "== rule files in OBSERVE mode on the engine side (every answer must still equal the picker's) $(date -u +%TZ)"
d head-41 $L --n 250 --seed 41 --head 'mode observe'; d both-77 $L --n 250 --seed 77 --head 'mode observe' --place 'mode observe'
echo "== every call in the placers' form $(date -u +%TZ)"
d placer-41 $L --n 250 --seed 41 --placer
echo "== the engine deciding THROUGH the new picker's hand-over lines, against the live picker $(date -u +%TZ)"
d via-41 $L --n 250 --seed 41 --via-handover $V2; d via-77 $L --n 250 --seed 77 --via-handover $V2; d via-trimage-31 $L --n 250 --seed 31 --trim-age 60 --via-handover $V2
d via-placer-53 $L --n 250 --seed 53 --placer --via-handover $V2; d via-ledopen-6 $L --n 200 --seed 6 --led-open 80 --via-handover $V2
echo "== the new picker with NO flag file against the engine through its shim (inert, the new file is the bash picker) $(date -u +%TZ)"
d inert-41 --bash $V2 --n 250 --seed 41; d inert-trimage-77 --bash $V2 --n 250 --seed 77 --trim-age 60
one() { local name=$1; shift; local t0=$(date +%s); timeout -k 10 1500 nice -n 19 bash "$@" > "$O/l6-$TAG-${name%% *}.out" 2>&1; local rc=$?; echo "$name: rc=$rc $(( $(date +%s) - t0 )) s: $(tail -n 1 "$O/l6-$TAG-${name%% *}.out" | cut -c1-80)"; }
suites() { local dir=$1
  one "test-slotpick ($(sha256sum $RR/test-slotpick.sh | cut -c1-12))" $RR/test-slotpick.sh $dir
  one "union0 ($(sha256sum /var/tmp/lane_six/stage-union0/test-slotpick-union0.sh | cut -c1-12))" /var/tmp/lane_six/stage-union0/test-slotpick-union0.sh $dir/slotpick.sh
  one "ordered ($(sha256sum $RR/test-slotpick-ordered.sh | cut -c1-12))" $RR/test-slotpick-ordered.sh $dir/slotpick.sh
  one "ordered2 ($(sha256sum $RR/test-slotpick-ordered2.sh | cut -c1-12))" $RR/test-slotpick-ordered2.sh $dir/slotpick.sh; }
fresh() { python3 -c "import shutil,sys,os; shutil.rmtree(sys.argv[1], True); os.makedirs(sys.argv[1])" "$1"; }
echo "== lane 6's suites on the NEW PICKER FILE, no flag file $(date -u +%TZ)"
fresh $O/dir-picker; cp $V2 $O/dir-picker/slotpick.sh; cp $RR/slotdefault.sh $O/dir-picker/; TAG=picker suites $O/dir-picker
echo "== lane 6's suites on the ENGINE through its shim $(date -u +%TZ)"
fresh $O/dir-engine; cp $B/slotpick.sh $O/dir-engine/slotpick.sh; cp $RR/slotdefault.sh $O/dir-engine/; TAG=engine suites $O/dir-engine
echo "== the planted faults in the parity rules (the six for the age cut included), two at a time $(date -u +%TZ)"
MUT_PAR=2 nice -n 19 bash tests/mutation-check.sh > $O/mutation.out 2>&1; echo "mutation: rc=$? $(command grep -c ': caught' $O/mutation.out) caught of $(command grep -c '^MUTANT' $O/mutation.out); $(tail -n 1 $O/mutation.out | cut -c1-100)"; command grep '^MUTANT' $O/mutation.out | command grep -v ': caught' | head -5 | cut -c1-200
echo "== end $(date -u +%FT%TZ); new picker $(sha256sum $V2 | cut -c1-12); engine $(sha256sum pick.py | cut -c1-12); live picker $(sha256sum $RR/slotpick.sh | cut -c1-12)"
