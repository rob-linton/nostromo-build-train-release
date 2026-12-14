#!/bin/bash
# precut-grade.sh <cut-sha40> <release-tag> (installs as rr/lintcut/precut-grade.sh). L6 12 Dec (Captain #3/#4 via optimiser:
# GATES34). The cut checklist's gate step: the gates that no longer run per PR must be GREEN at the cut sha itself, and zero-leak
# stays mandatory for a release.
# L6 12 Dec (precutstruct: the observer's shape, XO order): the grade is STRUCTURAL. It grades EVERY tag of the one pre-cut list,
# rr/lintcut/precut-tags.sh (precut_tags <rel>), which precut-rows-template.sh launches through its dispatch. One grade case per kind:
#   whole     (crall, crapi<rel>): the row log + (crapi*) its cut33pp outputs, graded against scripts/ci-baselines/*-failing.tsv with
#             scripts/ci-test-baseline-grade.py, both read from the cut sha; nextest "FAIL [..]" lines are graded in cargo form;
#             0 "test result:" lines = NO DATA (refused). Then the zero-leak check over both: every "Running ...zero?leak..." binary's
#             next "test result:" line must say "0 failed"; no zero-leak binary at all = ZERO-LEAK MISSING (refused: mandatory)
#   g34db     (crg34): every G34_DB gate (gates34-sched.sh g34_grade, with its vector NOT-RUN rule)
#   g34nd     (crg34c): every G34_ND gate (g34_grade)
#   variants  (gatedcrcutv): g34_vgrade
#   steps     (crfi, crlintc, crlintct): at least one "== rc=N T:" step, every step rc 0, no step that ran 0 tests (its "test
#             result:" lines sum to 0 passed + failed, or its FEIT-SUMMARY says pass=0 fail=0); a clippy step with warnings only is rc 0;
#             chatfull (15 Dec): an ended row missing a gates34-sched.sh g34_required_steps label (every *chat row: T:chat-llm-budget-
#             and-language and T:chat-tests) is RED "<tag> <label> MISSING-STEP"
#   anchors   (cranch, check-anchors; Captain 12 Dec 09:06:40Z): GREEN = every "GATEEV-VERDICT script=Documentation/verification/
#             check-anchors.py" line rc=0 src=repo, a GATEEV-STRICT line and every one sbad=0, every "GATEEV-BAD FAILED : N" N=0 (at
#             least one), the step line "== rc=0 T:check-anchors.py", and "verification doc anchors: N citation(s)" with N>0 (no such
#             line, or N=0 = NOT-RUN, refused). The verdict's bad= count is NOT used: gaterow counts the script's two informational
#             GATEEV-BAD lines (grandfathered ambiguous paths, "FAILED : 0"), so a real green run reads bad=2 (l3va16247-79cfd6a3).
# Every tag first: no row log = MISSING (refused); no DETACHED-END = NOT-ENDED (refused, and a red already final in it still counts).
# Host paths (checked 12 Dec 08:4xZ): row logs ~/review_lane/detached/<tag>-<sha8>-<slot>.log; a cut33pp row's step outputs
# ~/review_lane/raw/<tag>/<sha8>-<step>.out. Read-only through bh.sh. Test hooks: PRECUT_HOST_ROOT=<dir> (that layout under a local
# dir), PRECUT_LOG_DIR=<dir> (flat: <dir>/<tag>-<sha8>-*.log, <dir>/<tag>/<sha8>-*.out), PRECUT_TAGS_DEF, SCHED_G34_DEF.
# L6 12 Dec (v2.1): every precut-tags.sh precut_required_gates gate must be in gates34-sched.sh G34_DB (db) / G34_ND (nd), so the
#   crg34/crg34c rows launch it and g34_grade grades it (with its run proof: no proof = NOT-RUN); one that is not there is
#   "REQUIRED-GATE <gate> not launched", a refusal. --list-tags also prints "GRADES-GATE <gate>" for each gate the g34 arms grade.
# L6 12 Dec (zlfloor v3): the zero-leak check is now rr/lintcut/zl-floor.py (see the block above the verdict): per binary, a
#   zero-leak or listed security binary that RAN 0 TESTS is red (crapi5d7e hinf: 2 inference-engine zero-leak files ran 0).
# precut-grade.sh --list-tags <rel>: print "GRADES <tag>" from inside the grade case that grades it (NOGRADE <tag> = no case); reads
# nothing (test-precutstruct.sh compares it with what the template launches).
# Prints one PRECUT-GRADE line per item, then ONE verdict line:
#   CUT-OK <rel> <sha8>: every tag GREEN (<n> tags), zero-leak GREEN (<n> binaries)                  exit 0
#   CUT-REFUSED <rel> <sha8>: <items, zero-leak first> [(not ended: <tags>)]                          exit 1  (a red, MISSING, NO DATA)
#   CUT-REFUSED <rel> <sha8>: not ended: <tags>                                                       exit 3  (nothing red yet; ask again)
# A refused cut is not cut: the reds are fixed forward (or the cut moves to a green sha). Nothing here weakens any other check:
# it only adds refusals. In plain English: do not cut a release while any of these checks is failing, missing or still running.
set -u; LIST=
if [ "${1:-}" = --list-tags ]; then LIST=1; REL=${2:?release tag}; S=0000000000000000000000000000000000000000
else S=${1:?cut sha40}; REL=${2:?release tag}; fi
[[ "$S" =~ ^[0-9a-f]{40}$ ]] || { echo NEED-FULL-SHA; exit 2; }
[[ "$REL" =~ ^[a-z0-9]+$ ]] || { echo "PRECUT-ERROR release tag '$REL' is not [a-z0-9]+"; exit 2; }
s8=${S:0:8}; H=${L6_SCHED_HOST:-worker_b}; C=/home/reviewer/src/sample_project6; O=$(mktemp -d); trap 'rm -rf "$O"' EXIT
. "${PRECUT_TAGS_DEF:-/var/tmp/example-lane/rr/lintcut/precut-tags.sh}"
. "${SCHED_G34_DEF:-/var/tmp/example-lane/rr/lintcut/gates34-sched.sh}"
fetch() {  # fetch <tag> <outfile>: the row log(s) detached/<tag>-<sha8>-*.log, read-only
  if [ -n "${PRECUT_LOG_DIR:-}" ]; then cat "$PRECUT_LOG_DIR"/$1-$s8-*.log > $2 2>/dev/null
  elif [ -n "${PRECUT_HOST_ROOT:-}" ]; then cat "$PRECUT_HOST_ROOT"/detached/$1-$s8-*.log > $2 2>/dev/null
  else bash /var/tmp/lane-fleet/bh.sh $H run "cat ~/review_lane/detached/$1-$s8-*.log 2>/dev/null" < /dev/null > $2 2>/dev/null || : > $2; fi; }   # < /dev/null: ssh reads stdin and would eat the grade loop
