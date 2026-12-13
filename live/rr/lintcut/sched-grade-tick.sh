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
# L6 13 Dec 2026 (XO, observer): exit 0 unless a real error happened. The loop used to end on `[ -n "$fin" ] && ...`, which
# returned 1 for a grade that is not final yet, so l6-sched-grade.service read FAILED on the 13:00Z and 13:10Z ticks.
exit ${err:-0}
