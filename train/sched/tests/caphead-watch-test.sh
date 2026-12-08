#!/bin/bash
# caphead-watch-test.sh: the confined-head watch's pulls and non-pulls, against temporary folders and a made-up decision log.
set -u; H=$(cd "$(dirname "$0")/.." && pwd); fail=0
ok() { echo "PASS $1"; }; bad() { echo "FAIL $1"; fail=1; }
python3 -B - "$H/caphead-watch.py" <<'PY' || fail=1
import importlib.util, sys
s = importlib.util.spec_from_file_location('w', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
def check(name, cond):
    print(('PASS ' if cond else 'FAIL ') + name)
    if not cond: sys.exit(1)
NOW = 1796700000; TLH = 'l3tl15988 #85988 check-tests-lane'; ORD = 'l5g91x15913 #222'
def head(t, hint=TLH, ahead=0, rc=4): return {'t': t, 'hint': hint, 'rc': rc, 'waiters_ahead': ahead}
def capstart(t): return {'t': t, 'hint': ORD, 'rc': 0, 'waiters_ahead': 3, 'caphead': {'would_go_on': True}}
run = lambda frm, step=34: [head(t) for t in range(frm, NOW, step)]
check('a whole-crate head for 32 minutes with a rule start 5 minutes ago: pull', (m.judge(run(NOW - 1920) + [capstart(NOW - 300)], NOW)[0] or '').startswith('A:'))
check('the same head with NO start by the rule in the last 10 minutes: no pull (its wait is not the rule\'s doing)', m.judge(run(NOW - 1920) + [capstart(NOW - 700)], NOW)[0] is None)
check('a head for exactly 31 minutes: not over the bar', m.judge([head(NOW - 1860)] + run(NOW - 1830) + [capstart(NOW - 300)], NOW)[0] is None)
check('a head for 31 minutes and one second: over', m.judge([head(NOW - 1861)] + run(NOW - 1830) + [capstart(NOW - 300)], NOW)[0] is not None)
r = run(NOW - 1920); r[20] = head(r[20]['t'], ahead=1)
check('a decision that showed a waiter ahead breaks the run: the time at the head starts again', m.judge(sorted(r + [capstart(NOW - 300)], key=lambda x: x['t']), NOW)[0] is None)
check('an ordinary row at the head for an hour is not this watch\'s business', m.judge([head(t, hint=ORD) for t in range(NOW - 3600, NOW, 34)] + [capstart(NOW - 300)], NOW)[0] is None)
check('a whole-crate head that stopped asking 151 s ago is not counted', m.judge([head(t) for t in range(NOW - 2400, NOW - 150, 34)] + [capstart(NOW - 300)], NOW)[0] is None)
check('a head that has started is not waiting', m.judge(run(NOW - 1920)[:-1] + [capstart(NOW - 300), head(NOW - 10, rc=0)], NOW)[0] is None)
check('five minutes of silence break the run', m.judge([head(t) for t in range(NOW - 2400, NOW - 900, 34)] + [head(t) for t in range(NOW - 500, NOW, 34)] + [capstart(NOW - 300)], NOW)[0] is None)
check('the flag present: not gone, nothing remembered', m.flag_gone(None, True, [], 1000) == (False, None))
check('first look with the flag absent: not gone yet, the time is remembered', m.flag_gone(None, False, [], 1000) == (False, 1000))
check('still absent 19 s later: not yet', m.flag_gone(1000, False, [], 1019) == (False, 1000))
check('still absent 20 s later: gone', m.flag_gone(1000, False, [], 1020) == (True, 1000))
check('absent for 3 s and back (a swap): not gone, and the memory is cleared', m.flag_gone(1000, True, [], 1003) == (False, None))
check('a tripped or fallback file is gone at once, flag present or not', m.flag_gone(None, True, ['SCHED-V3-ON.tripped-x'], 1000)[0] and m.flag_gone(None, False, ['sched-v3-fallback.log'], 1000)[0])
check('the state line counts the rule\'s starts and names the longest head', 'starts by the rule in the last 10 min: 1; whole-crate rows at the head now: 1 (longest 32 min' in m.judge(run(NOW - 1920) + [capstart(NOW - 300)], NOW)[1])
PY
mk() { T=$(mktemp -d); mkdir -p $T/rr $T/st; touch $T/rr/SCHED-V3-ON; printf 'mode on\n' > $T/rr/SCHED-V3-HEAD; export CAPHEAD_RR=$T/rr CAPHEAD_STATE=$T/st CAPHEAD_ENGINE=$H/pick.py
  bash $H/caphead.sh observe t > /dev/null; bash $H/caphead.sh on t > /dev/null; }
log() { python3 -B -c "
import json, sys, time
now = int(time.time()); f = open(sys.argv[1] + '/st/sched-decisions.jsonl', 'w'); rows = []
for t in range(now - int(sys.argv[2]), now, 34): rows.append({'t': t, 'hint': 'l3tl15988 #85988 check-tests-lane', 'rc': 4, 'waiters_ahead': 0})
if sys.argv[3] == 'cap': rows.append({'t': now - 200, 'hint': 'l5g91x15913 #222', 'rc': 0, 'waiters_ahead': 2, 'caphead': {'would_go_on': True}})
for r in sorted(rows, key=lambda x: x['t']): f.write(json.dumps(r) + '\n')
" $T $1 $2; }
run() { python3 -B $H/caphead-watch.py --once > $T/out 2>&1; echo $?; }
mk; log 600 cap; [ "$(run)" = 0 ] && [ "$(head -n 1 $T/rr/SCHED-V3-CAPHEAD)" = "mode on" ] && ok "a whole-crate head ten minutes at the head: no pull, the file stays on" || bad "quiet ($(tail -n 1 $T/out))"
mk; log 2000 cap; [ "$(run)" = 3 ] && [ "$(head -n 1 $T/rr/SCHED-V3-CAPHEAD)" = "mode observe" ] && grep -q 'PULLED.*A:' $T/out && grep -q 'CAPHEAD OBSERVE (confined-head watch pull A' $T/rr/CHANGES.md && ok "pull A: 33 minutes at the head while the rule starts rows: back to observe, one CHANGES line" || bad "pull A ($(tail -n 1 $T/out))"
mk; log 2000 none; [ "$(run)" = 0 ] && [ "$(head -n 1 $T/rr/SCHED-V3-CAPHEAD)" = "mode on" ] && ok "the same wait with no start by the rule: no pull" || bad "no rule start"
mk; log 600 cap; rm $T/rr/SCHED-V3-ON; [ "$(run)" = 0 ] && [ "$(head -n 1 $T/rr/SCHED-V3-CAPHEAD)" = "mode on" ] && ok "the engine's flag absent on ONE look (a swap): no pull" || bad "one look ($(tail -n 1 $T/out))"
mk; log 600 cap; rm $T/rr/SCHED-V3-ON; timeout 60 python3 -B $H/caphead-watch.py --every 2 > $T/out 2>&1; rc=$?
[ $rc = 3 ] && [ "$(head -n 1 $T/rr/SCHED-V3-CAPHEAD)" = "mode observe" ] && grep -q "C: the engine's flag is gone or tripped (rr/SCHED-V3-ON absent for 2[0-9] s)" $T/out && ok "pull C: the engine's flag absent on looks 20 s apart" || bad "pull C ($rc)"
mk; log 600 cap; touch $T/rr/SCHED-V3-ON.tripped-x; [ "$(run)" = 3 ] && [ "$(head -n 1 $T/rr/SCHED-V3-CAPHEAD)" = "mode observe" ] && ok "pull C: a tripped flag file, at once" || bad "tripped"
mk; bash $H/caphead.sh observe t > /dev/null; log 2000 cap; [ "$(run)" = 0 ] && grep -q 'not on' $T/out && ok "the file in observe: the watch ends without touching it" || bad "observe ends"
unset CAPHEAD_RR CAPHEAD_STATE CAPHEAD_ENGINE
[ $fail = 0 ] && echo "CAPHEAD-WATCH-TEST PASS" || { echo "CAPHEAD-WATCH-TEST FAIL"; exit 1; }
