#!/bin/bash
# test-stop-raced-l6.sh: XO 2 Dec H2. ec2-stop-started.sh's remote logic, run in a LOCAL shell (STOP_SH) on a real running
# job (setsid timeout ... with stdout to the row log), for the four log shapes. STOP overrides the script. Exit 0 = PASS.
set -u; S=${STOP:-/var/tmp/example-lane/rr/ec2-stop-started.sh}; T=$(mktemp -d); bad=0; trap 'kill -TERM -- -$J 2>/dev/null; rm -rf "$T"' EXIT
mkdir -p $T/review_lane/detached; tag=l6stoptest-$$-l; L=$T/review_lane/detached/$tag.log
start(){ printf '%s\n' "$@" > $L; setsid timeout 120 bash -c 'sleep 110' >> $L 2>&1 < /dev/null & J=$!; sleep 0.5; }
alive(){ pgrep -x timeout | grep -qx "$J"; }
run(){ out=$(HOME=$T STOP_SH="env HOME=$T bash" L6_STOP_RACED=${1:-0} bash $S $tag t 2>&1); }
ok(){ if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out=$out)"; bad=1; fi; }
start "REMOTE-RUN START host=x utc=2026-12-01T21:01:21Z" "NOT-RUN cancelled-while-queued utc=2026-12-01T21:01:22Z reason=cancelled"
run 1; sleep 0.5; ok "raced (START then cancel stamp, job running), L6_STOP_RACED=1 -> STOPPED, job gone, stopped stamp" 'echo "$out" | grep -q "^STOPPED" && ! alive && grep -q "^NOT-RUN stopped-superseded" $L'
start "REMOTE-RUN START host=x utc=2026-12-01T21:01:21Z" "NOT-RUN cancelled-while-queued utc=2026-12-01T21:01:22Z reason=cancelled"
run 0; ok "same log WITHOUT the override -> REFUSE, job still running" 'echo "$out" | grep -q "REFUSE already ended" && alive'; kill -TERM -- -$J 2>/dev/null; sleep 0.3
start "REMOTE-RUN START host=x" "NOT-RUN cancelled-while-queued utc=x" "DETACHED-END rc=0 utc=x"
run 1; ok "override, but the row ENDED (DETACHED-END) -> REFUSE" 'echo "$out" | grep -q "REFUSE already ended" && alive'; kill -TERM -- -$J 2>/dev/null; sleep 0.3
start "REMOTE-RUN START host=x" "NOT-RUN stopped-superseded utc=x reason=y"
run 1; ok "override, but another NOT-RUN (already stopped) -> REFUSE" 'echo "$out" | grep -q "REFUSE already ended (a NOT-RUN other" && alive'; kill -TERM -- -$J 2>/dev/null
# 3 Dec (XO): TERM, wait for the EXIT cleanup, then KILL
startc(){ printf '%s\n' "REMOTE-RUN START host=x" > $L; setsid timeout 120 bash -c "$1" >> $L 2>&1 < /dev/null & J=$!; sleep 0.5; }
startc "trap 'sleep 2; touch $T/cleaned; exit 130' TERM; sleep 110 & wait"
out=$(HOME=$T STOP_SH="env HOME=$T bash" STOP_GRACE=10 bash $S $tag t 2>&1)
ok "a job whose TERM trap cleans up for 2 s: waited, EXITED, cleanup ran, stamp says stop=EXITED" 'echo "$out" | grep -qE "^STOPPED pgid=[0-9]+ EXITED after [2-9]s" && [ -e $T/cleaned ] && ! alive && grep -q "stop=EXITED after" $L'
startc "trap '' TERM; sleep 110"
t0=$(date +%s); out=$(HOME=$T STOP_SH="env HOME=$T bash" STOP_GRACE=3 bash $S $tag t 2>&1); t1=$(date +%s); sleep 0.5
ok "a job ignoring TERM: KILLED after the 3 s grace, group gone" 'echo "$out" | grep -qE "^STOPPED pgid=[0-9]+ KILLED after 3s" && ! alive && [ $((t1-t0)) -ge 3 ]'
[ $bad = 0 ] && echo TEST-STOP-RACED-L6 PASS || echo TEST-STOP-RACED-L6 FAIL; exit $bad
