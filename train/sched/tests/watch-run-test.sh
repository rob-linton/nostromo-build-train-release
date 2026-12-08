#!/bin/bash
# watch-run-test.sh: the rule-watch wrapper with fake watches, in temporary folders only.
set -u; H=$(cd "$(dirname "$0")/.." && pwd); fail=0
ok() { echo "PASS $1"; }; bad() { echo "FAIL $1"; fail=1; }
mk() { T=$(mktemp -d); mkdir -p $T/rr; : > $T/n; }
fake() { printf '%s\n' 'import sys, os' "T = os.environ['T']; n = len(open(T + '/n').read()); open(T + '/n', 'a').write('x')" "$1" > $T/w.py; }
run() { WATCH_RR=$T/rr WATCH_SCRIPT=$T/w.py T=$T WATCH_ARM_S=${ARM:-2400} WATCH_RESTART_S=0 timeout 60 bash $H/watch-run.sh SCHED-V3-FLOOR x > $T/out 2>&1; echo $?; }
mk; echo 'mode on' > $T/rr/SCHED-V3-FLOOR; fake "sys.exit(7 if n < 2 else 3)"
[ "$(run)" = 3 ] && [ "$(grep -c 'WATCH RESTARTED' $T/out)" = 2 ] && grep -q 'ended with 3' $T/out && ok "a watch that ends twice with the rule on is started again twice; its exit 3 ends the wrapper" || bad "restart ($(tail -n 1 $T/out))"
mk; echo 'mode on' > $T/rr/SCHED-V3-FLOOR; fake "open(T + '/rr/SCHED-V3-FLOOR', 'w').write('mode observe\\n'); sys.exit(0)"
[ "$(run)" = 0 ] && grep -q 'no longer says on' $T/out && [ "$(wc -c < $T/n)" = 1 ] && ok "the rule put to observe: the wrapper ends, no restart" || bad "observe ($(tail -n 1 $T/out))"
mk; echo 'mode observe' > $T/rr/SCHED-V3-FLOOR; fake "sys.exit(3)"; ( sleep 3; echo 'mode on' > $T/rr/SCHED-V3-FLOOR ) &
[ "$(run)" = 3 ] && grep -q 'is on: the watch starts' $T/out && [ "$(wc -c < $T/n)" = 1 ] && ok "started before the rule is on: it waits, then starts the watch when the file says on" || bad "arming ($(tail -n 1 $T/out))"; wait
mk; echo 'mode observe' > $T/rr/SCHED-V3-FLOOR; fake "sys.exit(3)"
[ "$(ARM=2 run)" = 0 ] && grep -q 'did not go on within the arming time' $T/out && [ "$(wc -c < $T/n)" = 0 ] && ok "the rule never goes on: no watch is started" || bad "never on"
[ $fail = 0 ] && echo "WATCH-RUN-TEST PASS" || { echo "WATCH-RUN-TEST FAIL"; exit 1; }
