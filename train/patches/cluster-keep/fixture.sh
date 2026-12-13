#!/bin/bash
# fixture.sh [staged|live]   (L6 14 Dec, ONE SERVER PRODUCT keep list; read-only: launches nothing, no cargo, no ssh, no network)
# Runs the files under test against fake keep files, fake row logs and two real variants row logs copied into fixtures/, and
# compares every OTHER label with the live grader and the live launcher (the oracle). Files under test:
#   staged (default): ./queue-X-gated-nx.sh ./gates34-sched.sh ./cluster_keep.py ./precut-grade.sh ./sched-wholesuite-grade.sh
#   live:             the same names under /var/tmp/example-lane/rr (and rr/lintcut); expected to fail the keep-list checks.
# Reads the local clone (git cat-file/grep/archive at two pinned shas) and the live fold translator (L6_FOLD_FETCH=0, its cache
# under a mktemp dir here). The g34_* defs are extracted by def-line ranges and checked with bash -n before they are sourced; the
# launcher's per-row loop (X=(); for r in ... done) is extracted the same way and run with the slot, q and launch left out.
# Prints one PASS/FAIL line per check and "FIXTURE PASS=n FAIL=m (<mode>)"; exit 0 only when FAIL=0.
set -u
D=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); RR=/var/tmp/example-lane/rr; FX=$D/fixtures; GR=/home/reviewer/src/sample_project6
# Mode default: staged when the staged copies sit beside this script (the staging dir), else live (the installed rr/ files), so
# `bash train/patches/cluster-keep/fixture.sh` runs from the repo. Pass staged|live to choose.
MODE=${1:-}; [ -n "$MODE" ] || { [ -f "$D/queue-X-gated-nx.sh" ] && [ -f "$D/cluster_keep.py" ] && MODE=staged || MODE=live; }
if [ "$MODE" = staged ] && ! [ -f "$D/queue-X-gated-nx.sh" ]; then echo "FIXTURE: no staged copies beside this script; run: fixture.sh live"; exit 2; fi
case "$MODE" in
  staged) LAU=$D/queue-X-gated-nx.sh; GRD=$D/gates34-sched.sh; HLP=$D/cluster_keep.py; PCG=$D/precut-grade.sh; SWG=$D/sched-wholesuite-grade.sh;;
  live) LAU=$RR/queue-X-gated-nx.sh; GRD=$RR/lintcut/gates34-sched.sh; HLP=$RR/cluster_keep.py; PCG=$RR/lintcut/precut-grade.sh; SWG=$RR/lintcut/sched-wholesuite-grade.sh;;
  *) echo "usage: fixture.sh [staged|live]"; exit 2;;
esac
REFG=${FIXTURE_REF_GRADER:-$RR/lintcut/gates34-sched.sh}; REFL=${FIXTURE_REF_LAUNCHER:-$RR/queue-X-gated-nx.sh}
M=70e2b92d3867aa2f825d6455163b7222f68633d9   # main: a fold sha (tests/fold/groups.tsv present)
I=a61b976ddb36b67969a3b1d812616e02985ecd62   # integration (L4's keep-list sha): pre-fold
W=$(mktemp -d /tmp/lane_six/ckeep-stage/work.XXXXXX); trap 'rm -rf "$W"' EXIT
export L6_FOLD_CACHE=$W/fcache L6_FOLD_FETCH=0
P=0; F=0; ok() { P=$((P+1)); echo "PASS $*"; }; bad() { F=$((F+1)); echo "FAIL $*"; }
CL='sample_project-api[cluster-mode]'

