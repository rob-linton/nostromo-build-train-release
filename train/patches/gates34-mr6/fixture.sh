#!/bin/bash
# fixture.sh <file-under-test> <reference>   (L6 13 Dec, MAIN RED #6; read-only: launches nothing, writes only under a mktemp dir here)
# Grades the two real variants row logs (local copies the grader keeps in rr/lintcut/state) with g34_vgrade from <file-under-test>
# and from <reference> (the live rr/lintcut/gates34-sched.sh), plus mutated copies that must still go red, plus read-only
# checks of the builder's recipe (gated-rows.py and the fold map; no q, no slot pick, no launch).
# The g34_* definitions are extracted by def-line ranges and checked with bash -n before they are sourced; nothing else in the
# file runs. Prints one PASS/FAIL line per check and "FIXTURE PASS=n FAIL=m"; exit 0 only when FAIL=0.
set -u
FUT=${1:?file-under-test}; REF=${2:?reference}
ST=/var/tmp/example-lane/rr/lintcut/state; RR=/var/tmp/example-lane/rr; GR=/home/reviewer/src/sample_project6
ML=$ST/grade-6f4383d9/gatedcrschedv.log; IL=$ST/grade-77489c43int/gatedcrschedvi.log
MS=3fbdbe6969d1bfd0a98bb689e9e8d1d7de2d8281; IS=73b357cd2a3b5c4b6f5cbfd21f45d7e8a85db70e
W=$(mktemp -d /tmp/lane_six/gatednx-stage/work.XXXXXX); trap 'rm -rf "$W"' EXIT
P=0; F=0; ok() { P=$((P+1)); echo "PASS $*"; }; bad() { F=$((F+1)); echo "FAIL $*"; }

extract() { # extract <gates34-sched.sh> <out>: g34_stepscan, then everything from the g34_vgrade comment block to EOF
  awk '/^g34_stepscan\(\) \{/ {a = 1} /^# g34_sgrade / {a = 0} /^# g34_vgrade <log>/ {b = 1} a || b' "$1" > "$2"
  # refuse anything at top level that is not a comment, a function definition, an indented body line or G34_VAR_SERIAL=
  if grep -vnE '^(#|[[:space:]]|$|g34_[a-z_]+\(\) \{|G34_VAR_SERIAL=)' "$2" | grep -q .; then echo "EXTRACT-REFUSED $1: top-level code"; return 1; fi
  grep -q '^g34_vgrade() {' "$2" && grep -q '^g34_vbins() {' "$2" && grep -q '^g34_stepscan() {' "$2" || { echo "EXTRACT-REFUSED $1: a def is missing"; return 1; }
  bash -n "$2" || { echo "EXTRACT-REFUSED $1: bash -n"; return 1; }; }
grade() { ( . "$1"; g34_vgrade "$2" "$3" "$4" ); }   # grade <defs> <log> <tag> <s8>
reds() { sed -E 's/ \[not counted: .*\]$//' <<< "$1"; }

extract "$FUT" $W/fut.sh || exit 2; extract "$REF" $W/ref.sh || exit 2
cp "$ML" $W/m.log; cp "$IL" $W/i.log
GM=$(grade $W/fut.sh $W/m.log gatedcrschedv 6f4383d9); GMR=$(reds "$GM")
GI=$(grade $W/fut.sh $W/i.log gatedcrschedvi bcebbdab); GIR=$(grade $W/ref.sh $W/i.log gatedcrschedvi bcebbdab)
echo "main FUT: $(cut -c1-300 <<< "$GM")"; echo "int  FUT: $GI"

