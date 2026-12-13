#!/bin/bash
# fixture.sh <file under test> <base file>: L6 13 Dec (XO YES, serial tail; install-first, observer reviews after).
# Builds rows with <file under test> (queue-X-cut33pp.sh form) against a FAKE slot q() that records its arguments instead of
# launching, then runs the api steps (T:api-full*) through the LIVE rr/l6-rampg-cap-wrap.sh (read-only) with nextest-lanes.sh
# and cargo replaced by nxstub.py (records every call's argv and the tests it ran). <base file> is the file the change is built
# on: an empty or missing list must give its exact q() arguments. Nothing under rr/ is written; no ssh; no row is launched.
# Expected: FAIL on the live files (no serial tail), PASS on the .new files. Exit 0 = all checks pass.
set -u
FUT=$(readlink -f "$1"); BASE=$(readlink -f "$2"); HERE=/tmp/lane_six/serialtail-stage/fixture
GR=/home/reviewer/src/sample_project6; WRAP=/var/tmp/example-lane/rr/l6-rampg-cap-wrap.sh
ROOT=$(mktemp -d /tmp/lane_six/serialtail-stage/fx.XXXXXX)
SHA_F=3fbdbe6969d1bfd0a98bb689e9e8d1d7de2d8281   # fold, old F13 tripwire (no tripwire filter)
SHA_T=7e138e77a0716667d42165424b96a0b1703a0323   # fold + F14 tripwire golden (api-full has -E 'not test(/^tripwire::/)')
SHA_P=$(git -C $GR rev-parse 6cd3a346c5^{commit})   # pre-fold (no groups.tsv): stems are binaries
STAGED_LIST=/tmp/lane_six/serialtail-stage/serial-tail-tests.txt
echo "FIXTURE file=$FUT base=$BASE root=$ROOT"

# the three tests the scenario lists use (names as nextest shows them at a fold sha: program, stem::test)
N1=sample::tests::case_009
N2=sample::tests::case_010
N3=sample::tests::case_011
EV="$SHA_F crapisched-6f4383d9-2f l6m4-6f4383d9-n fixture bar phrase"
mklist() { local f=$1; shift; { echo "# fixture list"; echo; for n in "$@"; do printf '%s\t%s\n' "$n" "$EV"; done; } > "$f"; }

universe() {  # $1 = fold|prefold: the fake test universe (binary, test, ignored)
  local k=$1
  while IFS=' ' read -r g st t ig; do
    if [ "$k" = fold ]; then printf '%s\t%s::%s\t%s\n' "$g" "$st" "$t" "$ig"; else printf '%s\t%s\t%s\n' "$st" "$t" "$ig"; fi
  done <<'U'
api_06 pr_2026_10_07_container_label_rise_dcc_tests folder_label_set_by_a_non_cascading_writer_evicts_inheriting_files 0
api_06 pr_2026_10_07_container_label_rise_dcc_tests filler_one 0
api_12 lg_integration_keys_tests t4_expired_key_is_refused 0
api_02 retrieval_quality_eval_tests tier_h_retrieval_quality_eval 0
api_02 retrieval_quality_eval_tests tier_h_retrieval_quality_eval_extra 0
api_02 pr_2026_10_28_revoc_devmode_bruteforce_tests r2_login_tier_redis_error_still_refuses_past_the_limit 0
api_16 throttle_counts_only_failed_auth_tests t12_api_key_downloads_while_the_audit_chain_is_locked_all_answer_200_and_every_row_is_written 0
api_16 throttle_counts_only_failed_auth_tests t8_the_1_dec_lab_shapes_from_one_address_get_no_429_and_wrong_passwords_are_still_limited 0
api_26 pr_2026_06_13_c7_vector_models_tests od01_same_model_id_replacement_with_a_dependent_collection 0
api_tli_1 pr_2026_09_24_mcp_governed_retrieval_load_tests governed_retrieval_is_never_throttled_under_sustained_horizontal_load 0
api_03 pr_2026_08_29_abac_label_zero_leak_byte_timing_tests labeled_deny_vs_absent_timing_indistinguishable 0
api_cluster_1 pr_2026_12_08_w1_off_is_main_tripwire_tests tripwire_one 0
api_cluster_1 pr_2026_12_08_w1_off_is_main_tripwire_tests tripwire_two 0
api_05 some_ignored_tests slow_ignored 1
U
}

build() {  # build <dir> <script> <sha> [env...]: run the row builder against the fake q; q.dump = its arguments (NUL-separated)
  local X=$1 F=$2 H=$3; shift 3
  mkdir -p "$X/rr" "$X/home" "$X/bin" "$X/work/backend" "$X/work/scripts"
  sed "s#set -u; cd /var/tmp/example-lane/rr#set -u; cd $X/rr#" "$F" > "$X/rr/fut.sh"
  grep -q "cd $X/rr" "$X/rr/fut.sh" || { echo "FIXTURE-ERROR could not retarget the rr cd in $F"; exit 9; }
  cat > "$X/rr/slotfx-q.sh" <<'Q'
P='^---- |FAILED|panicked|^error'
TL='env FXTL=1'
q(){ { printf 'TAG\0%s\0SHA\0%s\0P\0%s\0' "$1" "$2" "$P"; shift 2; printf 'STEP\0%s\0' "$@"; } > "$FXDIR/q.dump"; echo "fx DETACHED-LAUNCH rc=0"; }
Q
  echo 'l6_fold_wrap_q() { return 0; }' > "$X/ftx.sh"
  ( cd "$X" && env FXDIR="$X" L6_SLOT=fx L6_PPTAG=fxtag L6_FOLD_TX_SH="$X/ftx.sh" L6_APIFULL_STAMP="$X/stamp.log" L6_APIFULL_GAP_S=0 \
      L6_APIFULL_GAP_LOG="$X/gap.log" L6_CRIT_PRS="$X/crit.txt" L6_PR_HEADS="$X/heads.tsv" L6_SERIAL_TAIL_LIST="$X/none.txt" "$@" \
      bash "$X/rr/fut.sh" "$H" ) > "$X/build.out" 2>&1
}