# ---------------------------------------------------------------- extraction
extract() { # extract <gates34-sched.sh> <out>: g34_stepscan, then everything from the g34_vgrade comment block to EOF (house form)
  awk '/^g34_stepscan\(\) \{/ {a = 1} /^# g34_sgrade / {a = 0} /^# g34_vgrade <log>/ {b = 1} a || b' "$1" > "$2"
  if grep -vnE '^(#|[[:space:]]|$|g34_[a-z_]+\(\) \{|G34_VAR_SERIAL=)' "$2" | grep -q .; then echo "EXTRACT-REFUSED $1: top-level code"; return 1; fi
  grep -q '^g34_vgrade() {' "$2" && grep -q '^g34_vbins() {' "$2" && grep -q '^g34_stepscan() {' "$2" || { echo "EXTRACT-REFUSED $1: a def is missing"; return 1; }
  bash -n "$2" || { echo "EXTRACT-REFUSED $1: bash -n"; return 1; }; }
extract "$GRD" $W/fut.sh || exit 2; extract "$REFG" $W/ref.sh || exit 2
# grade <defs> <log> <keep> [gated-rows]: g34_vgrade line; notes <defs> <log> <keep>: g34_vkeepnotes lines (none if undefined)
grade() { ( export G34_CLUSTER_KEEP=$3 G34_CLUSTER_KEEP_PY=$HLP G34_GATED_ROWS=${4:-$W/gr.tsv}; . "$1"; g34_vgrade "$2" t s8 ); }
notes() { ( export G34_CLUSTER_KEEP=$3 G34_CLUSTER_KEEP_PY=$HLP; . "$1"; declare -F g34_vkeepnotes >/dev/null && g34_vkeepnotes "$2" ); }
reds() { sed -E 's/ \[not counted: .*\]$//' <<< "$1"; }
has() { grep -qF -- "$2" <<< "$1"; }

# the launcher's per-row loop, run alone: loop <launcher> <fold 0|1> <sha> <keep> <rows file> -> X entries (stdout), rc of the loop
loop() { local L=$1 f=$2 h=$3 k=$4 rf=$5 x=$W/loop.$RANDOM
  awk '/^X=\(\); for r in "\$\{R\[@\]\}"/ {a = 1} a {print} a && /X\+=\("\$r"\); done$/ {exit}' "$L" > $x.body
  grep -q '^X=()' $x.body && grep -q 'X+=("$r"); done$' $x.body || { echo "LOOP-EXTRACT-REFUSED $L"; return 7; }
  { echo 'set -u; mapfile -t R < "$RF"'
    echo 'APIF="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"'
    echo "TL='env SAMPLECI_TEST_LANES=10-33 SAMPLECI_TEST_LANE_WAIT=1800 ../scripts/test-lane.sh'"
    echo 'NX="SAMPLECI_TEST_PG_HOST=127.0.0.12 ../scripts/nextest-lanes.sh --slots 12 --"; GR=/home/reviewer/src/sample_project6; H=$SHA; l6fold=$FOLD'
    cat $x.body; echo 'printf "%s\n" "${X[@]}"'; } > $x.sh
  bash -n $x.sh || return 7
  RF=$rf SHA=$h FOLD=$f G34_CLUSTER_KEEP=$k G34_CLUSTER_KEEP_PY=$HLP bash $x.sh; }

# ---------------------------------------------------------------- fake inputs
printf '%s\t%s\t%s\n' 'other-a' 'other-a[x]' '$TL cargo test --locked -p other-a --features x --no-fail-fast' \
  'sample_project-api' "$CL" '$TL cargo test --locked -p sample_project-api --features $APIF,cluster-mode --test stem_b1 --test stem_b2 --test stem_a1 --test stem_a2 --test stem_x --no-fail-fast -- --test-threads=1' \
  'other-b' 'other-b[y]' '$TL cargo test --locked -p other-b --features y --no-fail-fast' > $W/gr.tsv
