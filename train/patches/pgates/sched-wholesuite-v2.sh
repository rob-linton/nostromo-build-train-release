#!/bin/bash
# v2 STAGED (L6 12 Dec 07:1xZ): v1 (de6f2a00, live on the 00/12 UTC timer) + the lint rows (LINT AT CUT below). v1 header follows.
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34): + the scheduled GATES34 rows (rr/lintcut/gates34-sched.sh holds the gate list and the row form):
#   crschedgi + crschedgic at integration/ExampleOrg-agents' tip, beside the int lint, once per int sha (state/last-g34-int.sha),
#     with the SAME whole suite as main (crschedi = check-tests-lane.sh +--all, crapischedi = cut33pp; Captain via XO: "make sure
#     everything applies to both branches") and the feature variants (gatedcrschedvi: every gated-rows.tsv row)
#   crschedg  + crschedgc  at main's tip, below the main skip, like crsched, + the feature variants (gatedcrschedv)
#   (PARALLEL GATES, 14 Dec: one row per gate instead, crschedgig<k> at int, crschedgg<k> at main: see g34_waverows below)
# Each fired sha goes to state/fired-<main|int>.sha for the grade tick (sched-grade-tick.sh: owner lines within one tick).
# The tags begin cr: headgate, rule2 and overbudget pass them as PR-less rows; no tests-lane token, so CAPTAIN-NO-WHOLECRATE
# is not involved. In plain English: the slow checks that left the pull-request rows run here twice a day on each branch.
# STAGED (L6 12 Dec, observer item 1a via XO): twice-daily whole-suite row at main's tip, graded against the baseline,
# the train's stand-in for ci.yml's scheduled run (cron '0 0,12 * * *'; heavy lanes iceberg/sample_storage-api/sample_project-api).
# NOT PLACED. Runs only with L6_SCHED_GO=<the Captain's YES stamp>; nothing runs before the Captain answers.
# Form = the 2538 pre-cut full run (XO 11 Dec 08:4xZ): crall (scripts/check-tests-lane.sh --all, gaterow, tests-lane kind;
# the CAPTAIN-NO-WHOLECRATE filter keeps +--all only for cr* tags, so the tag is crsched) + crapisched (queue-X-cut33pp.sh:
# the whole sample_project-api suite with ci.yml:803's FEATURES via nextest-lanes, per-binary counts).
# Skip rule as ci.yml: if main's tip is the sha the last graded-green run already passed, launch nothing.
# L6 12 Dec (zlfloor v3.1; observer condition via XO 10:2xZ item 4): + the cut-ready non-backend rows (rr/cutready-nonbackend.sh,
# the groups in rr/lintcut/precut-tags.sh CUTREADY_GROUPS) at both tips: tags crsched<group> at main (below the main skip, like
# crsched), crschedi<group> at int (with the int gates, once per int sha). sched-wholesuite-grade.sh grades them: red, missing or a
# step that ran 0 tests is a red. XO final scope (d): + L4's CI security jobs row (gates34-sched.sh buildcheck_launch: crschedsec at
# main, crschedisec at int; no steps file = nothing launched, graded MISSING). (e): L4's coverage inventory generator
# (pinned copy rr/lintcut/check-coverage-inventory.py, sha dfa3dc4a619573ff since 13 Dec (gaps 5+7, evidence sort; was 6a8d4d68), run as-is) once per main fire, in the background: --baseline
# state/coverage-baseline.tsv, results state/coverage-<sha8>.{tsv,out,rc}; sched-wholesuite-grade.sh reads the rc (1 = a NEW
# NOWHERE row = RED; 2 = could not look = RED).
# Grade after both DETACHED-ENDs: /var/tmp/example-lane/rr/lintcut/sched-wholesuite-grade.sh <sha40> (ci-test-baseline-grade.py, both baselines).
# Optimiser spec 13 Dec 2026 (observer YES), staged by L6: (1) main's API suite (crapisched) asks rr/lintcut/api-one.sh before its pick
# (scheduled API suites one at a time; int's crapischedi asks in gates34-sched.sh g34_whole after its main twin ENDS, so it follows
# main's). (2) THE FIRE IN WAVES: every other row of the fire, at both tips, is queued with g34_wave_add and launched by g34_wave_go
# (gates34-sched.sh) in waves of at most G34_WAVE_SIZE rows (8) every G34_WAVE_INTERVAL_S (600), longest first; the int-only fire
# launches its waves before the main skip. crschedi/crapischedi (g34_whole, the twin rule) and the two CodeQL upload units are
# unchanged. In plain English: the API runs take turns and the other forty rows start a few at a time, the long ones first.
set -u; [ -n "${L6_SCHED_GO:-}" ] || { echo "SCHED-NOGO: staged only, needs the Captain's YES (L6_SCHED_GO)"; exit 3; }
C=/home/reviewer/src/sample_project6; ST=/var/tmp/example-lane/rr/lintcut/state/last-green-wholesuite.sha; cd /var/tmp/example-lane/rr
S=$(git -C $C ls-remote origin refs/heads/main | cut -f1); [[ "$S" =~ ^[0-9a-f]{40}$ ]] || { echo "SCHED-ERROR no main tip"; exit 2; }
git -C $C cat-file -e "$S^{commit}" 2>/dev/null || timeout 120 git -C $C fetch -q origin "$S"; git -C $C cat-file -e "$S^{commit}" || { echo "SCHED-ERROR $S not a commit"; exit 2; }
# L6 12 Dec (XO minute 12:2xZ, disk; gates34-sched.sh g34_whole): when main fires, int's whole-suite rows run after main's, in main's
# slots. pickrun below writes the slot it got (or NO-PICK) to state/twin/<tag>-<sha8>.slot for them; a stale one is removed first.
MF=1; [ "$(cat $ST 2>/dev/null)" = "$S" ] && MF=0; TW=${G34_TWIN_DIR:=/var/tmp/example-lane/rr/lintcut/state/twin}
# L6 13 Dec (XO minute 22:2xZ, the Captain's "re-test only what changed"): DOCS-ONLY MAIN SKIP. state/docs-skip-base.sha names a
# main sha that a full pre-cut run graded (R41: 59190fb6). When main's tip descends from it and EVERY path changed since is docs
# (under docs/ or Documentation/, or ending .md; renames split into both paths), the main half is skipped and logged
# "MAIN SKIPPED: docs-only since graded <sha8> (R41 pre-cut)". Any other path, an unreadable diff or a base that is not an ancestor
# means main runs in full. The int half above and below is unaffected. In plain English: a tip that only changed documents is not
# re-tested in full when the tested sha just before it was.
DSB=$(head -c 40 ${SCHED_DOCSKIP_BASE_FILE:-/var/tmp/example-lane/rr/lintcut/state/docs-skip-base.sha} 2>/dev/null)
if [ $MF = 1 ] && [[ "$DSB" =~ ^[0-9a-f]{40}$ ]] && git -C $C cat-file -e "$DSB^{commit}" 2>/dev/null && git -C $C merge-base --is-ancestor "$DSB" "$S" 2>/dev/null \
   && DSF=$(git -C $C diff --no-renames --name-only "$DSB" "$S" 2>/dev/null); then
  DSN=$(printf '%s\n' "$DSF" | awk 'NF && !/^(docs|Documentation)\// && !/\.md$/' | wc -l); DSD=$(printf '%s\n' "$DSF" | awk 'NF' | wc -l)
  if [ "$DSN" = 0 ]; then MF=0; echo "MAIN SKIPPED: docs-only since graded ${DSB:0:8} (R41 pre-cut): main ${S:0:12}, $DSD docs path(s)"
    echo "$(date -u +%FT%TZ) L6 MAIN SKIPPED: docs-only since graded ${DSB:0:8} (R41 pre-cut): main ${S:0:8}, $DSD docs path(s) (XO minute 22:2xZ 12 Dec)" >> CHANGES
  else echo "SCHED-DOCSKIP-NO main ${S:0:12}: $DSN non-docs path(s) since ${DSB:0:8}, e.g. $(printf '%s\n' "$DSF" | awk 'NF && !/^(docs|Documentation)\// && !/\.md$/' | head -n 3 | tr '\n' ' ')"; fi
