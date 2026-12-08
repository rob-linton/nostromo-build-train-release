#!/bin/bash
# test-charge-tripwire-v4.sh: the run-based charge watch, pure pieces and end to end, against temporary folders only.
set -u; H=$(cd "$(dirname "$0")" && pwd); W=$H/charge-tripwire-v4.py; fail=0
ok() { echo "PASS $1"; }; bad() { echo "FAIL $1"; fail=1; }
python3 -B - "$W" <<'PY' || fail=1
import importlib.util, sys
s = importlib.util.spec_from_file_location('w', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
def check(name, cond):
    print(('PASS ' if cond else 'FAIL ') + name)
    if not cond: sys.exit(1)
r = m.Run(96.0)
for t in range(0, 299, 3): r.feed(t, 100.0)
check('a run of 297 s over 96 is not yet 300', r.length() == 297 and r.length() < m.L1_RUN_S)
r.feed(300, 97.0); check('at 300 s it is', r.length() >= m.L1_RUN_S)
r = m.Run(96.0)
for t in range(0, 200, 3): r.feed(t, 120.0)
d = r.feed(201, 96.0); check('a reading AT 96 ends the run (the bar is over 96) and returns start, end, peak', d == (0, 198, 120.0) and r.length() == 0)
for t in range(210, 400, 3): r.feed(t, 120.0)
check('two runs of 198 s and 189 s with one reading at 96 between are never one run of 5 minutes', r.length() == 189)
r5 = m.Run(85.0, True); r5.feed(0, 85.0); r5.feed(180, 85.0); check('the 5-minute bar is AT or over 85', r5.length() == 180)
r5.feed(181, 84.99); check('84.99 ends it', r5.length() == 0)
now = 1000000 * 60.0; t_in = now - 30 * 60
om = {('worker_a', int(now // 60) - i) for i in range(12)}
check('12 host-minutes over is not more than 12', m.minutes_over(om, now, t_in) == 12 and not m.minutes_over(om, now, t_in) > m.MIN_OVER)
om.add(('worker_b', int(now // 60) - 3)); check('13 is', m.minutes_over(om, now, t_in) > m.MIN_OVER)
om2 = {('worker_a', int(now // 60) - 40 - i) for i in range(20)}
check('minutes before the file went in are not counted', m.minutes_over(om2, now, t_in) == 0)
om3 = {('worker_a', int(now // 60) - 121 - i) for i in range(20)}
check('minutes older than the window are not counted', m.minutes_over(om3, now, now - 400 * 60) == 0)
e = [('worker_a', now - 3000, now - 2960, 101.0), ('worker_b', now - 600, now - 571, 99.0)]
check('two runs, one of only 29 s: the light-line step is not due', not m.soft_due(e, now))
e[1] = ('worker_b', now - 600, now - 570, 99.0); check('two runs of 30 s or more inside an hour: due', m.soft_due(e, now))
e[0] = ('worker_a', now - 3700, now - 3660, 101.0); check('one of them over an hour old: not due', not m.soft_due(e, now))
txt = '# c\n10 check-tests-lane\n4 check-consumer   # covers\n6 l9union\n4 [[:space:]]l[0-9](t|tg)[0-9]\n40 x\n'
new, n = m.lighten(txt)
check('lighten changes exactly the lines at 4, not 40 or a comment', n == 2 and new.count('\n6 ') == 3 and '\n40 x' in new and '10 check-tests-lane' in new)
check('the flag present: not gone, nothing remembered', m.flag_gone(None, True, [], 1000) == (False, None))
check('first look with the flag absent: not gone yet, the time is remembered', m.flag_gone(None, False, [], 1000) == (False, 1000))
check('still absent 19 s later: not yet', m.flag_gone(1000, False, [], 1019) == (False, 1000))
check('still absent 20 s later: gone', m.flag_gone(1000, False, [], 1020) == (True, 1000))
check('absent for 3 s and back (a swap): not gone, and the memory is cleared', m.flag_gone(1000, True, [], 1003) == (False, None))
check('a tripped or fallback file is gone at once, flag present or not', m.flag_gone(None, True, ['SCHED-V3-ON.tripped-x'], 1000)[0] and m.flag_gone(None, False, ['sched-v3-fallback.log'], 1000)[0])
h = {'worker_a': [(now - 300 + i * 10, 11.0) for i in range(31)]}
check('pressure over 10% on every reading across five minutes trips', m.judge_psi(h, now) is not None)
h['worker_a'][15] = (h['worker_a'][15][0], 9.9); check('one reading at 9.9 inside them does not', m.judge_psi(h, now) is None)
PY
# end to end: <name> <python that appends lines, given T (temp folder) and now> <expected exit> <expected state grep>
e2e() {
  local name=$1 feed=$2 want=$3 expect=$4 T; T=$(mktemp -d); mkdir -p $T/rr $T/st
  : > $T/st/sched-decisions.jsonl; : > $T/st/load-spikes.log; touch $T/rr/SCHED-V3-ON
  CHARGE_TRIPWIRE_RR=$T/rr CHARGE_TRIPWIRE_STATE=$T/st timeout 40 python3 -B $W 0.01 > $T/out 2>&1 & local pid=$!
  sleep 1.5; printf '10 check-tests-lane\n4 check-consumer\n4 [[:space:]]l[0-9]t[0-9]\n' > $T/rr/.new; [ -z "${BACKDATE:-}" ] || touch -d "@$(( $(date +%s) - BACKDATE ))" $T/rr/.new; mv $T/rr/.new $T/rr/PICK-CHARGE-BY-KIND; sleep 2.5
  python3 -B -c "$feed" $T; wait $pid; local rc=$?
  if [ $rc = "$want" ] && eval "$expect"; then ok "$name"; else bad "$name (exit $rc; $(tail -n 2 $T/out | cut -c1-200))"; fi
}
LINE='import sys, json, time; T = sys.argv[1]; now = int(time.time()); f = open(T + "/st/sched-decisions.jsonl", "a")
def d(t, l1=None, l5=50.0, psi=1.0, host="worker_a"):
    r = {"t": t, "loads": {host: l5}, "psi": {host: [0.0, psi, 0.0]}}
    if l1 is not None: r["place"] = {"hosts": {host: {"load1": l1}}}
    f.write(json.dumps(r) + "\n")
'
e2e "a 1-minute load over 96 for 300 s running takes the file out" "$LINE
for t in range(now - 303, now + 1, 3): d(t, 105.0)
f.close()" 0 '[ ! -e $T/rr/PICK-CHARGE-BY-KIND ] && ls $T/rr | grep -q withdrawn && grep -q "(a) the 1-minute load" $T/rr/CHANGES.md'
e2e "118 s over 96 with a peak of 134 (the 7 Dec spike) leaves the file in and records the run" "$LINE
for t in range(now - 200, now - 82, 2): d(t, 134.0)
d(now - 80, 90.0); f.close(); time.sleep(4)" 7 '[ -e $T/rr/PICK-CHARGE-BY-KIND ] && grep -q "\"seconds\": 116" $T/st/charge-runs.jsonl && ! grep -q WITHDRAWN $T/out'
e2e "one reading of 150 leaves the file in (the single-reading bar is gone)" "$LINE
d(now - 5, 150.0); d(now - 3, 80.0); f.close(); time.sleep(4)" 7 '[ -e $T/rr/PICK-CHARGE-BY-KIND ] && ! grep -q WITHDRAWN $T/out'
e2e "the 5-minute load at or over 85 for 180 s running takes the file out" "$LINE
for t in range(now - 183, now + 1, 3): d(t, None, 85.0)
f.close()" 0 '[ ! -e $T/rr/PICK-CHARGE-BY-KIND ] && grep -q "(c) the 5-minute load" $T/rr/CHANGES.md'
BACKDATE=3600 e2e "13 host-minutes over 96, none of them a run of any length, takes the file out" "$LINE
for i in range(13):
    t = now - 3000 + i * 180; d(t, 100.0); d(t + 2, 50.0)
f.close()" 0 '[ ! -e $T/rr/PICK-CHARGE-BY-KIND ] && grep -q "(b) a host over 96 in 13 of the last 240 host-minutes" $T/rr/CHANGES.md'
BACKDATE=3600 e2e "12 such host-minutes leave the file in" "$LINE
for i in range(12):
    t = now - 3000 + i * 180; d(t, 100.0); d(t + 2, 50.0)
f.close(); time.sleep(4)" 7 '[ -e $T/rr/PICK-CHARGE-BY-KIND ] && ! grep -q WITHDRAWN $T/out'
e2e "two runs over 96 of 30 s or more inside an hour move the light lines 4 to 6 and leave the file in" "$LINE
for t in range(now - 900, now - 868, 2): d(t, 99.0)
d(now - 866, 60.0)
for t in range(now - 400, now - 368, 2): d(t, 101.0, host='worker_b')
d(now - 366, 60.0, host='worker_b'); f.close(); time.sleep(5)" 7 '[ -e $T/rr/PICK-CHARGE-BY-KIND ] && [ "$(grep -c "^6 " $T/rr/PICK-CHARGE-BY-KIND)" = 2 ] && [ "$(grep -c "^4 " $T/rr/PICK-CHARGE-BY-KIND)" = 0 ] && grep -q "light lines 4 -> 6" $T/rr/CHANGES.md && ! grep -q WITHDRAWN $T/out'
e2e "the engine flag absent for 3 s and back (an engine swap): the watch goes on and says so" "import sys, os, time; f = sys.argv[1] + '/rr/SCHED-V3-ON'; os.remove(f); time.sleep(3); open(f, 'w').close(); time.sleep(4)" 7 '[ -e $T/rr/PICK-CHARGE-BY-KIND ] && grep -q "the engine flag is absent: watching on" $T/out && grep -q "the engine flag is back after" $T/out && ! grep -q "^.* EXIT" $T/out'
e2e "the engine flag absent for over 20 s ends the watch without touching the file" "import sys, os, time; os.remove(sys.argv[1] + '/rr/SCHED-V3-ON'); time.sleep(23)" 5 '[ -e $T/rr/PICK-CHARGE-BY-KIND ] && grep -q "EXIT: the engine flag has gone while the file is in (rr/SCHED-V3-ON absent for 2[0-9] s)" $T/out'
e2e "a tripped flag file ends the watch at once" "import sys, time; open(sys.argv[1] + '/rr/SCHED-V3-ON.tripped-20261208', 'w').close(); time.sleep(3)" 5 '[ -e $T/rr/PICK-CHARGE-BY-KIND ] && grep -q "EXIT: the engine flag has gone while the file is in (SCHED-V3-ON.tripped-20261208)" $T/out'
e2e "the file going by another hand ends the watch" "import sys, os, time; os.remove(sys.argv[1] + '/rr/PICK-CHARGE-BY-KIND'); time.sleep(3)" 4 'true'
[ $fail = 0 ] && echo "CHARGE-TRIPWIRE-V4-TEST PASS" || { echo "CHARGE-TRIPWIRE-V4-TEST FAIL"; exit 1; }
