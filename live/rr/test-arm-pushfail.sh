#!/bin/bash
# test-arm-pushfail.sh: XO 3 Dec GO (L9 #158). An arm that dies at push is NOT-RUN (relaunch), never silence or a stale result.
#  1. arm_push_fail (arm_worker/arm-pushfail.sh, sourced by hostselchain-par.sh) writes "<n> PUSH-FAIL: ..." and
#     "<n> ARM-NOT-RUN push-fail head=<h12>: relaunch (<marker>)" into run-<n>-par.log and removes l6-<n>-res-<host>-par.json;
#     it names L9's push-notrun marker only when the marker is for THIS head.
#  2. hostselchain-par.sh sources it and calls it at BOTH push-fail exits (unfetchable head, push-refs with no MERGE-BASE).
#  3. watch-arms.sh fires on that line at once (ARM-NOT-RUN), and still waits on an arm that has not failed.
#  4. the signer cannot bind the dead arm: its newest arm for the PR is not a finished arm at this head (no ARM line written).
# HELPER= LAUNCHER= WATCH= SIGNER= override (mutant runs). Exit 0 = PASS.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
HA=/var/tmp/example-lane/arm_worker; HELPER=${HELPER:-$HA/arm-pushfail.sh}; LAUNCHER=${LAUNCHER:-$HA/hostselchain-par.sh}
WATCH=${WATCH:-/var/tmp/example-lane/rr/watch-arms.sh}; SIGNER=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}
ok() { if [ "$2" = 1 ]; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
H1=aaaaaaaabbbbbbbbccccccccddddddddeeeeeeee; H0=1111111122222222333333334444444455555555
mkdir -p $T/ha $T/nr; echo '[{"key":"old","rc":0}]' > $T/ha/l6-90001-res-worker_a-par.json
echo "NOT-RUN $H1 worker_a 2026-12-03T01:00:00Z ref-lock-race /x/log" > $T/nr/90001-worker_a   # L9 3 Dec: <name>-<host>
( cd $T/ha; emit(){ local PL=$T/ha/run-$1-par.log; tee -a "$PL"; }; . "$HELPER"; ARM_HA=$T/ha PUSHREFS_NOTRUN_DIR=$T/nr arm_push_fail 90001 $H1 worker_a "cannot lock ref" >/dev/null
  echo "NOT-RUN $H0 worker_a 2026-12-03T00:00:00Z old /x/log" > $T/nr/90002; ARM_HA=$T/ha PUSHREFS_NOTRUN_DIR=$T/nr arm_push_fail 90002 $H1 worker_a "x" >/dev/null )
L=$T/ha/run-90001-par.log
ok "helper: PUSH-FAIL line in the PR's run log" $(grep -q '^90001 PUSH-FAIL: cannot lock ref' $L && echo 1 || echo 0)
ok "helper: ARM-NOT-RUN line with head12 and the push-notrun marker for this head" $(grep -q "^90001 ARM-NOT-RUN push-fail head=${H1:0:12}: relaunch ($T/nr/90001-worker_a: NOT-RUN $H1" $L && echo 1 || echo 0)
ok "helper: the stale result file for this PR+host is removed" $([ ! -e $T/ha/l6-90001-res-worker_a-par.json ] && echo 1 || echo 0)
ok "helper: a marker for ANOTHER head is not named (none)" $(grep -q "^90002 ARM-NOT-RUN push-fail head=${H1:0:12}: relaunch (none)" $T/ha/run-90002-par.log && echo 1 || echo 0)
ok "launcher sources the helper" $(grep -q '^\. /var/tmp/example-lane/arm_worker/arm-pushfail.sh$' $LAUNCHER && echo 1 || echo 0)
ok "launcher: both push-fail exits call arm_push_fail, no bare PUSH-FAIL echo left" $([ "$(grep -c 'arm_push_fail \$n \$h \$HOSTN' $LAUNCHER)" = 2 ] && ! grep -q 'echo "\$n PUSH-FAIL' $LAUNCHER && echo 1 || echo 0)
# watcher against a temp arm_worker copy (sed the HA path)
sed "s#HA=/var/tmp/example-lane/arm_worker#HA=$T/ha#" "$WATCH" > $T/w.sh
o=$(timeout 30 bash $T/w.sh $T/seen 90001:$H1 2>&1); ok "watcher fires ARM-NOT-RUN at once for the dead arm" $(echo "$o" | grep -q '^== ARM-NOT-RUN #90001 aaaaaaaa (push-fail): relaunch' && echo 1 || echo 0)
o=$(timeout 25 bash $T/w.sh $T/seen2 90003:$H1 2>&1); ok "watcher does not fire for an arm with no NOT-RUN line and no result (still waiting)" $([ -z "$o" ] && echo 1 || echo 0)
# signer: with only the dead arm's lines, find_arm binds nothing
HA2=$T/ha python3 -I - "$SIGNER" > $T/s.out 2>&1 <<'PY'
import importlib.util, sys, os
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.HA = os.environ['HA2']; why = []
r = m.find_arm(90001, 'aaaaaaaa', why)
print('PASS signer: no arm bound for the push-failed head' if r is None else f'FAIL signer bound {r} {why}')
PY
cat $T/s.out; grep -q '^PASS' $T/s.out || bad=1
[ $bad = 0 ] && echo "TEST-ARM-PUSHFAIL: PASS" || echo "TEST-ARM-PUSHFAIL: FAIL"; exit $bad