fi
[ $MF = 1 ] && { mkdir -p $TW; rm -f $TW/crsched-${S:0:8}.slot $TW/crapisched-${S:0:8}.slot; }
# LINT AT CUT (Captain 12 Dec 07:11Z "option 1"; LINT-AT-CUT-ORDER.md step 3; observer YES before install): whole-workspace clippy
# + every gated-rows.tsv feature set + tools/* (sched-lint.sh, steps from gen-lint-steps.py at the sha) at int's tip (crlinti/crlintit)
# and main's tip (crlint/crlintt) on every fire. A red is fixed forward by one PR the same day. The int lint sits above the main
# skip so it runs when only int moved; the skip waits for it (a oneshot unit kills leftover children when its main process exits).
. /var/tmp/example-lane/rr/lintcut/gates34-sched.sh   # (waves) sourced before the first queued row; definitions only
. /var/tmp/example-lane/rr/lintcut/precut-tags.sh   # zlfloor v3.1: CUTREADY_GROUPS
lint_sched() { bash /var/tmp/example-lane/rr/lintcut/sched-lint.sh $1 $2 2>&1 | grep -E "LINT-|DETACHED-LAUNCH|ERROR|SKIP" | cut -c1-200; }   # (waves) one item = 2 rows
IT=$(git -C $C ls-remote origin refs/heads/integration/ExampleOrg-agents | cut -f1); LI=/var/tmp/example-lane/rr/lintcut/state/last-lint-int.sha
if [[ "$IT" =~ ^[0-9a-f]{40}$ ]] && [ "$(cat $LI 2>/dev/null)" != "$IT" ]; then echo $IT > $LI
  g34_wave_add 2 crlinti lint_sched $IT crlinti