fetchout() {  # fetchout <pptag> <outfile>: a cut33pp row's step outputs raw/<pptag>/<sha8>-*.out, read-only
  if [ -n "${PRECUT_LOG_DIR:-}" ]; then cat "$PRECUT_LOG_DIR"/$1/$s8-*.out > $2 2>/dev/null
  elif [ -n "${PRECUT_HOST_ROOT:-}" ]; then cat "$PRECUT_HOST_ROOT"/raw/$1/$s8-*.out > $2 2>/dev/null
  else bash /var/tmp/lane-fleet/bh.sh $H run "cat ~/review_lane/raw/$1/$s8-*.out 2>/dev/null" < /dev/null > $2 2>/dev/null || : > $2; fi; }   # < /dev/null: ssh reads stdin and would eat the grade loop
fetchgl() {  # fetchgl <tag> <outfile>: the row's full gate logs raw/gate-logs/<tag>-<sha8>-*.log, read-only (zlfloor v3.1)
  if [ -n "${PRECUT_LOG_DIR:-}" ]; then cat "$PRECUT_LOG_DIR"/gate-logs/$1-$s8-*.log > $2 2>/dev/null
  elif [ -n "${PRECUT_HOST_ROOT:-}" ]; then cat "$PRECUT_HOST_ROOT"/raw/gate-logs/$1-$s8-*.log > $2 2>/dev/null
  else bash /var/tmp/lane-fleet/bh.sh $H run "cat ~/review_lane/raw/gate-logs/$1-$s8-*.log 2>/dev/null" < /dev/null > $2 2>/dev/null || : > $2; fi; }