printf '# fake keep list\nB\tstem_b1\nB\tstem_b2\nARM\tstem_a1\tstem_a1::t_one\nARM\tstem_a1\tstem_a1::t_two\nARM\tstem_a2\sample::tests::case_005\n' > $W/keep.tsv
res() { echo "test result: ok. $1 passed; ${2:-0} failed; 0 ignored; 0 measured; 9 filtered out; finished in 0.10s"; }
# blk <fold|pre> <stem> <prog> <passed> [failed]: one stem's head-section lines
blk() { if [ "$1" = fold ]; then echo "=== fold stem $2 $3 ==="; echo "     Running tests/fold/$3.rs (/t/debug/deps/$3-0123)"; else echo "     Running tests/$2.rs (/t/debug/deps/$2-0123)"; fi; res "$4" "${5:-0}"; }
other() { echo "     Running unittests src/lib.rs (/t/debug/deps/$1-0123)"; res 7; echo '-- tail'; res 7; echo "STEPSECS=10"; echo "== rc=${2:-0} T:$1"; }
# mklog <out> <fold|pre> <cluster rc> <cluster head-section lines (stdin)> ; tail lines from $TAIL
mklog() { { echo 'DETACHED-START'; other 'other-a[x]'; cat; echo '-- tail'; printf '%s\n' "${TAIL:-STEPSECS=99}"; echo "== rc=$3 T:$CL"; other 'other-b[y]' "${OBRC:-0}"; echo 'DETACHED-END rc=0'; } > "$1"; }
good() { local m=$1; blk $m stem_b1 api_cluster_0 4; blk $m stem_b2 api_cluster_1 2; blk $m stem_a1 api_cluster_0 2; blk $m stem_a2 api_01 1; }

