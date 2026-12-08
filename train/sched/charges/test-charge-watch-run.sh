#!/bin/bash
# test-charge-watch-run.sh: the wrapper restarts a watch that dies, ends with the watch's own ends, and takes the file
# out when the watch cannot be kept up. Fake watches, temporary folders only.
set -u; H=$(cd "$(dirname "$0")" && pwd); fail=0
ok() { echo "PASS $1"; }; bad() { echo "FAIL $1"; fail=1; }
mk() { T=$(mktemp -d); mkdir -p $T/rr; : > $T/n; }
fake() { printf '%s\n' 'import sys, os' "T = os.environ['T']; n = len(open(T + '/n').read()); open(T + '/n', 'a').write('x')" "$1" > $T/w.py; }
run() { CHARGE_WATCH=$T/w.py CHARGE_TRIPWIRE_RR=$T/rr T=$T CHARGE_ARM_S=${ARM:-7200} timeout 60 bash $H/charge-watch-run.sh > $T/out 2>&1; echo $?; }
mk; echo f > $T/rr/PICK-CHARGE-BY-KIND; fake 'sys.exit(7 if n < 2 else 4)'
[ "$(run)" = 4 ] && [ "$(grep -c 'WATCH RESTARTED with the file in' $T/out)" = 2 ] && [ -e $T/rr/PICK-CHARGE-BY-KIND ] && ok "a watch that ends twice with the file in is started again twice, then its own end 4 ends the wrapper; the file is untouched" || bad "restart ($(tail -n 1 $T/out))"
mk; echo f > $T/rr/PICK-CHARGE-BY-KIND; fake 'sys.exit(1)'
[ "$(run)" = 9 ] && [ ! -e $T/rr/PICK-CHARGE-BY-KIND ] && ls $T/rr | grep -q 'PICK-CHARGE-BY-KIND.withdrawn-' && grep -q 'WITHDRAWN by the watch.s wrapper' $T/rr/CHANGES.md && [ "$(wc -c < $T/n)" = 3 ] && ok "a watch that crashes three times inside five minutes: the file comes out, one CHANGES line, exit 9" || bad "crash loop ($(tail -n 1 $T/out))"
mk; fake 'sys.exit(1 if n < 2 else 0)'
[ "$(run)" = 0 ] && [ "$(grep -c 'WATCH RESTARTED while armed' $T/out)" = 2 ] && ! ls $T/rr | grep -q withdrawn && ok "a watch that dies while armed (no file yet) is started again and nothing is written" || bad "armed restart ($(tail -n 1 $T/out))"
mk; echo f > $T/rr/PICK-CHARGE-BY-KIND; fake 'sys.exit(6)'
[ "$(run)" = 6 ] && [ -e $T/rr/PICK-CHARGE-BY-KIND ] && grep -q 'COULD NOT RENAME' $T/out && ok "the watch's exit 6 ends the wrapper loudly, no restart" || bad "exit 6"
mk; fake 'sys.exit(3)'
[ "$(ARM=0 run)" = 0 ] && grep -q 'no file went in within the arming time' $T/out && ok "no file within the arming time: the wrapper ends" || bad "arming time"
mk; echo f > $T/rr/PICK-CHARGE-BY-KIND; touch $T/rr/SCHED-V3-ON; fake 'sys.exit(5 if n < 1 else 4)'
[ "$(run)" = 4 ] && [ "$(grep -c "WATCH RESTARTED after the engine's flag went and came back" $T/out)" = 1 ] && [ -e $T/rr/PICK-CHARGE-BY-KIND ] && ok "the watch says the flag went, the file is in and the flag is there: the watch is started again, the file untouched" || bad "flag back ($(tail -n 1 $T/out))"
mk; echo f > $T/rr/PICK-CHARGE-BY-KIND; fake 'sys.exit(5)'
[ "$(CHARGE_FLAG_WAIT_S=4 run)" = 5 ] && grep -q "has stayed gone" $T/out && [ "$(wc -c < $T/n)" = 1 ] && [ -e $T/rr/PICK-CHARGE-BY-KIND ] && ok "the flag stays gone: the wrapper ends with 5 after its wait and says nothing is watching the file" || bad "flag stays gone ($(tail -n 1 $T/out))"
mk; echo f > $T/rr/PICK-CHARGE-BY-KIND; touch $T/rr/SCHED-V3-ON $T/rr/SCHED-V3-ON.tripped-x; fake 'sys.exit(5)'
[ "$(CHARGE_FLAG_WAIT_S=4 run)" = 5 ] && grep -q "has stayed gone (or a tripped" $T/out && ok "a tripped file beside the flag: no restart" || bad "tripped ($(tail -n 1 $T/out))"
mk; touch $T/rr/SCHED-V3-ON; fake 'sys.exit(5)'
[ "$(run)" = 5 ] && ! grep -q RESTARTED $T/out && ok "the flag went with no file in: the wrapper ends as before" || bad "no file"
[ $fail = 0 ] && echo "CHARGE-WATCH-RUN-TEST PASS" || { echo "CHARGE-WATCH-RUN-TEST FAIL"; exit 1; }
