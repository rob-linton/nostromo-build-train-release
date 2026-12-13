#!/bin/bash
# sched-grade-tick.sh (NEW; installs as rr/lintcut/sched-grade-tick.sh). L6 12 Dec (Captain #3/#4 via optimiser: GATES34).
# ONE tick (l6-sched-grade.timer, every 10 min): for main and int, grade the sha the scheduled row last fired at
# (state/fired-<br>.sha, written by sched-wholesuite-v2.sh) with sched-wholesuite-grade.sh <sha> <br>, until the grade is final
# (rc 0 GREEN, 1 RED, 2 NO DATA: state/graded-<br>.sha = that sha, no more ticks for it). rc 3 (a row still running) grades
# again next tick; a red already final is owned on the first tick that sees it (the grade's OWNER lines, deduplicated in
# state/owners.log). Output: state/grade-tick.log. In plain English: every ten minutes, check the scheduled results and name owners.
set -u; W=${SCHED_STATE_DIR:-/var/tmp/example-lane/rr/lintcut/state}; GR=${SCHED_GRADE:-/var/tmp/example-lane/rr/lintcut/sched-wholesuite-grade.sh}
for br in main int; do
  s=$(cat $W/fired-$br.sha 2>/dev/null); [[ "$s" =~ ^[0-9a-f]{40}$ ]] || continue
  [ "$(cat $W/graded-$br.sha 2>/dev/null)" = "$s" ] && continue
  o=$(timeout 900 bash $GR "$s" $br 2>&1); r=$?
  { echo "== $(date -u +%FT%TZ) $br ${s:0:8} rc=$r"; echo "$o" | grep -E '^(GRADE|OWNER|MAIN-RED-OWNER|MAIN-GREEN)' ; } >> $W/grade-tick.log
  case $r in 0|1|2) echo "$s" > $W/graded-$br.sha;; esac
done