echo "== mode $MODE: launcher $LAU, grader $GRD, helper $HLP"
for m in fold pre; do
  # 1 the good shape is GREEN
  good $m | mklog $W/g.$m.log $m 0; g=$(grade $W/fut.sh $W/g.$m.log $W/keep.tsv)
  [ "$g" = "GRADE VAR t-s8 GREEN (3 steps)" ] && ok "1.$m exactly the keep list ran: GREEN" || bad "1.$m good log not GREEN: $g"
  # 2 an A stem (not on the list) ran: red A-GRADED
  { good $m; blk $m stem_x api_cluster_1 5; } | mklog $W/a.$m.log $m 0; g=$(grade $W/fut.sh $W/a.$m.log $W/keep.tsv)
  has "$g" "RED (" && has "$g" "T:$CL stem_x A-GRADED" && ok "2.$m A stem ran: RED A-GRADED" || bad "2.$m A stem graded without A-GRADED red: $g"
  # 3 a B stem dropped: red NOT-RUN
  { blk $m stem_b1 api_cluster_0 4; blk $m stem_a1 api_cluster_0 2; blk $m stem_a2 api_01 1; } | mklog $W/b3.$m.log $m 0; g=$(grade $W/fut.sh $W/b3.$m.log $W/keep.tsv)
  has "$g" "RED (" && has "$g" "T:$CL stem_b2 NOT-RUN" && ok "3.$m dropped B stem: RED NOT-RUN" || bad "3.$m dropped B stem not red: $g"
  # 4 a B stem ran 0 tests: red RAN-0-TESTS
  { blk $m stem_b1 api_cluster_0 4; blk $m stem_b2 api_cluster_1 0; blk $m stem_a1 api_cluster_0 2; blk $m stem_a2 api_01 1; } | mklog $W/b4.$m.log $m 0; g=$(grade $W/fut.sh $W/b4.$m.log $W/keep.tsv)
  has "$g" "RED (" && has "$g" "T:$CL stem_b2 RAN-0-TESTS" && ok "4.$m 0-test B stem: RED RAN-0-TESTS" || bad "4.$m 0-test B stem not red: $g"
  # 5 an ARM stem lost a listed test: red ARM-DROPPED
  { blk $m stem_b1 api_cluster_0 4; blk $m stem_b2 api_cluster_1 2; blk $m stem_a1 api_cluster_0 1; blk $m stem_a2 api_01 1; } | mklog $W/a5.$m.log $m 0; g=$(grade $W/fut.sh $W/a5.$m.log $W/keep.tsv)
  has "$g" "RED (" && has "$g" "T:$CL stem_a1 ARM-DROPPED ran=1 listed=2" && ok "5.$m ARM stem missing a listed test: RED ARM-DROPPED" || bad "5.$m ARM-DROPPED not red: $g"
  # 6 an ARM stem ran an unlisted test: red ARM-EXTRA
  { blk $m stem_b1 api_cluster_0 4; blk $m stem_b2 api_cluster_1 2; blk $m stem_a1 api_cluster_0 3; blk $m stem_a2 api_01 1; } | mklog $W/a6.$m.log $m 0; g=$(grade $W/fut.sh $W/a6.$m.log $W/keep.tsv)
  has "$g" "RED (" && has "$g" "T:$CL stem_a1 ARM-EXTRA ran=3 listed=2" && ok "6.$m ARM stem with an extra test: RED ARM-EXTRA" || bad "6.$m ARM-EXTRA not red: $g"
  # 7 an ARM stem did not run: red NOT-RUN
  { blk $m stem_b1 api_cluster_0 4; blk $m stem_b2 api_cluster_1 2; blk $m stem_a1 api_cluster_0 2; } | mklog $W/a7.$m.log $m 0; g=$(grade $W/fut.sh $W/a7.$m.log $W/keep.tsv)
  has "$g" "RED (" && has "$g" "T:$CL stem_a2 NOT-RUN" && ok "7.$m ARM stem not run: RED NOT-RUN" || bad "7.$m unrun ARM stem not red: $g"
  # 8 a failing listed test: counts equal, red only by the step rc, and no UNLISTED note
  if [ $m = fold ]; then TL1='test stem_a1::t_one ... FAILED'; TL2='---- stem_a1::t_one stdout ----'; else TL1='test t_one ... FAILED'; TL2='---- t_one stdout ----'; fi
  { blk $m stem_b1 api_cluster_0 4; blk $m stem_b2 api_cluster_1 2; blk $m stem_a1 api_cluster_0 1 1; blk $m stem_a2 api_01 1; } \
    | TAIL=$(printf '%s\n' "$(blk $m stem_a1 api_cluster_0 1 1 | grep Running)" "$TL1" "$TL2" 'test result: FAILED. 1 passed; 1 failed') mklog $W/f8.$m.log $m 101
  g=$(grade $W/fut.sh $W/f8.$m.log $W/keep.tsv); n=$(notes $W/fut.sh $W/f8.$m.log $W/keep.tsv)
  [ "$g" = "GRADE VAR t-s8 RED (T:$CL rc=101)" ] && [ -z "$n" ] && ok "8.$m listed test fails: RED by rc only, no UNLISTED note" || bad "8.$m listed failure: grade '$g' notes '$n'"
  # 9 an unlisted test of an ARM stem fails (and a B stem test fails): one UNLISTED note, for the ARM stem only, once
  if [ $m = fold ]; then U1='test stem_a1::t_other ... FAILED'; U2='---- stem_a1::t_other stdout ----'; U3='test stem_b1::anything ... FAILED'; else U1='test t_other ... FAILED'; U2='---- t_other stdout ----'; U3='test anything ... FAILED'; fi
  { blk $m stem_b1 api_cluster_0 3 1; blk $m stem_b2 api_cluster_1 2; blk $m stem_a1 api_cluster_0 1 1; blk $m stem_a2 api_01 1; } \
    | TAIL=$(printf '%s\n' "$(blk $m stem_b1 api_cluster_0 3 1 | grep Running)" "$U3" "$(blk $m stem_a1 api_cluster_0 1 1 | grep Running)" "$U1" "$U2" "$U1") mklog $W/f9.$m.log $m 101
  n=$(notes $W/fut.sh $W/f9.$m.log $W/keep.tsv)
  [ "$n" = "CLUSTER-KEEP-UNLISTED-FAIL stem_a1 stem_a1::t_other" ] && ok "9.$m unlisted ARM failure: one CLUSTER-KEEP-UNLISTED-FAIL line" || bad "9.$m unlisted note: '$n'"
  # 10 another label's red step and grade are untouched (same line as the live grader, keep label green)
  good $m | OBRC=1 mklog $W/o.$m.log $m 0; g=$(grade $W/fut.sh $W/o.$m.log $W/keep.tsv)
  [ "$g" = "GRADE VAR t-s8 RED (T:other-b[y] rc=1)" ] && ok "10.$m other label red step graded as before" || bad "10.$m other label: $g"
