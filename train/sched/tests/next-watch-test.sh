#!/bin/bash
# next-watch-test.sh: the next-rows watch's step down, against temporary folders and a made-up decision log (never live).
set -u; H=$(cd "$(dirname "$0")/.." && pwd); fail=0
ok() { echo "PASS $1"; }; bad() { echo "FAIL $1"; fail=1; }
python3 -B - "$H/next-watch.py" <<'PY' || fail=1
import importlib.util, sys
s = importlib.util.spec_from_file_location('w', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
def check(name, cond):
    print(('PASS ' if cond else 'FAIL ') + name)
    if not cond: sys.exit(1)
check('a median of exactly 5000 ms is not over', not m.judge([5000] * 400)[0])
check('a median of 5001 ms is', m.judge([5001] * 400)[0])
check('a 99% point of exactly 7000 ms is not over', not m.judge([4000] * 396 + [7000] * 4)[0])
check('five decisions in 400 over 7 s put the 99% point over', m.judge([4000] * 395 + [7001] * 5)[0])
check('three in 400 do not', not m.judge([4000] * 397 + [9000] * 3)[0])
check('fewer than 300 decisions are never judged, however slow', not m.judge([20000] * 299)[0])
check('300 are', m.judge([20000] * 300)[0])
PY
mk() { T=$(mktemp -d); mkdir -p $T/rr $T/st; touch $T/rr/SCHED-V3-ON; export NEXT_RR=$T/rr NEXT_STATE=$T/st NEXT_ENGINE=$H/pick.py
  bash $H/next.sh observe t > /dev/null; bash $H/next.sh on t ${1:+rows $1} > /dev/null; }
log() { python3 -B -c "
import json, sys, time
now = int(time.time()); f = open(sys.argv[1] + '/st/sched-decisions.jsonl', 'w')
for i in range(int(sys.argv[2])): f.write(json.dumps({'t': now - (i % 500), 'ms': int(sys.argv[3])}) + '\n')
" $T $1 $2; }
run() { python3 -B $H/next-watch.py --once > $T/out 2>&1; echo $?; }
mk; log 400 4000; [ "$(run)" = 0 ] && [ "$(sed -n 2p $T/rr/SCHED-V3-NEXT)" = "rows 4" ] && ok "decisions at 4 s: nothing changes" || bad "quiet ($(tail -n 1 $T/out))"
mk; log 400 5200; [ "$(run)" = 0 ] && [ "$(sed -n 1,2p $T/rr/SCHED-V3-NEXT | tr '\n' ' ')" = "mode on rows 2 " ] && grep -q 'STEPPED DOWN TO 2 ROWS' $T/out && grep -q 'NEXT ROWS 4 -> 2' $T/rr/CHANGES.md && ok "a median over 5 s: the rule is set to two rows, still on, one CHANGES line" || bad "step down ($(tail -n 1 $T/out))"
mk; log 200 9000; [ "$(run)" = 0 ] && [ "$(sed -n 2p $T/rr/SCHED-V3-NEXT)" = "rows 4" ] && grep -q 'too few to judge' $T/out && ok "too few decisions: nothing is judged or changed" || bad "too few"
mk 2; log 400 5200; [ "$(run)" = 0 ] && [ "$(sed -n 2p $T/rr/SCHED-V3-NEXT)" = "rows 2" ] && ! grep -q 'STEPPED' $T/out && ok "already at two rows: no further step by the watch" || bad "at two rows"
mk; bash $H/next.sh observe t > /dev/null; log 400 9000; [ "$(run)" = 0 ] && grep -q 'not on' $T/out && [ "$(sed -n 1p $T/rr/SCHED-V3-NEXT)" = "mode observe" ] && ok "the file in observe: the watch ends without touching it" || bad "observe"
mk; log 400 5200; python3 -B - "$H/next-watch.py" <<'PY' > $T/out2 2>&1; rc=$?
import importlib.util, sys, time
s = importlib.util.spec_from_file_location('w', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
real = time.time; t = [real()]; m.time.time = lambda: t[0]
def fake_sleep(x): t[0] += 601
m.time.sleep = fake_sleep
m.window = lambda now: [5200] * 400              # still slow whatever the rows
sys.argv = ['next-watch.py', '--every', '1']
raise SystemExit(m.main())
PY
[ $rc = 3 ] && grep -q 'STEPPED DOWN TO 2 ROWS' $T/out2 && grep -q 'STILL OVER AT 2 ROWS' $T/out2 && [ "$(sed -n 1,2p $T/rr/SCHED-V3-NEXT | tr '\n' ' ')" = "mode observe rows 2 " ] && grep -q 'PULLED BACK TO OBSERVE' $T/out2 && [ "$(grep -c 'NEXT OBSERVE (next watch pull: still over at 2 rows' $T/rr/CHANGES.md)" = 1 ] && ok "still over ten minutes after the step down: the watch takes the rule back to observe itself (one CHANGES line) and ends with 3" || bad "still over (rc $rc; $(tail -n 2 $T/out2 | cut -c1-200))"
# a watch started again AFTER the step down (its ten-minute clock was only in memory): it finds the rule on at two rows and still slow
sim() { python3 -B - "$H/next-watch.py" "$@" <<'PY'
import importlib.util, sys, time
s = importlib.util.spec_from_file_location('w', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
seq = [int(x) for x in sys.argv[2].split(',')]            # the ten-minute median at each look, one look a (faked) minute
t = [time.time()]; k = [0]; m.time.time = lambda: t[0]
def fake_sleep(x): t[0] += 60; k[0] += 1
m.time.sleep = fake_sleep
m.window = lambda now: [seq[min(k[0], len(seq) - 1)]] * 400
sys.argv = ['next-watch.py', '--every', '60', '--hours', str(float(sys.argv[3]) / 60)]
rc = m.main(); print('LOOKS %d' % (k[0] + (0 if rc == 3 else 0))); raise SystemExit(rc)
PY
}
mk 2; sim 5200 30 > $T/out3 2>&1; rc=$?
[ $rc = 3 ] && grep -q 'with no step-down clock running' $T/out3 && grep -q 'PULLED BACK TO OBSERVE' $T/out3 && [ "$(sed -n 1,2p $T/rr/SCHED-V3-NEXT | tr '\n' ' ')" = "mode observe rows 2 " ] && [ "$(grep -c 'NEXT OBSERVE (next watch pull' $T/rr/CHANGES.md)" = 1 ] && ok "started with the rule already at two rows and slow: ten minutes from first sight, then back to observe (one CHANGES line)" || bad "restart at two rows (rc $rc; $(tail -n 2 $T/out3 | cut -c1-200))"
mk 2; sim 5200 8 > $T/out3 2>&1; rc=$?
[ $rc = 7 ] && ! grep -q 'PULLED' $T/out3 && [ "$(sed -n 1p $T/rr/SCHED-V3-NEXT)" = "mode on" ] && ok "... and not before the ten minutes are up" || bad "pulled early (rc $rc)"
mk 2; sim 5200,5200,5200,5200,5200,4000,5200,5200,5200,5200,5200,5200,5200,5200,5200 13 > $T/out3 2>&1; rc=$?
[ $rc = 7 ] && ! grep -q 'PULLED' $T/out3 && [ "$(sed -n 1p $T/rr/SCHED-V3-NEXT)" = "mode on" ] && ok "a reading back inside the bars stops the clock: a later spell over gets its own ten minutes" || bad "clock not reset (rc $rc; $(tail -n 2 $T/out3 | cut -c1-200))"
mk 2; sim 5200,5200,5200,5200,5200,4000,5200 30 > $T/out3 2>&1; rc=$?
[ $rc = 3 ] && grep -q 'PULLED BACK TO OBSERVE' $T/out3 && ok "... and when that spell lasts ten minutes the rule goes back to observe" || bad "second spell (rc $rc)"
unset NEXT_RR NEXT_STATE NEXT_ENGINE
[ $fail = 0 ] && echo "NEXT-WATCH-TEST PASS" || { echo "NEXT-WATCH-TEST FAIL"; exit 1; }