else echo "SCHED-LINT-INT-SKIP int ${IT:0:12} already linted or unreadable"; fi
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34): the gates at int's tip, once per int sha (own skip file; the main skip below does not stop it).
# (waves) cutready-nonbackend.sh pins each row to the first FREE i2 letter it reads; one-group calls started in the same wave would all
# read the same letter, so they take turns on a local lock (fd 7, closed for the launcher's children so no detached row keeps it;
# 600 s at most, then it goes on) and each call reads the letters after the previous row took one.
cutready_sched() {  # cutready_sched <prefix> <sha40> [<groups>]: the cut-ready rows at that sha (default all CUTREADY_GROUPS), in the background of the caller (it waits)
  ( exec 7>>"${CUTREADY_SCHED_LOCK:-/var/tmp/example-lane/rr/lintcut/state/cutready-sched.lock}"; flock -w 600 7 || echo "CUTREADY-LOCK-WAIT $1 [${3:-all}]: 600 s, going on"
    CUTREADY_PFX=$1 CUTREADY_GROUPS="${3:-$CUTREADY_GROUPS}" bash /var/tmp/example-lane/rr/cutready-nonbackend.sh $2 7>&- 2>&1 | cut -c1-200; exec 7>&-
    echo "$(date -u +%FT%TZ) L6 cut-ready rows $1 [${3:-all}] at ${2:0:8} (scheduled; Captain YES $L6_SCHED_GO; zlfloor v3.1)" >> CHANGES ) & }