done

# 11 malformed keep files are refused: by the helper (rc 3, one reason), by the grader (CLUSTER-KEEP-INVALID red) and by the launcher
#    (rc 2, ERROR, nothing in X)
awk -F'\t' 'NR==18{print "T:"$2"|"$3}' $FX/gated-rows.tsv > $W/r18.txt
i=0; while IFS='|' read -r why body; do i=$((i+1)); printf "$body" > $W/bad$i.tsv
  h=$(python3 -I "$HLP" spec --keep $W/bad$i.tsv 2>&1); hr=$?
  g=$(grade $W/fut.sh $W/g.fold.log $W/bad$i.tsv)
  l=$(loop "$LAU" 1 $M $W/bad$i.tsv $W/r18.txt 2>&1); lr=$?   # the launcher must refuse for the SAME reason (not, say, a missing stem)
  if [ $hr = 3 ] && has "$h" "CLUSTER-KEEP-REFUSED" && has "$g" "RED (" && has "$g" "CLUSTER-KEEP-INVALID" && [ $lr = 2 ] && has "$l" "ERROR: CLUSTER-KEEP refused" && has "$l" "$h" && ! has "$l" "T:$CL|"; then
    ok "11.$i malformed keep ($why) refused by helper, grader and launcher"
  else bad "11.$i malformed keep ($why) accepted somewhere: helper rc=$hr grade='$(cut -c1-120 <<< "$g")' launcher rc=$lr"; fi
done <<'BAD'
unknown kind|B\tstem_b1\nX\tstem_a1\n
B with 3 fields|B\tstem_b1\textra\n
ARM with 2 fields|ARM\tstem_a1\n
ARM path not under its stem|ARM\tstem_a1\tstem_a2::t_one\n
ARM path with a bad segment|ARM\tstem_a1\tstem_a1::t-one\n
ARM row twice|ARM\tstem_a1\tstem_a1::t\nARM\tstem_a1\tstem_a1::t\n
B row twice|B\tstem_b1\nB\tstem_b1\n
stem both B and ARM|B\tstem_a1\nARM\tstem_a1\tstem_a1::t\n
no row at all|# only a comment\n
padded field|B\t stem_b1\n
CRLF line end|B\tstem_b1\r\n
space-separated not tab|B stem_b1\n
blank-only line|B\tstem_b1\n \t\n
BAD
h=$(python3 -I "$HLP" spec --keep $W/no-such-file.tsv 2>&1); hr=$?; g=$(grade $W/fut.sh $W/g.fold.log $W/no-such-file.tsv)
[ $hr = 3 ] && has "$g" "CLUSTER-KEEP-INVALID" && ok "11.m missing keep file refused (helper rc 3, grader red)" || bad "11.m missing keep file: helper rc=$hr grade='$g'"

