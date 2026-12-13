#!/bin/bash
# fixture-exit.sh <tick.sh>: the tick's EXIT CODE. 0 whenever the grade ran (final or not); non-zero only on a real error.
T=${1:?}; fails=0; S=9d570c945c765a2b2c5a5339a0c9f88d151556b8
run() {  # run <grader exit> <grader output> <fired age s> [break] -> prints the tick's exit code
  d=$(mktemp -d); echo $S > $d/fired-main.sha; touch -d "@$(( $(date +%s) - $3 ))" $d/fired-main.sha
  printf '#!/bin/bash\nprintf "%%b" "%s"\nexit %s\n' "$2" "$1" > $d/g.sh
  [ "${4:-}" = break ] && mkdir $d/graded-main.sha
  [ "${4:-}" = int ] && { mv $d/fired-main.sha $d/fired-int.sha; }
  SCHED_STATE_DIR=$d SCHED_GRADE=$d/g.sh bash "$T" >/dev/null 2>&1; echo $?; rm -rf $d; }
chk() { local got; got=$(run "$2" "$3" "$4" "${6:-}"); if [ "$5" = 0 ]; then [ "$got" = 0 ]; else [ "$got" != 0 ]; fi && echo "PASS $1 (exit $got)" || { echo "FAIL $1 (exit $got, want $5)"; fails=$((fails+1)); }; }
chk "not final (RED + PENDING, 10 min): exit 0" 1 'GRADE G34 x crschedg-01234567 PENDING\n' 600 0
chk "final RED: exit 0" 1 'GRADE LINT crlint-01234567 T:clippy-workspace rc=101\n' 600 0
chk "rc 3 pending: exit 0" 3 'GRADE G34 x crschedg-01234567 PENDING\n' 600 0
chk "GREEN: exit 0" 0 'GRADE G34 x crschedg-01234567 GREEN\n' 600 0
chk "grader timeout/crash (rc 124): exit non-zero" 124 'oops\n' 600 1
chk "final grade but graded-main.sha unwritable: exit non-zero" 0 'GRADE G34 x crschedg-01234567 GREEN\n' 600 1 break
chk "not final on INT, the last branch (the 13:00Z/13:10Z shape): exit 0" 1 'GRADE G34 x crschedg-01234567 PENDING\n' 600 0 int
echo "$fails failed"; [ $fails = 0 ]