cutready_waves() { local g; for g in $CUTREADY_GROUPS; do g34_wave_add 1 "$(cutready_tag $1 $g)" cutready_sched $1 $2 $g; done; }   # (waves) one item per group
# PARALLEL GATES (XO order 14 Dec 2026, observer YES on the optimiser's measurement), staged by L6: one row per gate, each its own wave
# item and slot pick (gates34-sched.sh g34_gate_waverows; tags <tag>g<k>, long gates head wave 1). G34_PERGATE=0 = the two serial
# rows of before (<tag> DB, <tag>c non-DB) as two items; the grade reads either form.
g34_waverows() { local tag=$1 sha=$2 note=$3   # (waves) the gates as wave items
  [ "${G34_PERGATE:-1}" = 0 ] || { g34_gate_waverows "$tag" "$sha" "$note"; return; }
  g34_wave_add 1 "$tag" g34_pick "$tag" "$sha" 1 "$(g34_tokens "$sha" $G34_DB)" "$note"
  g34_wave_add 1 "${tag}c" g34_pick "${tag}c" "$sha" 0 "$(g34_tokens "$sha" $G34_ND)" "$note"; }
LG=/var/tmp/example-lane/rr/lintcut/state/last-g34-int.sha
if [[ "$IT" =~ ^[0-9a-f]{40}$ ]] && [ "$(cat $LG 2>/dev/null)" != "$IT" ]; then
  git -C $C cat-file -e "$IT^{commit}" 2>/dev/null || timeout 120 git -C $C fetch -q origin "$IT" 2>/dev/null
  echo $IT > $LG; echo $IT > /var/tmp/example-lane/rr/lintcut/state/fired-int.sha; IF=1
  g34_waverows crschedgi $IT "scheduled gates at int; Captain YES $L6_SCHED_GO"
  g34_whole crschedi $IT "scheduled whole suite at int; Captain YES $L6_SCHED_GO" "$([ $MF = 1 ] && echo $S)"
  g34_wave_add 1 gatedcrschedvi g34_variants crschedvi $IT "scheduled variants at int; Captain YES $L6_SCHED_GO"
  cutready_waves crschedi $IT
  g34_wave_add 1 crschedisec buildcheck_launch crschedisec $IT "scheduled CI security jobs at int; Captain YES $L6_SCHED_GO"
  systemd-run --user -q --collect --unit l6-cqup-crschedisec-${IT:0:8} /usr/bin/bash /var/tmp/example-lane/rr/lintcut/codeql-upload.sh --prefix crschedisec --sha $IT --ref refs/heads/integration/ExampleOrg-agents --wait </dev/null >/dev/null 2>&1 || true   # L7 13 Dec (Captain 09:37, XO GO): CodeQL SARIF to code scanning; own unit so it outlives this launcher
else echo "SCHED-G34-INT-SKIP int ${IT:0:12} already gated or unreadable"; fi
[ $MF = 0 ] && { echo "SCHED-SKIP main ${S:0:12} already graded green"; g34_wave_go; wait; exit 0; }
pickrun() { local tag=$1 i s; shift; for i in $(seq 1 480); do
  s=$(SLOTPICK_KIND=tests-lane SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="$tag-${S:0:8} $S" bash slotpick.sh </dev/null 2>/dev/null)
  if [ -n "$s" ] && [ "$s" != HOLD ]; then echo "$(date -u +%TZ) PICK $tag $s"; L6_SLOT=$s "$@" 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|could not|HELD|NEED-|NOFULL|CAPTAIN-NO-WHOLECRATE' | cut -c1-200
    echo "$(date -u +%FT%TZ) L6 launched $tag-${S:0:8}-$s (scheduled whole suite at main; Captain YES $L6_SCHED_GO)" >> CHANGES
    echo $s > $TW/.$tag.$$ && mv $TW/.$tag.$$ $TW/$tag-${S:0:8}.slot; [ "${IF:-0}" = 1 ] && g34_reusehold set "$tag-${S:0:8}-$s" "$s"; return 0; fi
  sleep 30; done; echo "$tag NO-PICK"; echo NO-PICK > $TW/$tag-${S:0:8}.slot; bash "${API_ONE_SH:-/var/tmp/example-lane/rr/lintcut/api-one.sh}" --release "$tag" "$S" >/dev/null 2>&1; }