nx2cargo() {  # nx2cargo <log>: each nextest "FAIL [ 1.0s] (i/n) <crate>::<bin> <test>" line once, in cargo form (as sched-wholesuite-grade.sh)
  awk 'match($0, /^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) +\[ *[0-9.]+s\] +(\([0-9]+\/[0-9]+\) +)?/) { r = substr($0, RLENGTH + 1); n = split(r, a, / +/)
    if (n < 2) next; b = a[1]; t = a[2]; if (b ~ /::/) { sub(/^[^:]*::/, "", b); sub(/^(bin|test|bench|example)\//, "", b) } else gsub(/-/, "_", b)
    if (s[b " " t]++) next; print "     Running nextest " a[1] " (nextest/deps/" b "-0000000000000000)"; print "test " t " ... FAILED" }' "$1"; }
RED=(); NOTEND=(); GREEN=(); ZL=(); WHOLE=(); : > $O/z.log
ended() { grep -q '^DETACHED-END ' "$O/$1.log"; }
prelude() {  # prelude <tag>: fetch; no log = MISSING (refused, return 1); no DETACHED-END = NOT-ENDED (grading goes on: final reds count)
  fetch "$1" "$O/$1.log"
  if [ ! -s "$O/$1.log" ]; then echo "PRECUT-GRADE $1-$s8 MISSING (no row log detached/$1-$s8-*.log)"; RED+=("$1 MISSING"); return 1; fi
  ended "$1" || { echo "PRECUT-GRADE $1-$s8 NOT-ENDED (no DETACHED-END yet)"; NOTEND+=("$1"); }; return 0; }
BL=0; baseline() {  # once: the baseline grader and lists AT THE CUT SHA; an unreadable grader is a refusal, never a pass
  [ $BL = 1 ] && return 0; BL=1
  git -C $C show $S:scripts/ci-test-baseline-grade.py > $O/grade.py 2>/dev/null
  for b in sample_project-api sample_storage-api; do git -C $C show $S:scripts/ci-baselines/$b-failing.tsv > $O/$b.tsv 2>/dev/null; done
  cat $O/sample_project-api.tsv <(grep -v '^#' $O/sample_storage-api.tsv) > $O/all.tsv; }
grade_whole() { local t=$1 lg=$O/$1.log n g
  case "$t" in crapi*) fetchout "$t" $O/$t.out; cat $O/$t.out >> $lg;; esac
  nx2cargo $lg > $O/$t.nx; cat $O/$t.nx >> $lg; cat $lg >> $O/z.log; WHOLE+=("$t")
  n=$(grep -c 'test result:' $lg)
  if [ "$n" = 0 ]; then ended "$t" && { echo "PRECUT-GRADE WHOLE $t-$s8 NO DATA (0 test result lines)"; RED+=("$t NO-DATA"); }; return; fi
  ended "$t" || return 0   # a running suite is graded when it ends (NOT-ENDED already refuses)
  baseline; if ! grep -q 'def grade' $O/grade.py 2>/dev/null; then echo "PRECUT-GRADE WHOLE $t-$s8 COULD-NOT-LOOK (no ci-test-baseline-grade.py at $s8)"; RED+=("$t BASELINE-UNREADABLE"); return; fi
  python3 -I $O/grade.py --log $lg --baseline $O/all.tsv > $O/$t.grade 2>&1; g=$?
  echo "PRECUT-GRADE WHOLE $t-$s8 rc=$g binaries=$n :: $(tail -n 1 $O/$t.grade)"
  if [ $g = 0 ]; then GREEN+=("$t"); else RED+=("$t BASELINE rc=$g"); grep 'NEW FAILURE' $O/$t.grade | head -n 10 | sed "s/^ */PRECUT-GRADE   $t /"; fi; }
grade_g34() {  # grade_g34 <tag> <db|nd>: the gates of that row
  local t=$1 l v g r=0 any=0
  while read -r l; do echo "PRECUT-GRADE $l"; set -- $l; g=$3; v=$5; any=1
    case "$v" in GREEN) ;; PENDING) r=1;; *) r=1; RED+=("$g $v at $t");; esac
  done < <(if [ "$2" = db ]; then G34_ALL="$G34_DB" g34_grade $O/$t.log /dev/null $t $s8; else G34_ALL="$G34_ND" g34_grade /dev/null $O/$t.log $t $s8; fi)
  [ $any = 1 ] || { echo "PRECUT-GRADE $t-$s8 NO-GATES (empty gate list)"; RED+=("$t NO-GATES"); return; }
  [ $r = 0 ] && ended "$t" && GREEN+=("$t"); return 0; }
