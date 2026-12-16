#!/bin/bash
# mk-l7lvl.sh GREENSHA REDSHA: step files s-l7lvg.txt (green) and s-l7lvr.txt (red) for L7's level fix (RP12). Bars come from count-tests.py at the sha.
G=$1; K=$2; F=backend/crates/sampleci-inference/tests/pr_2026_10_06_cbr_prompt_classifier_tests.rs
cd /home/reviewer/src/sample_project6 || exit 2
for s in $G $K; do git cat-file -e $s^{commit} || { echo "ABSENT $s"; exit 2; }; done
mk(){ local sha=$1 stem=$2 want=$3 h8=${1:0:8} n; n=$(python3 /tmp/lane_six/count-tests.py $sha $F | grep -oE '[0-9]+' | tail -n 1)
printf '%s\n' "T:sampleci-inference-cbr-classifier$4|( D=\$HOME/review_lane/raw/named; mkdir -p \$D; R=\$D/$stem-cbr-$h8.out; @TL@ cargo test --locked --no-fail-fast -p sampleci-inference --features inference-engine --test pr_2026_10_06_cbr_prompt_classifier_tests -- --test-threads=1 > \$R 2>&1; r=\$?; echo \"RAW=\$R rc=\$r\"; grep -aE '^ *Running |^test .*(ok|FAILED|ignored)\$|^test result:|^error|SELF-SKIP|OPT-IN' \$R | cut -c1-240 | head -n 60; grep -aE -A8 'panicked at' \$R | cut -c1-300 | head -n 40; p=\$(grep -acE '^test .*\\.\\.\\. ok\$' \$R); f=\$(grep -acE '^test .*\\.\\.\\. FAILED' \$R); echo \"PASSED=\$p FAILED=\$f BAR=$n\"; $want )" > /tmp/lane_six/s-$stem.txt; echo "$stem bar=$n"; }
mk $G l7lvg '[ $r = 0 ] && [ "$p" = '"$(python3 /tmp/lane_six/count-tests.py $G $F | grep -oE '[0-9]+' | tail -n 1)"' ]' ''
mk $K l7lvr 'grep -aqE "^test d4b_marking_at_the_top_of_a_document_raises \.\.\. FAILED" $R && [ "$f" = 1 ] && { echo EXPECTED-RED-SEEN; exit 0; }; echo "EXPECTED-RED-MISSING failed=$f"; exit 1' '-red-expected'