# 12 the launch-time command, exact text (keep-small.tsv: 2 B, 2 ARM stems, one ARM path with a module), L6_NX_EXCLUDE unset (stays serial)
FEAT=s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness,cluster-mode
C="env SAMPLECI_TEST_LANES=10-33 SAMPLECI_TEST_LANE_WAIT=1800 ../scripts/test-lane.sh cargo test --locked -p sample_project-api --features $FEAT"
S1=pr_2026_05_04_cluster_state_tests; S2=pr_2026_09_29_doctor_trusted_proxy_loopback_tests
T1=test_01_cluster_state_returns_disabled_by_default; T2=test_06_cluster_state_viewer_role_returns_403; T3=cluster_battery::deny_a_viewer_and_an_editor_cannot_run_the_cluster_doctor
B12="$C --test pr_2026_05_04_cluster_settings_tests --test pr_2026_06_07_ec_class_routable_tests --no-fail-fast -- --test-threads=1"
wrap() { echo "T:$CL|( l6t0=\$(date +%s); { $1; l6kr=\$?; $2; l6kx=\$?; [ \$l6kr -ne 0 ] || l6kr=\$l6kx; $3; l6kx=\$?; [ \$l6kr -ne 0 ] || l6kr=\$l6kx; (exit \$l6kr); }; l6r=\$?; echo STEPSECS=\$(( \$(date +%s)-l6t0 )); exit \$l6r )"; }
EF=$(wrap "$B12" "$C --test $S1 --no-fail-fast -- --test-threads=1 --exact $S1::$T1 $S1::$T2" "$C --test $S2 --no-fail-fast -- --test-threads=1 --exact $S2::$T3")
EP=$(wrap "$B12" "$C --test $S1 --no-fail-fast -- --test-threads=1 --exact $T1 $T2" "$C --test $S2 --no-fail-fast -- --test-threads=1 --exact $T3")
XF=$(loop "$LAU" 1 $M $FX/keep-small.tsv $W/r18.txt 2>$W/xf.err); xfr=$?
XP=$(loop "$LAU" 0 $I $FX/keep-small.tsv $W/r18.txt 2>$W/xp.err); xpr=$?
[ $xfr = 0 ] && [ "$XF" = "$EF" ] && ok "12.1 fold sha ${M:0:8}: launch step is exactly the expected keep command" || { bad "12.1 fold launch step differs (rc=$xfr)"; diff <(echo "$EF" | sed 's/; /;\n/g') <(echo "$XF" | sed 's/; /;\n/g') | head -n 8 | cut -c1-200; }
[ $xpr = 0 ] && [ "$XP" = "$EP" ] && ok "12.2 pre-fold sha ${I:0:8}: launch step is exactly the expected keep command (<stem>:: stripped)" || { bad "12.2 pre-fold launch step differs (rc=$xpr)"; diff <(echo "$EP" | sed 's/; /;\n/g') <(echo "$XP" | sed 's/; /;\n/g') | head -n 8 | cut -c1-200; }
grep -q '^CLUSTER-KEEP keep-small.tsv b=2 arm_stems=2 arm_tests=3 commands=1+2 fold sha=34fed2fe$' $W/xf.err && ok "12.3 one CLUSTER-KEEP summary line at launch" || bad "12.3 summary line: $(cat $W/xf.err)"
# 12.4 the live fold translator turns the fold step into: B stems one group (build line + one run per stem), each ARM stem its own run with --exact
( . $RR/fold-translate.sh; l6_fold_tx $M "$XF" 2>$W/tx.err; echo "rc=$?" > $W/tx.rc; printf '%s' "$L6_FTX_STEP" > $W/tx.out )
ET="T:$CL|( l6t0=\$(date +%s); { { echo \"=== fold build: api_cluster_0 ===\"; $C --no-fail-fast --no-run --test api_cluster_0; echo \"FOLD-BUILD-RC \$?\"; echo \"=== fold stem pr_2026_05_04_cluster_settings_tests api_cluster_0 ===\"; $C --no-fail-fast --test api_cluster_0 -- --test-threads=1 pr_2026_05_04_cluster_settings_tests::; l6fxr=\$?; echo \"=== fold stem pr_2026_06_07_ec_class_routable_tests api_cluster_0 ===\"; $C --no-fail-fast --test api_cluster_0 -- --test-threads=1 pr_2026_06_07_ec_class_routable_tests::; l6fxx=\$?; [ \$l6fxr -ne 0 ] || l6fxr=\$l6fxx; (exit \$l6fxr); }; l6kr=\$?; { echo \"=== fold stem $S1 api_cluster_0 ===\"; $C --no-fail-fast --test api_cluster_0 -- --test-threads=1 --exact $S1::$T1 $S1::$T2; }; l6kx=\$?; [ \$l6kr -ne 0 ] || l6kr=\$l6kx; { echo \"=== fold stem $S2 api_01 ===\"; $C --no-fail-fast --test api_01 -- --test-threads=1 --exact $S2::$T3; }; l6kx=\$?; [ \$l6kr -ne 0 ] || l6kr=\$l6kx; (exit \$l6kr); }; l6r=\$?; echo STEPSECS=\$(( \$(date +%s)-l6t0 )); exit \$l6r )"
[ "$(cat $W/tx.rc)" = rc=0 ] && [ "$(cat $W/tx.out)" = "$ET" ] && ok "12.4 fold translator output at ${M:0:8} is exactly the expected per-stem form" || { bad "12.4 translated fold step differs ($(cat $W/tx.rc); $(head -c 200 $W/tx.err))"; diff <(echo "$ET" | sed 's/; /;\n/g') <(sed 's/; /;\n/g' $W/tx.out) | head -n 8 | cut -c1-200; }
# 12.5 a keep stem that is not a test file at the sha refuses the launch
{ cat $FX/keep-small.tsv; printf 'B\tpr_9999_no_such_file_tests\n'; } > $W/keep-missing.tsv
l=$(loop "$LAU" 1 $M $W/keep-missing.tsv $W/r18.txt 2>&1); lr=$?
[ $lr = 2 ] && has "$l" "not test files at 34fed2fe" && has "$l" "pr_9999_no_such_file_tests" && ok "12.5 keep stem missing at the sha: launch refused" || bad "12.5 missing stem not refused (rc=$lr): $(cut -c1-160 <<< "$l")"