execsteps() {  # execsteps <dir> <fold|prefold> [env...]: run the T:api-full* steps as q runs them (one shell, in order, cap-wrapped)
  local X=$1 K=$2; shift 2; local -a A; local i=0 s lbl cmd
  [ -s "$X/q.dump" ] || { echo "(no q.dump)" > "$X/run.out"; return; }
  universe "$K" > "$X/universe.tsv"
  printf '#!/bin/bash\nexec bash -c '"'"'python3 -I %s/nxstub.py run "$@"'"'"' nextest-lanes "$@"\n' "$HERE" > "$X/work/scripts/nextest-lanes.sh"
  printf '#!/bin/bash\nif [ "$1 $2" = "nextest list" ]; then shift 2; exec python3 -I %s/nxstub.py list "$@"; fi\necho "test result: ok. 1 passed; 0 failed"\n' "$HERE" > "$X/bin/cargo"
  chmod +x "$X/work/scripts/nextest-lanes.sh" "$X/bin/cargo"
  mapfile -d '' A < "$X/q.dump"
  { echo "cd $X/work/backend || exit 9"
    for s in "${A[@]:6}"; do [ "$s" = STEP ] && continue; lbl=${s%%|*}; cmd=${s#*|}; case "$lbl" in T:api-full*) ;; *) continue;; esac
      i=$((i+1)); printf '%s > %s/o.%d 2>&1; r=$?; echo "---- STEP %s"; cat %s/o.%d; echo "== rc=$r %s"\n' "$(bash $WRAP "$cmd")" "$X" $i "$lbl" "$X" $i "$lbl"
    done; } > "$X/run.sh"
  bash -n "$X/run.sh" || echo "RUNNER-SYNTAX-ERROR" >> "$X/run.out"
  ( env -u L6_CAP_HELPER HOME="$X/home" PATH="$X/bin:$PATH" FX_UNIVERSE="$X/universe.tsv" FX_REC="$X/rec.jsonl" "$@" bash "$X/run.sh" ) >> "$X/run.out" 2>&1
}

scenario() {  # scenario <name> <sha> <kind> <list file|-> [env...]
  local name=$1 H=$2 K=$3 L=$4; shift 4; local X=$ROOT/$name
  mkdir -p "$X"; local LF="$X/none.txt"; [ "$L" = - ] || LF=$L
  build "$X" "$FUT" "$H" L6_SERIAL_TAIL_LIST="$LF" "$@"
  execsteps "$X" "$K" "$@"
}

for sk in F:$SHA_F:fold T:$SHA_T:fold P:$SHA_P:prefold; do
  IFS=: read -r tag H K <<< "$sk"; B=$ROOT/$tag
  mkdir -p $B; mklist $B/list3.txt $N1 $N2 $N3; mklist $B/listnm.txt $N1 $N2 $N3 sample::tests::case_012
  { echo "# comments only"; echo; echo "   # indented comment"; } > $B/empty.txt
  { echo "# line 1"; echo; echo "api_02::bad name with spaces"; } > $B/bad.txt   # the bad line is line 3
  { echo "# line 1"; echo; printf 'sample::tests::case_009\tnot-a-sha\tx\ty\tz\n'; } > $B/badsha.txt
  scenario $tag-green   $H $K $B/list3.txt
  scenario $tag-parred  $H $K $B/list3.txt FX_PAR_RC=1
  FN=${N1#*::}; [ $K = prefold ] && FN=${FN#*::}   # the failing test's name as nextest shows it at this sha
  scenario $tag-tailred $H $K $B/list3.txt FX_FAIL_NAMES=$FN
  scenario $tag-tailzero $H $K $B/list3.txt FX_TAIL_ZERO=1
  scenario $tag-nomatch $H $K $B/listnm.txt
  scenario $tag-skew    $H $K $B/list3.txt FX_COUNT_SKEW=1
  scenario $tag-empty   $H $K $B/empty.txt
  scenario $tag-missing $H $K $ROOT/does-not-exist.txt
  scenario $tag-bad     $H $K $B/bad.txt
  scenario $tag-badsha  $H $K $B/badsha.txt
  scenario $tag-skipapi $H $K $B/list3.txt L6_PP_SKIP_API=1
  [ $K = fold ] && scenario $tag-real $H $K $STAGED_LIST
  # the base file's own q() arguments, for the byte-for-byte cases
  build $ROOT/$tag-base "$BASE" $H; build $ROOT/$tag-baseskip "$BASE" $H L6_PP_SKIP_API=1
done
python3 -I $HERE/fxcheck.py "$ROOT" "$SHA_F" "$SHA_T" "$SHA_P" "$N1" "$N2" "$N3"