grade_variants() { local t=$1 vl; vl=$(g34_vgrade $O/$t.log $t $s8); echo "PRECUT-GRADE $vl"
  # L6 14 Dec (ONE SERVER PRODUCT keep list): the observer's CLUSTER-KEEP-UNLISTED-FAIL lines, informational (never in RED)
  declare -F g34_vkeepnotes >/dev/null && g34_vkeepnotes $O/$t.log | sed 's/^/PRECUT-GRADE /'; set -- $vl
  case "$4" in GREEN) GREEN+=("$t");; PENDING) ;; *) RED+=("$t $4");; esac; }
grade_steps() {  # every "== rc=N T:<label>" closes a step; its section is the lines since the previous step line
  local t=$1 lb rc z n=0 bad=0
  while read -r lb rc z; do n=$((n + 1))
    if [ "$rc" != 0 ]; then echo "PRECUT-GRADE STEP $t-$s8 $lb RED (rc=$rc)"; RED+=("$t $lb rc=$rc"); bad=1
    elif [ "$z" = 1 ]; then echo "PRECUT-GRADE STEP $t-$s8 $lb RAN-0-TESTS (no data)"; RED+=("$t $lb RAN-0-TESTS"); bad=1; fi
  done < <(g34_stepscan $O/$t.log)   # zlfloor v3.1: the shared scan (gates34-sched.sh; + flutter "+N:" counts)
  if [ $n = 0 ]; then ended "$t" && { echo "PRECUT-GRADE STEPS $t-$s8 MISSING (row ended, no step line)"; RED+=("$t NO-STEP"); }; return; fi
  # L6 15 Dec (chatfull): an ENDED row without a required step label (gates34-sched.sh g34_required_steps: every *chat row needs
  # T:chat-llm-budget-and-language and T:chat-tests) is red, never GREEN; while it runs, NOT-ENDED already refuses the cut.
  # A gates34-sched.sh without g34_missing_steps (installed apart from this file) cannot look: red, never a quiet pass.
  if ended "$t" && ! declare -F g34_missing_steps >/dev/null; then echo "PRECUT-GRADE STEP $t-$s8 REQUIRED-STEPS COULD-NOT-LOOK (gates34-sched.sh has no g34_missing_steps)"; RED+=("$t REQUIRED-STEPS COULD-NOT-LOOK"); bad=1
  elif ended "$t"; then while read -r lb; do [ -n "$lb" ] || continue; echo "PRECUT-GRADE STEP $t-$s8 $lb MISSING-STEP"; RED+=("$t $lb MISSING-STEP"); bad=1
    done < <(g34_missing_steps "$t" "$(g34_stepscan $O/$t.log)"); fi
  [ $bad = 0 ] && ended "$t" && { echo "PRECUT-GRADE STEPS $t-$s8 GREEN ($n steps)"; GREEN+=("$t"); }; return 0; }
grade_buildcheck() {  # zlfloor v3.1 (XO buildcheck items): L4's CI security row, graded by its BUILDCHECK-VERDICT lines (gates34-sched.sh g34_buildcheck):
  # every failing step is its own refusal item; the BUILDCHECK-REPORT counts are printed and never gate. No log was already MISSING (prelude).
  local t=$1 l v
  while read -r l; do echo "PRECUT-GRADE $l"
    case "$l" in "GRADE BUILDCHECK "*) set -- $l; v=$4;; "BUILDCHECK-RED "*) RED+=("buildcheck ${l#BUILDCHECK-RED * }");; esac
  done < <(g34_buildcheck $O/$t.log $t $s8 1)
  [ "$v" = GREEN ] && GREEN+=("$t"); [ "$v" = MISSING ] && RED+=("$t MISSING"); return 0; }