# 13 every OTHER gated row launches byte-identically to the live launcher, at the fold and the pre-fold sha, with and without the
#    variants run's L6_NX_EXCLUDE
awk -F'\t' '!/^#/ && $2 != "" && $2 != "label" && $2 != "sample_project-api[cluster-mode]" {print "T:"$2"|"$3}' $FX/gated-rows.tsv > $W/others.txt
for f in 1 0; do h=$([ $f = 1 ] && echo $M || echo $I); for nx in '' "^T:(sampleci-inference|sample_project-api\\[cluster-mode\\])"; do
  a=$(L6_NX_EXCLUDE=$nx loop "$LAU" $f $h $FX/keep-small.tsv $W/others.txt 2>&1); b=$(L6_NX_EXCLUDE=$nx loop "$REFL" $f $h $FX/keep-small.tsv $W/others.txt 2>&1)
  [ -n "$a" ] && [ "$a" = "$b" ] && ok "13.$f${nx:+x} $(grep -c '^T:' <<< "$a") other steps identical to the live launcher (fold=$f${nx:+, NX_EXCLUDE set})" || bad "13.$f${nx:+x} other steps differ from the live launcher (fold=$f)"
done; done

# 14 real variants logs (fixtures/: main 6f4383d9 = fold, int bcebbdab = pre-fold; the old 87-stem command): other labels identical
for lg in main-6f4383d9-gatedcrschedv int-bcebbdab-gatedcrschedvi; do
  for vs in 'sample_project-api[embedded-frontend] sampleci-agent[pg]' 'sampleci-mcp[mcp-server]'; do
    a=$(G34_VAR_SERIAL=$vs grade $W/fut.sh $FX/$lg.log $D/keep-current.tsv $FX/gated-rows.tsv); b=$(G34_VAR_SERIAL=$vs grade $W/ref.sh $FX/$lg.log $D/keep-current.tsv $FX/gated-rows.tsv)
    [ "$a" = "$b" ] && ok "14 $lg G34_VAR_SERIAL='$vs': grade byte-identical to live" || { bad "14 $lg '$vs': grade differs from live"; echo "  fut: ${a:0:200}"; echo "  ref: ${b:0:200}"; }
  done
  a=$(grade $W/fut.sh $FX/$lg.log $D/keep-current.tsv $FX/gated-rows.tsv); b=$(grade $W/ref.sh $FX/$lg.log $D/keep-current.tsv $FX/gated-rows.tsv)
  strip() { python3 -I -c 'import re,sys
s=sys.stdin.read().strip(); m=re.match(r"GRADE VAR \S+ (\w+)(?: \((.*?)\))?( \[not counted: .*\])?$", s, re.S)
items=[i for i in (m.group(2) or "").split(", ") if i and not re.fullmatch(r"T:sample_project-api\[cluster-mode\] [a-z0-9_]+ (NOT-RUN|RAN-0-TESTS|A-GRADED|ARM-DROPPED ran=\d+ listed=\d+|ARM-EXTRA ran=\d+ listed=\d+)", i)]
print(sorted(items), m.group(3))'; }
  [ "$(strip <<< "$a")" = "$(strip <<< "$b")" ] && ok "14 $lg default serial label: every non-keep red item and the not-counted list equal live" || { bad "14 $lg non-keep items differ"; echo "  fut: $(strip <<< "$a" | cut -c1-200)"; echo "  ref: $(strip <<< "$b" | cut -c1-200)"; }
  echo "  info $lg FUT keep-label items: $(tr ',' '\n' <<< "$a" | grep -cE 'A-GRADED') A-GRADED, $(tr ',' '\n' <<< "$a" | grep -cE 'ARM-EXTRA') ARM-EXTRA, $(tr ',' '\n' <<< "$a" | grep -cE 'cluster-mode\] [a-z0-9_]+ (NOT-RUN|RAN-0-TESTS)') NOT-RUN/RAN-0 (an old full run is red under the keep list)"
done

# 15 the two callers: precut-grade.sh grade_variants and sched-wholesuite-grade.sh's variants block, with the notes line
fn=$(awk '/^grade_variants\(\) \{/ {a = 1} a {print} a && /; \}$/ {exit}' "$PCG"); mkdir -p $W/O; cp $W/f9.fold.log $W/O/vt.log
po=$( export G34_CLUSTER_KEEP=$W/keep.tsv G34_CLUSTER_KEEP_PY=$HLP G34_GATED_ROWS=$W/gr.tsv; . $W/fut.sh; O=$W/O; s8=s8; RED=(); GREEN=(); eval "$fn"; grade_variants vt; echo "RED#=${#RED[@]} ${RED[*]}")
has "$po" "PRECUT-GRADE GRADE VAR vt-s8 RED (T:$CL rc=101)" && has "$po" "PRECUT-GRADE CLUSTER-KEEP-UNLISTED-FAIL stem_a1 stem_a1::t_other" && has "$po" "RED#=1 vt RED" \
  && ok "15.1 precut-grade.sh grade_variants: GRADE line, the note line, one RED entry" || { bad "15.1 precut grade_variants"; echo "$po" | sed 's/^/  /'; }
blk15=$(awk '/^if \[ -n "\$VT" \]; then$/ {a = 1} a {print} a && /^fi$/ {exit}' "$SWG")
so=$( export G34_CLUSTER_KEEP=$W/keep.tsv G34_CLUSTER_KEEP_PY=$HLP G34_GATED_ROWS=$W/gr.tsv; . $W/fut.sh; fetch() { :; }; O=$W/O; VT=vt; s8=s8; rc=0; pend=0; REDS=$W/reds.tsv; : > $REDS; eval "$blk15"; echo "RC=$rc REDS#=$(grep -c . $REDS)")
has "$so" "GRADE VAR vt-s8 RED (T:$CL rc=101)" && has "$so" "CLUSTER-KEEP-UNLISTED-FAIL stem_a1 stem_a1::t_other" && has "$so" "RC=1 REDS#=1" \
  && ok "15.2 sched-wholesuite-grade.sh variants block: GRADE line, the note line, one REDS line" || { bad "15.2 sched variants block"; echo "$so" | sed 's/^/  /'; }

# 16 bash -n on every edited shell file under test
for s in "$LAU" "$GRD" "$PCG" "$SWG"; do bash -n "$s" && ok "16 bash -n ${s##*/}" || bad "16 bash -n ${s##*/}"; done
echo "FIXTURE PASS=$P FAIL=$F ($MODE)"; [ $F = 0 ]
