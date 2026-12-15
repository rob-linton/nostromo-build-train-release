#!/bin/bash
# sched-grade-tick.sh (NEW; installs as rr/lintcut/sched-grade-tick.sh). L6 12 Dec (Captain #3/#4 via optimiser: GATES34).
# ONE tick (l6-sched-grade.timer, every 10 min): for main and int, grade the sha the scheduled row last fired at
# (state/fired-<br>.sha, written by sched-wholesuite-v2.sh) with sched-wholesuite-grade.sh <sha> <br>, until the grade is final
# (rc 0 GREEN, 1 RED, 2 NO DATA: state/graded-<br>.sha = that sha, no more ticks for it). rc 3 (a row still running) grades
# again next tick; a red already final is owned on the first tick that sees it (the grade's OWNER lines, deduplicated in
# state/owners.log). Output: state/grade-tick.log. In plain English: every ten minutes, check the scheduled results and name owners.
set -u; err=; W=${SCHED_STATE_DIR:-/var/tmp/example-lane/rr/lintcut/state}; GR=${SCHED_GRADE:-/var/tmp/example-lane/rr/lintcut/sched-wholesuite-grade.sh}
# Optimiser spec 13 Dec 2026, staged by L6: before each branch's grade, refresh the per-check last greens
#   (~/train-v3/lastgreen/<main|int>.tsv, written by build-train lastgreen.py from this tick's own log; it changes nothing in the
#   train), so the grade's red-owner net and OWNER suspects count from when THAT check last passed. SCHED_LASTGREEN overrides
#   the path; set it empty to skip. A failure or a hang (120 s cap) never stops the grade: the grade then reads the older tsv.
LGP=${SCHED_LASTGREEN-/home/reviewer/src/build-train/train/bin/lastgreen.py}
for br in main int; do
  s=$(cat $W/fired-$br.sha 2>/dev/null); [[ "$s" =~ ^[0-9a-f]{40}$ ]] || continue
  [ "$(cat $W/graded-$br.sha 2>/dev/null)" = "$s" ] && continue
  [ -n "$LGP" ] && timeout 120 python3 -I "$LGP" >/dev/null 2>&1
  o=$(timeout 900 bash $GR "$s" $br 2>&1); r=$?
  case $r in 0|1|2|3) ;; *) err=1;; esac   # L6 13 Dec: a grader crash or timeout is a real error (non-zero exit below)
  { echo "== $(date -u +%FT%TZ) $br ${s:0:8} rc=$r"; echo "$o" | grep -E '^(GRADE|OWNER|MAIN-RED-OWNER|MAIN-GREEN)' ; true; } >> $W/grade-tick.log || err=1
  # Optimiser 13 Dec 2026 (staged for L6): a RED grade is FINAL only when nothing is still running. The 12:10Z ticks of 13 Dec
  # froze main 6f4383d9 and int bcebbdab as RED on a clippy step while 185 gate verdicts were PENDING and step rows read
  # "RED ( rc=; row still running)", so those results were never graded or owned. Now rc 1 with any PENDING / still running /
  # not ended line grades again next tick, until SCHED_FINAL_AFTER_S (default 21600 = 6 h) after the fire (fired-<br>.sha's
  # mtime); past that it is final as before. OWNER lines are deduplicated in state/owners.log, so a re-grade adds no duplicates.
  fin=; case $r in 0|2) fin=1;; 1) fin=1
      if echo "$o" | grep -qE 'PENDING|still running|not ended'; then
        age=$(( $(date +%s) - $(stat -c %Y $W/fired-$br.sha 2>/dev/null || echo 0) ))
        [ $age -ge ${SCHED_FINAL_AFTER_S:-21600} ] || fin=; fi;; esac
  if [ -n "$fin" ]; then echo "$s" > $W/graded-$br.sha || err=1; fi
done
# L6 15 Dec 2026 (optimiser ask, copy observer): the node_d leg. The worker_b fires above (sched-wholesuite-v2.sh) are disabled; the
#   scheduled whole-suite passes now run on node_d and write state/node_d/fsched-<main|int>-<sha8>.res. Each tick grades the NEWEST .res
#   per branch (by mtime) ONCE, after its END line, with node_d-grade.sh (same OWNER lines, deduplicated in state/owners.log). Graded
#   = "<name> <mtime>" in state/node_d/graded-<br>.res, so a rewritten file grades again. rc 3 (no END yet) grades next tick; an
#   .aborted file is not a verdict and is never read. NODE_D_RES_DIR / NODE_D_GRADE override (tests); NODE_D_GRADE= (empty) skips the leg.
FD=${NODE_D_RES_DIR:-$W/node_d}; FG=${NODE_D_GRADE-/var/tmp/example-lane/rr/lintcut/node_d-grade.sh}
for br in main int; do
  [ -n "$FG" ] || break
  f=$(ls -t $FD/fsched-$br-*.res 2>/dev/null | head -n 1); [ -n "$f" ] || continue
  k="$(basename $f) $(stat -c %Y $f)"; [ "$(cat $FD/graded-$br.res 2>/dev/null)" = "$k" ] && continue
  o=$(SCHED_STATE_DIR=$W NODE_D_STATE_DIR=$FD timeout 300 bash $FG "$f" 2>&1); r=$?
  case $r in 0|1|2) echo "$k" > $FD/graded-$br.res || err=1;; 3) continue;; *) err=1;; esac
  { echo "== $(date -u +%FT%TZ) node_d $br $(basename $f) rc=$r"; echo "$o" | grep -E '^(GRADE|OWNER)' ; true; } >> $W/grade-tick.log || err=1
done
# L6 13 Dec 2026 (XO, observer): exit 0 unless a real error happened. The loop used to end on `[ -n "$fin" ] && ...`, which
# returned 1 for a grade that is not final yet, so l6-sched-grade.service read FAILED on the 13:00Z and 13:10Z ticks.
exit ${err:-0}