grade_anchors() { local t=$1 lg=$O/$1.log g=Documentation/verification/check-anchors.py vs ss fl nc v why=
  vs=$(grep -aF "GATEEV-VERDICT script=$g " $lg); ss=$(grep -aF "GATEEV-STRICT script=$g " $lg)
  if [ -z "$vs" ]; then ended "$t" && { echo "PRECUT-GRADE ANCHORS $t-$s8 MISSING (row ended, no GATEEV line)"; RED+=("$t check-anchors MISSING"); }; return 0; fi
  nc=$(grep -aoE 'verification doc anchors: [0-9]+ citation' $lg | tail -n 1 | grep -oE '[0-9]+')
  if [ -z "$nc" ] || [ "$nc" = 0 ]; then echo "PRECUT-GRADE ANCHORS $t-$s8 NOT-RUN (want \"verification doc anchors: N citation(s)\", N>0; got ${nc:-no such line})"; RED+=("$t check-anchors NOT-RUN"); return 0; fi
  while read -r v; do [[ "$v" =~ rc=0\ src=repo( |$) ]] || why="${why:+$why, }verdict '${v:0:120}'"; done <<< "$vs"
  if [ -z "$ss" ]; then why="${why:+$why, }no GATEEV-STRICT line"; else while read -r v; do [[ "$v" =~ sbad=0$ ]] || why="${why:+$why, }strict '${v:0:80}'"; done <<< "$ss"; fi
  fl=$(grep -aE '^GATEEV-BAD +FAILED +: *[0-9]+' $lg | grep -oE '[0-9]+ *$' | tr -d ' ' | sort -u | paste -sd,)
  [ "$fl" = 0 ] || why="${why:+$why, }FAILED count ${fl:-missing}"
  grep -aqE '^== rc=0 T:check-anchors\.py( |\+|$)' $lg || why="${why:+$why, }step $(grep -aE '^== rc=[0-9]+ T:check-anchors' $lg | tail -n 1 | cut -c1-60)"
  [[ "$why" == *"step " ]] && why="${why}line missing"
  if [ -n "$why" ]; then echo "PRECUT-GRADE ANCHORS $t-$s8 RED ($why)"; RED+=("$t check-anchors RED"); return 0; fi
  ended "$t" && { echo "PRECUT-GRADE ANCHORS $t-$s8 GREEN ($nc citations, FAILED 0)"; GREEN+=("$t"); }; return 0; }
grade_tag() {  # grade_tag <tag> <kind>: THE grade dispatch (--list-tags prints from inside the case that grades the tag)
  case "$2" in
    whole)    [ -n "$LIST" ] && { echo "GRADES $1"; return; }; prelude "$1" && grade_whole "$1";;
    g34db)    [ -n "$LIST" ] && { echo "GRADES $1"; printf 'GRADES-GATE %s\n' $G34_DB; return; }; prelude "$1" && grade_g34 "$1" db;;
    g34nd)    [ -n "$LIST" ] && { echo "GRADES $1"; printf 'GRADES-GATE %s\n' $G34_ND; return; }; prelude "$1" && grade_g34 "$1" nd;;
    variants) [ -n "$LIST" ] && { echo "GRADES $1"; return; }; prelude "$1" && grade_variants "$1";;
    steps)    [ -n "$LIST" ] && { echo "GRADES $1"; return; }; prelude "$1" && { if g34_is_buildcheck "$1"; then grade_buildcheck "$1"; else grade_steps "$1"; fi; };;
    anchors)  [ -n "$LIST" ] && { echo "GRADES $1"; return; }; prelude "$1" && grade_anchors "$1";;
    *)        [ -n "$LIST" ] && { echo "NOGRADE $1"; return; }; echo "PRECUT-GRADE $1-$s8 NO-GRADE-CASE (kind '$2')"; RED+=("$1 NO-GRADE-CASE");;
  esac; }
NT=0; while read -r t k; do NT=$((NT + 1)); grade_tag "$t" "$k"; done < <(precut_tags "$REL")
[ -n "$LIST" ] && exit 0
# v2.1: the required gates must be in the gate rows (launched and graded there)
while read -r g k; do [ -n "$g" ] || continue; case "$k" in db) gl=$G34_DB;; nd) gl=$G34_ND;; *) gl=;; esac
  case " $gl " in *" $g "*) ;; *) echo "PRECUT-GRADE REQUIRED-GATE $g NOT LAUNCHED (not in gates34-sched.sh G34_${k^^})"; RED+=("REQUIRED-GATE $g not launched");; esac