g34_wave_add 1 crsched pickrun crsched bash queue-X-gaterow.sh $S crsched scripts/check-tests-lane.sh+--all
( g34_api1 crapisched $S; L6_PPTAG=crapisched pickrun crapisched env L6_PPTAG=crapisched bash queue-X-cut33pp.sh $S ) &
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34): the gates at main's tip (graded with crsched/crapisched by sched-wholesuite-grade.sh <sha> main).
echo $S > /var/tmp/example-lane/rr/lintcut/state/fired-main.sha; g34_waverows crschedg $S "scheduled gates at main; Captain YES $L6_SCHED_GO"
g34_wave_add 1 gatedcrschedv g34_variants crschedv $S "scheduled variants at main; Captain YES $L6_SCHED_GO"
cutready_waves crsched $S
g34_wave_add 1 crschedsec buildcheck_launch crschedsec $S "scheduled CI security jobs at main; Captain YES $L6_SCHED_GO"
systemd-run --user -q --collect --unit l6-cqup-crschedsec-${S:0:8} /usr/bin/bash /var/tmp/example-lane/rr/lintcut/codeql-upload.sh --prefix crschedsec --sha $S --ref refs/heads/main --wait </dev/null >/dev/null 2>&1 || true   # L7 13 Dec (Captain 09:37, XO GO): CodeQL SARIF to code scanning; own unit so it outlives this launcher
# (e) the coverage inventory at this main sha (+ int's tip), once per fire, in the background (the grade waits for its rc file)
# Bare shas in position order (main first, int second): L4's generator fix (d) of 12 Dec names them main and int by
# position, so no private refs are needed. Int is added only when its tip is a commit in this clone.
CW=/var/tmp/example-lane/rr/lintcut/state; CO=$CW/coverage-${S:0:8}; CR=$S
[[ "$IT" =~ ^[0-9a-f]{40}$ ]] && git -C $C cat-file -e "$IT^{commit}" 2>/dev/null && CR=$CR,$IT
# Observer 12 Dec: only the pinned copy in rr/lintcut runs (never /var/tmp/l4-tmp); a missing copy or another sha = NOT-RUN, recorded in
# $CO.notrun for the grade (which checks the same pin). Pin = L4's generator dfa3dc4a619573ff (cfg-regex fix + gaps 5 and 7 + sorted evidence; XO minute 13 Dec 13:3xZ; was 443785cb240abb2a).
COVGEN=/var/tmp/example-lane/rr/lintcut/check-coverage-inventory.py; COVPIN=dfa3dc4a619573ff; cg=$(sha256sum < $COVGEN 2>/dev/null | cut -c1-16)
if [ ! -s $COVGEN ]; then echo "NOT-RUN generator missing" > $CO.notrun; echo "$(date -u +%FT%TZ) L6 coverage inventory ${S:0:8} NOT-RUN generator missing" >> CHANGES
elif [ "$cg" != $COVPIN ]; then echo "NOT-RUN sha $cg != $COVPIN" > $CO.notrun; echo "$(date -u +%FT%TZ) L6 coverage inventory ${S:0:8} NOT-RUN sha $cg != $COVPIN" >> CHANGES
else ( timeout ${COV_TIMEOUT_S:-3600} python3 $COVGEN --git $C --out $CO.tsv --refs "$CR" \
    --rr /var/tmp/example-lane/rr --lane_six /var/tmp/example-lane/rr --worktrees $CW/cov-wt --baseline $CW/coverage-baseline.tsv > $CO.out 2>&1
  echo $? > $CO.rc; echo $cg > $CO.gen; echo "$(date -u +%FT%TZ) L6 coverage inventory ${S:0:8} rc=$(cat $CO.rc) (scheduled; zlfloor v3.1)" >> CHANGES ) & fi
g34_wave_add 2 crlint lint_sched $S crlint
g34_wave_go
wait; echo "SCHED-WHOLESUITE DONE $(date -u +%TZ) main=$S"
