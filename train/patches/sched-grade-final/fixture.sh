#!/bin/bash
# fixture.sh <tick.sh>: the grade tick must not mark a RED grade final while anything is PENDING / still running, and must
# after the deadline or when nothing is pending. Fake grader, temp state dir: the live train is never read. Exit 0 = all pass.
T=${1:?tick script}; fails=0; S=9d570c945c765a2b2c5a5339a0c9f88d151556b8
run() {  # run <grader exit> <grader output> <fired age s> -> prints graded? (yes/no)
  d=$(mktemp -d); echo $S > $d/fired-main.sha; touch -d "@$(( $(date +%s) - $3 ))" $d/fired-main.sha
  printf '#!/bin/bash\nprintf "%%b" "%s"\nexit %s\n' "$2" "$1" > $d/g.sh
  SCHED_STATE_DIR=$d SCHED_GRADE=$d/g.sh bash "$T" >/dev/null 2>&1
  [ "$(cat $d/graded-main.sha 2>/dev/null)" = $S ] && echo yes || echo no; rm -rf $d; }
chk() { local got; got=$(run "$2" "$3" "$4"); [ "$got" = "$5" ] && echo "PASS $1" || { echo "FAIL $1 (graded=$got, want $5)"; fails=$((fails+1)); }; }
chk "RED with a PENDING gate, 10 min after the fire: not final" 1 'GRADE LINT crlint-01234567 T:clippy-workspace rc=101\nGRADE G34 scripts/x.sh crschedg-01234567 PENDING\n' 600 no
chk "RED with a step row 'still running': not final" 1 'GRADE STEPS crsched3bin-01234567 RED ( rc=; row still running)\n' 600 no
chk "RED with a row 'not ended': not final" 1 'GRADE crapisched-01234567 PENDING (row not ended: no DETACHED-END yet)\n' 600 no
chk "RED, nothing pending: final" 1 'GRADE LINT crlint-01234567 T:clippy-workspace rc=101\nGRADE G34 scripts/x.sh crschedg-01234567 GREEN\n' 600 yes
chk "RED with PENDING but 7 h after the fire: final (deadline)" 1 'GRADE G34 scripts/x.sh crschedg-01234567 PENDING\n' 25200 yes
chk "GREEN: final" 0 'GRADE G34 scripts/x.sh crschedg-01234567 GREEN\n' 600 yes
chk "NO DATA: final" 2 'GRADE crsched-01234567 rc=2 COULD NOT LOOK\n' 600 yes
chk "rc 3 (pending): not final" 3 'GRADE G34 scripts/x.sh crschedg-01234567 PENDING\n' 600 no
echo "$fails failed"; [ $fails = 0 ]
