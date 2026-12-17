#!/bin/bash
# A193 fixture: auto-one.sh's v9_plan with a stub signer grade and a stub featgate-rows.py. Fails on the live auto-one.sh
# (case 1: no gated row at the first launch) and passes on the staged one. Usage: fixture.sh <auto-one.sh>
set -u; A=${1:?auto-one.sh}; D=$(cd "$(dirname "$0")" && pwd); W=$(mktemp -d); trap 'rm -rf "$W"' EXIT; f=0
s=$(grep -n '^v9_plan()' "$A" | cut -d: -f1); e=$(awk -v s=$s 'NR>s && /^PY$/{print NR; exit}' "$A"); sed -n "$((s+1)),$((e-1))p" "$A" > $W/v9.py
printf 'x\tsample_project-api[embedded-frontend]\tcargo test --locked -p sample_project-api --features embedded-frontend --no-fail-fast\n' > $W/gr.tsv
H=3fc18aec3795e3eae26cff870522b8dbe7847ff4
plan() {  # <why lines> <fgm line or ''> <FG mode> <AUTOONE_FG_FIRST>
  printf '%s\n' "$1" > $W/why; [ -n "$2" ] && printf 'FGM %s\n' "$2" >> $W/why; : > $W/carry
  printf '%s\n' 'T:sample_project-api-api_25|( cargo test --locked --no-fail-fast -p sample_project-api --features test-license-injection --test api_25 )' > $W/steps
  : > $W/calls; FIXTURE_CALLS=$W/calls FIXTURE_FG=$3 AUTOONE_FG_FIRST=$4 AUTOONE_FEATGATE="$D/stub-featgate.sh" AUTOONE_GATED_TSV=$W/gr.tsv AUTOONE_SAC_DIR=$W \
    python3 -I $W/v9.py 17423 $H origin/main 41264523 $W/why $W/carry $W/steps $W /nonexistent-clone 2>&1; }
ck() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; f=$((f+1)); fi; }
NG='T: unit backend/crates/sample_project-api: no green step at this head ran a test of it'
o=$(plan "WHY $NG" '' label 1)
ck '1 first launch: the gated row goes out with the first rows' 'grep -q "STEP T:sample_project-api\[embedded-frontend\]" <<<"$o"'
ck '1 the planned steps were passed' 'grep -q -- "--test api_25" $W/calls.planned 2>/dev/null'
ck '1 called with --from-head origin/main' 'grep -q -- "--from-head origin/main --planned" $W/calls'
o=$(plan "WHY $NG" '' none 1)
ck '2 a change that touches no gated file: no extra row' '! grep -q "embedded-frontend" <<<"$o"'
o=$(plan "WHY $NG" '' label 0)
ck '3 AUTOONE_FG_FIRST=0: off' '! grep -q "embedded-frontend" <<<"$o" && [ ! -s $W/calls ]'
o=$(plan "WHY T: unit backend/crates/sample_project-api: no green step at this head ran a test of it with the features its gated test files need (FEATURE-GATE, XO 6 Dec)" '{"crate": "backend/crates/sample_project-api", "features": [], "pkg": "sample_project-api", "tests": "x"}' label 1)
ck '4 the signer already names it (fgmissing): the old path, --from-head not called' 'grep -q "STEP T:sample_project-api\[embedded-frontend\]" <<<"$o" && ! grep -q -- --from-head $W/calls'
o=$(plan "WHY A: no arm result at head 41264523" '' label 1)
ck '5 no untested-unit reason: --from-head not called' '[ ! -s $W/calls ]'
echo "fixture: $f failed"; exit $((f > 0))
