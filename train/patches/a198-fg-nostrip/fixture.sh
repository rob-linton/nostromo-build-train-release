#!/bin/bash
# A198 fixture: auto-one.sh's v9_plan on #87467 786c9119's live FEATURE-GATE refusal (stub signer grade, stub featgate-rows.py
# answering sample_project-api[embedded-frontend]), then the REAL strip (rr/headgate.sh l6_strip_at_cut, log /dev/null, which asks
# rr/gates34.py says: read-only) on the planned step with the plan's per-head list, as auto-one's strip_predict does.
# Live auto-one.sh 4ba001af: the strip empties it (rc 3). Staged: rc 0, the step stays; every other variant keeps its cut rule.
# Usage: fixture.sh <auto-one.sh>   (needs the fleet box: rr/headgate.sh, rr/moved-to-cut.txt, rr/gated-rows.tsv, gates34.py)
set -u; A=${1:?auto-one.sh}; D=$(cd "$(dirname "$0")" && pwd); RR=${FIXTURE_RR:-/var/tmp/example-lane/rr}; W=$(mktemp -d); trap 'rm -rf "$W"' EXIT; f=0
s=$(grep -n '^v9_plan()' "$A" | cut -d: -f1); e=$(awk -v s=$s 'NR>s && /^PY$/{print NR; exit}' "$A"); sed -n "$((s+1)),$((e-1))p" "$A" > $W/v9.py
P=17467; H=59a826ceb6fea8b59483c031decacd6d066a0769; h8=${H:0:8}
FG='T: unit backend/crates/sample_project-api: no green step at this head ran a test of it with the features its gated test files need (FEATURE-GATE, XO 6 Dec)'
plan() {  # <why line> <FGM json or ''> -> plan on stdout
  printf 'WHY %s\n' "$1" > $W/why; [ -n "$2" ] && printf 'FGM %s\n' "$2" >> $W/why; : > $W/carry; : > $W/steps; : > $W/calls
  FIXTURE_CALLS=$W/calls FIXTURE_FG=label AUTOONE_FEATGATE="$D/stub-featgate.sh" AUTOONE_GATED_TSV=$RR/gated-rows.tsv AUTOONE_SAC_DIR=$W L6_SAC_LIST=$RR/moved-to-cut.txt \
    python3 -I $W/v9.py $P $H origin/main $h8 $W/why $W/carry $W/steps $W /nonexistent-clone 2>&1; }
strip() {  # <sac list or ''> <step> -> rc of the real strip (3 = it empties the row)
  ( . $RR/headgate.sh 2>/dev/null; L6_SAC_LIST=${1:-$RR/moved-to-cut.txt} L6_SAC_RR=$RR L6_SAC_LOG=/dev/null l6_strip_at_cut $P "l6one$P l6one$P #$P" $H rows "$2" >/dev/null 2>&1; echo $? ) 7>&- 8>&-; }
ck() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; f=$((f+1)); fi; }
o=$(plan "$FG" '{"crate": "backend/crates/sample_project-api", "pkg": "sample_project-api", "features": [], "tests": "pr_2026_10_09_lake_vector_datafile_label_red_tests"}')
st=$(sed -n 's/^STEP //p' <<<"$o" | head -1); sac=$(sed -n 's/^SAC \([^ ]*\) .*/\1/p' <<<"$o")
ck '1 the FEATURE-GATE refusal plans the gated step' '[[ "$st" == "T:sample_project-api[embedded-frontend]|"* ]]'
ck '1 the real strip keeps it with the plan'"'"'s per-head list (rc 0; the live file: no list, rc 3)' '[ "$(strip "$sac" "$st")" = 0 ]'
ck '1 the log says why (FEATURE-GATE-NOSTRIP)' 'grep -q "^NOTE FEATURE-GATE-NOSTRIP (A198): T:sample_project-api\[embedded-frontend\]" <<<"$o"'
v=$(awk -F'\t' '!/^#/ && $2!="" && $2!="sample_project-api[embedded-frontend]" && $2 ~ /\[/ {print $2; exit}' $RR/gated-rows.tsv)
vc=$(awk -F'\t' -v l="$v" '$2==l{print $3; exit}' $RR/gated-rows.tsv)
ck "2 another variant (T:$v) keeps the cut rule under the same list (same rc as the live list)" '[ -n "$sac" ] && [ "$(strip "$sac" "T:$v|( $vc )")" = "$(strip "" "T:$v|( $vc )")" ]'
ck '2 the per-head list has one line per other label' '[ -n "$sac" ] && [ "$(grep -c "keep-if-gated:" "$sac")" -ge "$(awk -F"\t" "!/^#/ && \$2!=\"\"" $RR/gated-rows.tsv | wc -l)" ] '
o=$(AUTOONE_FG_NOSTRIP=0 plan "$FG" '{"crate": "backend/crates/sample_project-api", "pkg": "sample_project-api", "features": [], "tests": "x"}')
ck '3 AUTOONE_FG_NOSTRIP=0: off, no per-head list' '! grep -q "^SAC " <<<"$o" && ! grep -q NOSTRIP <<<"$o"'
o=$(AUTOONE_FG_FIRST=1 plan "T: unit backend/crates/sample_project-api: no green step at this head ran a test of it" '')
ck '4 an A193 first-launch placement (no live refusal) is NOT kept out (narrow, observer)' '! grep -q NOSTRIP <<<"$o"'
echo "fixture: $f failed"; exit $((f > 0))