# 1 main: sampleci-agent has no crate at 6f4383d9, so no MISSING-STEP red for it
grep -q 'MISSING-STEP T:sampleci-agent' <<< "$GMR" && bad "1 main: MISSING-STEP T:sampleci-agent counted as red" || ok "1 main: no MISSING-STEP T:sampleci-agent red"
# 2 main: every cluster-mode stem with a fold marker in the step log is credited (0 NOT-RUN items)
nr=$(grep -o 'NOT-RUN' <<< "$GMR" | wc -l); nm=$(grep -cE '^=== fold stem ' $W/m.log)
[ "$nr" = 0 ] && ok "2 main: 0 NOT-RUN items ($nm fold marker lines in the log)" || bad "2 main: $nr NOT-RUN items although the log has $nm fold marker lines"
# 3 main: the real failures still make the row red (the 6 fixture-order fails in api_cluster_1)
grep -q 'RED (.*T:sample_project-api\[cluster-mode\] rc=101' <<< "$GMR" && ok "3 main: still RED on T:sample_project-api[cluster-mode] rc=101" || bad "3 main: the rc=101 red was lost"
# 4 int (pre-fold): byte-identical to the reference
[ "$GI" = "$GIR" ] && ok "4 int: grade identical to the reference" || { bad "4 int: grade differs from the reference"; echo "  ref: $GIR"; }
# 5 negative: a stem whose marker is gone (did not run) is still NOT-RUN
grep -vE '^=== fold stem pr_1941_pr1a_backendtype_peer_tests ' $W/m.log > $W/m5.log
grep -q 'T:sample_project-api\[cluster-mode\] pr_1941_pr1a_backendtype_peer_tests NOT-RUN' <<< "$(grade $W/fut.sh $W/m5.log t 6f4383d9)" && ok "5 neg: unmarked stem reads NOT-RUN" || bad "5 neg: unmarked stem not reported NOT-RUN"
# 6 negative: a marked stem whose result says 0 passed, 0 failed is RAN-0-TESTS
python3 -I - $W/m.log $W/m6.log <<'PY'
import sys
L = open(sys.argv[1], errors='replace').read().split('\n'); s = 0
for i, l in enumerate(L):
    if l.startswith('=== fold stem pr_1941_pr1b_peer_slot_builder_tests '): s = 1
    elif s and l.startswith('test result:'):
        L[i] = 'test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 249 filtered out; finished in 0.01s'; break
open(sys.argv[2], 'w').write('\n'.join(L))
PY
grep -q 'pr_1941_pr1b_peer_slot_builder_tests RAN-0-TESTS' <<< "$(grade $W/fut.sh $W/m6.log t 6f4383d9)" && ok "6 neg: 0-test stem reads RAN-0-TESTS" || bad "6 neg: 0-test stem not reported RAN-0-TESTS"
# 7 negative: at int sampleci-agent exists, so a dropped T:sampleci-agent[pg] step is still MISSING-STEP
grep -vF '== rc=0 T:sampleci-agent[pg]' $W/i.log > $W/i7.log
grep -q 'MISSING-STEP T:sampleci-agent\[pg\]' <<< "$(reds "$(grade $W/fut.sh $W/i7.log t bcebbdab)")" && ok "7 neg: int dropped sampleci-agent[pg] is MISSING-STEP" || bad "7 neg: int dropped sampleci-agent[pg] not red"
# 8 negative (fail closed): no REMOTE-RUN sha line = old rule, sampleci-agent stays MISSING-STEP on main
grep -v '^REMOTE-RUN START ' $W/m.log > $W/m8.log
grep -q 'MISSING-STEP T:sampleci-agent\[runner\]' <<< "$(reds "$(grade $W/fut.sh $W/m8.log t 6f4383d9)")" && ok "8 neg: no sha line keeps MISSING-STEP (fail closed)" || bad "8 neg: no sha line hid MISSING-STEP"
# 9 builder recipe, read-only (does not depend on the file under test)
git -C $GR grep -q -E '^name *= *"sampleci-agent"' $MS -- '*Cargo.toml'; a=$?; git -C $GR grep -q -E '^name *= *"sampleci-agent"' $IS -- '*Cargo.toml'; b=$?
lm=$(python3 $RR/gated-rows.py $GR $MS $MS --all --labels 2>&1); li=$(python3 $RR/gated-rows.py $GR $IS $IS --all --labels 2>&1)
if [ $a = 1 ] && [ $b = 0 ] && ! grep -q 'sampleci-agent' <<< "$lm" && [ "$(grep -c 'sampleci-agent' <<< "$li")" = 2 ]; then ok "9 recipe: sampleci-agent absent at main (builder omits it), both rows at int"; else bad "9 recipe: sampleci-agent selection (main grep rc=$a int rc=$b)"; fi
stems=$(awk -F'\t' '$2 == "sample_project-api[cluster-mode]" {print $3}' $RR/gated-rows.tsv | grep -oE -- '--test [A-Za-z0-9_]+' | awk '{print $2}' | sort -u)
ab=0; for s in $stems; do for h in $MS $IS; do git -C $GR cat-file -e $h:backend/crates/sample_project-api/tests/$s.rs 2>/dev/null || ab=$((ab+1)); done; done
fm=$(bash $RR/fold-translate.sh map $MS $stems 2>/dev/null | grep -cE '^FOLD-MAP .* api_cluster_[0-9]+$'); ns=$(wc -w <<< "$stems")
[ "$ab" = 0 ] && [ "$fm" = "$ns" ] && ok "10 recipe: all $ns cluster-mode stems exist at both shas; $fm map to api_cluster_N at main" || bad "10 recipe: absent=$ab mapped=$fm of $ns"
echo "FIXTURE PASS=$P FAIL=$F ($FUT)"; [ $F = 0 ]
