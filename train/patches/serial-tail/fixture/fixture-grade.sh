#!/bin/bash
# fixture-grade.sh <sched-wholesuite-grade.sh file>: L6 13 Dec (XO YES, serial tail; L6 decision Q2). Runs the whole-suite grade in
# proof mode (SCHED_TAG_* set: no green file, no red-owner run) on fake crapisched row logs at main 6f4383d9 (SCHED_LOG_DIR), with
# gates, variants, lint, cut-ready rows and coverage off and a zero-leak floor stub. Checks: a T:api-full-serial-tail step with
# rc != 0, or a SERIAL-TAIL NOT-RUN / NAME-MISSING / COUNT MISMATCH / LIST-MALFORMED line, grades RED (rc 1) with the line quoted
# in a "GRADE TAIL" line and an OWNER item; a green tail grades GREEN; a row with no tail step grades as the live file does.
# Expected: FAIL on the live file, PASS on the .new. Reads the repo with git show only; writes only under its own temp dir.
set -u
F=$(readlink -f "$1"); LIVE=/var/tmp/example-lane/rr/lintcut/sched-wholesuite-grade.sh; T=$(mktemp -d /tmp/lane_six/serialtail-stage/fxg.XXXXXX)
SHA=3fbdbe6969d1bfd0a98bb689e9e8d1d7de2d8281; s8=${SHA:0:8}; pass=0; fail=0
GOV='pr_2026_09_24_mcp_governed_retrieval_load_tests::governed_retrieval_is_never_throttled_under_sustained_horizontal_load'
printf '#!/usr/bin/env python3\nprint("ZERO-LEAK zl_stub GREEN (1 ran; fixture stub)")\nprint("FLOOR-OK 1 fixture stub")\n' > $T/zl.py
mkrow() {  # mkrow <case dir> <tail block (row-log lines, may be empty)> <tail raw .out lines>
  local d=$1; mkdir -p $d/crapisched
  { echo "== rc=0 T:api-full"
    printf '%s\n' "$2" | sed '/^$/d'
    echo "     Running tests/x.rs (target/debug/deps/sampleci_x-0123456789abcdef)"
    echo "test result: ok. 5 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.10s"
    echo "== rc=0 T:sampleci-inference-serial"
    echo "DETACHED-END rc=0 utc=2026-12-13T12:00:00Z"; } > $d/crapisched-$s8-2f.log
  printf '%s\n' "$3" | sed '/^$/d' > $d/crapisched/$s8-api-serial-tail.out
  echo "     Summary [  10.000s] 100 tests run: 100 passed, 8 skipped" > $d/crapisched/$s8-api.out
}
grade() {  # grade <file> <case dir> -> $d/<name>.out
  env SCHED_STATE_DIR=$2/state-$3 SCHED_LOG_DIR=$2 SCHED_TAG_WS=crapisched SCHED_TAG_G= SCHED_TAG_V= SCHED_TAG_L= SCHED_TAG_CR= SCHED_COV=0 \
    SCHED_STATE_DB=$T/no.db SCHED_VOID_ROWS=$T/void.txt SCHED_PRIOR_EXPLAINED=$T/pfx.txt SCHED_PRIOR_HASHES=$T/pfx.hashes ZL_FLOOR=$T/zl.py \
    SCHED_OWNERS=$T/owners.tsv LASTGREEN_DIR=$T/lg MAIN_LAST_GREEN_FILE=$T/mlg.txt bash "$1" $SHA main > $2/$3.out 2>&1; echo $? > $2/$3.rc; }