done < <(declare -F precut_required_gates >/dev/null && precut_required_gates || echo "precut_required_gates-missing x")
# zero-leak + the per-binary floor (zlfloor v3; observer MUST-FIX): rr/lintcut/zl-floor.py over the ENDED whole-suite logs, its lists
# (vector-suite manifest, governance battery, zero-leak and hold/label test files) read AT THE CUT SHA. A zero-leak binary that failed
# or RAN 0 TESTS, and a listed security binary that ran 0 tests, refuse the cut (zero-leak first); passing zero-leak binaries in the
# nextest output now count too. No zero-leak binary at all in ended suites = ZERO-LEAK MISSING. A floor that could not look refuses.
# v3.1 (observer ruling 1c): + the full gate logs (raw/gate-logs/<tag>-<sha8>-*.log) of every ENDED row at the cut sha (the whole
# suites' own check-tests-lane log, the crg34/crg34c gates34 rows, ...): a row log keeps only a tail of a gaterow step. They only
# resolve what the row logs left uncovered; a listed binary that ran in no graded log is NOT-COVERED and refuses the cut.
zn=0; FL=(); for w in "${WHOLE[@]}"; do case " ${NOTEND[*]} " in *" $w "*) ;; *) FL+=(--log "$w=$O/$w.log");; esac; done
if [ ${#FL[@]} -gt 0 ]; then
  for t in $(precut_tags "$REL" | awk '{print $1}'); do [ -s "$O/$t.log" ] && ended "$t" || continue
    fetchgl "$t" "$O/$t.gl"; [ -s "$O/$t.gl" ] && FL+=(--gatelog "$t=$O/$t.gl")
    # the row log itself too, for the RESULT lines a step prints (the sample_storage-api[test-hooks] variant, ci-isolated-test-runner)
    case " ${WHOLE[*]} " in *" $t "*) ;; *) FL+=(--gatelog "$t-row=$O/$t.log");; esac
    # a cut-ready row's cargo sections too (crks runs the keyservice sign/store/verify binaries); not the variants row (nextest
    # whole-crate runs of a few targets would read every other listed target of that crate as absent = ran 0)
    case " $(cutready_tags cr | tr '\n' ' ') " in *" $t "*) FL+=(--log "$t-row=$O/$t.log");; esac; done
  python3 -I "${ZL_FLOOR:-/var/tmp/example-lane/rr/lintcut/zl-floor.py}" --git $C --sha $S "${FL[@]}" > $O/floor.out 2>&1; fr=$?
  [ -s $O/floor.out ] || echo "FLOOR-ERROR no output (rc=$fr)" > $O/floor.out
  sed 's/^/PRECUT-GRADE /' $O/floor.out
  [ $fr = 0 ] || RED+=("FLOOR COULD-NOT-LOOK rc=$fr")
  while read -r k b v _; do case "$k $v" in
    "ZERO-LEAK GREEN") zn=$((zn + 1));;
    "ZERO-LEAK RED"|"ZERO-LEAK RAN-0-TESTS") zn=$((zn + 1)); ZL+=("ZERO-LEAK $b $v");;
    "FLOOR RAN-0-TESTS"|"FLOOR RED") RED+=("FLOOR $b $v");;
    # NOT-COVERED is a verdict only when no row is NOT-ENDED (a running row may still cover it; NOT-ENDED refuses the cut anyway)
    "ZERO-LEAK NOT-COVERED") [ ${#NOTEND[@]} = 0 ] && ZL+=("ZERO-LEAK $b $v");;
    "FLOOR NOT-COVERED") [ ${#NOTEND[@]} = 0 ] && RED+=("FLOOR $b $v");; esac; done < $O/floor.out
fi
if [ $zn = 0 ]; then
  wn=0; for w in "${WHOLE[@]}"; do case " ${NOTEND[*]} " in *" $w "*) wn=1;; esac; done
  if [ $wn = 0 ]; then echo "PRECUT-GRADE ZERO-LEAK MISSING (no zero-leak binary in the whole-suite logs)"; ZL=("ZERO-LEAK MISSING" "${ZL[@]}"); fi; fi   # v3.1: the headline, before any per-binary NOT-COVERED
# CUT-OK only when every listed tag was graded GREEN; anything else is refused
for t in $(precut_tags "$REL" | awk '{print $1}'); do case " ${GREEN[*]} " in *" $t "*) ;; *)
  case " ${NOTEND[*]} ${RED[*]} " in *" $t "*) ;; *) echo "PRECUT-GRADE $t-$s8 NOT-GRADED (no GREEN and no other verdict)"; RED+=("$t NOT-GRADED");; esac;; esac; done
items=$(printf '%s\n' "${ZL[@]}" "${RED[@]}" | grep -v '^$' | paste -sd';' | sed 's/;/; /g'); ne=$(printf '%s\n' "${NOTEND[@]}" | grep -v '^$' | paste -sd' ')
if [ -n "$items" ]; then echo "CUT-REFUSED $REL $s8: $items${ne:+ (not ended: $ne)}"; exit 1; fi
if [ -n "$ne" ]; then echo "CUT-REFUSED $REL $s8: not ended: $ne"; exit 3; fi
echo "CUT-OK $REL $s8: every tag GREEN ($NT tags: $(printf '%s ' "${GREEN[@]}" | sed 's/ $//')), zero-leak GREEN ($zn binaries)"; exit 0