chk() { if eval "$2"; then echo "PASS $1"; pass=$((pass+1)); else echo "FAIL $1"; fail=$((fail+1)); fi; }
case1() {  # case1 <name> <tail lines> <tail raw> <want rc> <pattern in a GRADE TAIL line or ->
  local d=$T/$1; mkrow $d "$2" "$3"; grade "$F" $d fut; grade $LIVE $d live
  local r; r=$(cat $d/fut.rc); local gl; gl=$(grep -E '^GRADE TAIL ' $d/fut.out | head -n 1)
  echo "  [$1] file rc=$r live rc=$(cat $d/live.rc) :: ${gl:-no GRADE TAIL line} :: $(grep -E '^GRADE-END' $d/fut.out)"
  if [ "$5" = - ]; then chk "$1: no tail step: same GRADE lines and rc as the live file, no GRADE TAIL line" \
      "[ \"\$(grep -E '^GRADE' $d/fut.out | grep -v '^GRADE TAIL')\" = \"\$(grep -E '^GRADE' $d/live.out)\" ] && [ $r = \$(cat $d/live.rc) ] && [ -z \"$gl\" ]"
  else chk "$1: grade rc $4 and a GRADE TAIL line matching '$5'" "[ $r = $4 ] && grep -qE '^GRADE TAIL crapisched-$s8 $5' $d/fut.out"
    [ "$4" = 1 ] && chk "$1: OWNER line quotes the tail reason" "grep -qE '^OWNER .*T:api-full-serial-tail rc=' $d/fut.out"; fi; }
echo "FIXTURE-GRADE file=$F root=$T"
case1 tail-green "SERIAL-TAIL COUNT OK par=100 tail=8 list=108 listed=8
SERIAL-TAIL n=8 secs=600 rc=0
== rc=0 T:api-full-serial-tail" "        PASS [   1.000s] (1/1) sample_project-api::api_02 retrieval_quality_eval_tests::tier_h_retrieval_quality_eval" 0 'GREEN rc=0 :: SERIAL-TAIL COUNT OK'
case1 tail-red-baselined-test "SERIAL-TAIL COUNT OK par=100 tail=8 list=108 listed=8
SERIAL-TAIL n=8 secs=600 rc=100
== rc=100 T:api-full-serial-tail" "        FAIL [   1.000s] (1/1) sample_project-api::api_tli_1 $GOV" 1 'RED rc=100 :: T:api-full-serial-tail rc=100'
case1 tail-red-new-test "SERIAL-TAIL COUNT OK par=100 tail=8 list=108 listed=8
SERIAL-TAIL n=8 secs=600 rc=100
== rc=100 T:api-full-serial-tail" "        FAIL [   1.000s] (1/1) sample_project-api::api_12 lg_integration_keys_tests::t4_expired_key_is_refused" 1 'RED rc=100'
case1 tail-not-run "SERIAL-TAIL NOT-RUN ran=none rc=4: the serial tail ran no test, so this step proves nothing (the signer refuses it)
SERIAL-TAIL n=0 secs=3 rc=4
== rc=4 T:api-full-serial-tail" "" 1 'RED rc=4 :: SERIAL-TAIL NOT-RUN'
case1 tail-name-missing "SERIAL-TAIL NAME-MISSING sample::tests::case_008 matches no test in cargo nextest list at 6f4383d9: fix or remove its line
SERIAL-TAIL COUNT OK par=100 tail=7 list=107 listed=8
SERIAL-TAIL n=7 secs=500 rc=0
== rc=1 T:api-full-serial-tail" "" 1 'RED rc=1 :: SERIAL-TAIL NAME-MISSING sample::tests::case_008'
case1 tail-count-mismatch "SERIAL-TAIL COUNT MISMATCH par=99 tail=8 list=108 listed=8 found=8: parallel + tail must equal cargo nextest list
SERIAL-TAIL n=8 secs=600 rc=0
== rc=1 T:api-full-serial-tail" "" 1 'RED rc=1 :: SERIAL-TAIL COUNT MISMATCH'
case1 tail-list-malformed "SERIAL-TAIL LIST-MALFORMED rr/serial-tail-tests.txt:12 api_02::bad (ERROR: nothing launched)" "" 1 'RED rc=none :: SERIAL-TAIL LIST-MALFORMED'
case1 no-tail-step "" "" 0 -
echo "FIXTURE-COUNTS pass=$pass fail=$fail total=$((pass+fail))"; [ $fail = 0 ]
