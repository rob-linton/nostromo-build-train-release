#!/bin/bash
# load1-watch-test.sh: the 1-minute-start watch's pulls and non-pulls: the pure bar on made-up readings, then the real
# program against a temporary folder (a rule file, a sampler log, the switch tool), where a pull must leave the file in
# observe with one CHANGES line. Nothing live is read or written. Exit 0 = every case as expected.
set -u; H=$(cd "$(dirname "$0")/.." && pwd); fail=0
python3 -B - "$H/load1-watch.py" <<'PY' || fail=1
import importlib.util, sys
s = importlib.util.spec_from_file_location('w', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
def check(name, cond):
    print(('PASS ' if cond else 'FAIL ') + name)
    if not cond: sys.exit(1)
NOW = 1796780000; ON = NOW - 1200
calm = lambda h=None: [(t, 60.0) for t in range(NOW - 600, NOW, 35)]
def with_run(vals, end=NOW - 20, step=35):
    """a calm host whose last len(vals) readings before `end` are vals"""
    base = [(t, 60.0) for t in range(NOW - 900, end - step * len(vals), step)]
    return base + [(end - step * (len(vals) - 1 - i), v) for i, v in enumerate(vals)] + [(NOW - 5, 70.0)]
J = lambda i1, i2=None, since=ON: m.judge({'worker_a': i1, 'worker_b': i2 if i2 is not None else calm()}, since, NOW)
check('both hosts calm: no pull, and the state names both loads', J(calm())[0] is None and 'worker_a 1-minute load' in J(calm())[1] and 'worker_b' in J(calm())[1])
check('three consecutive readings over 96 spanning 70 s: pull A, naming the host, the span and the peak', (J(with_run([99.0, 108.0, 97.5]))[0] or '').startswith('A: worker_a ran over its 96 cores for 70 s on 3 consecutive readings') and 'peak 108.0' in J(with_run([99.0, 108.0, 97.5]))[0])
check('two readings over 96 spanning 35 s: under 60 s, no pull', J(with_run([99.0, 108.0]))[0] is None)
check('one reading over 96, however high: not a run', J(with_run([700.0]))[0] is None)
check('two readings spanning exactly 60 s: a run of 60 s pulls', (J(with_run([99.0, 99.0], step=60))[0] or '').startswith('A:'))
check('two readings spanning 59 s: no pull', J(with_run([99.0, 99.0], step=59))[0] is None)
check('exactly 96 is not over: 97, 96, 97 is two single readings, no pull', J(with_run([97.0, 96.0, 97.0]))[0] is None)
check('over, a reading under, over again: two short runs, not one of 105 s', J(with_run([99.0, 99.0, 80.0, 99.0, 99.0]))[0] is None)
check('the run on the other host pulls too and names it', (J(calm(), with_run([99.0, 108.0, 97.5]))[0] or '').startswith('A: worker_b '))
check('a run that ended BEFORE the rule went on is not the rule\'s: no pull', J(with_run([99.0, 108.0, 97.5], end=NOW - 400), since=NOW - 300)[0] is None)
check('a run that began before the rule went on and ended after it: pull', (J(with_run([99.0, 108.0, 97.5], end=NOW - 280), since=NOW - 300)[0] or '').startswith('A:'))
check('a host with no reading for over 180 s: pull B (blind)', (J([(NOW - 181, 60.0)])[0] or '').startswith('B: no load reading for worker_a'))
check('a reading exactly 180 s old is not blind', J([(NOW - 180, 60.0)])[0] is None)
check('a host with no readings at all: pull B', (m.judge({'worker_a': calm()}, ON, NOW)[0] or '').startswith('B: no load reading for worker_b'))
check('runs(): the stretches of consecutive readings over the cores', m.runs([(1, 50.0), (2, 97.0), (3, 99.0), (4, 96.0), (5, 120.0)]) == [(2, 3, 99.0, 2), (5, 5, 120.0, 1)])
g = m.flag_gone
check('flag present: not gone', g(None, True, [], 100) == (False, None))
check('flag absent on the first look: not gone yet', g(None, False, [], 100) == (False, 100))
check('flag absent 19 s later: not gone', g(100, False, [], 119) == (False, 100))
check('flag absent 20 s later: gone', g(100, False, [], 120) == (True, 100))
check('a tripped file: gone at once', g(None, True, ['SCHED-V3-ON.tripped-x'], 100)[0] is True)
PY
# the real program in a temporary folder
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir -p "$T/rr" "$T/st"; cp "$H/pick.py" "$T/pick.py"
export LOAD1_RR=$T/rr LOAD1_STATE=$T/st LOAD1_ENGINE=$T/pick.py; : > "$T/rr/CHANGES.md"; : > "$T/rr/SCHED-V3-ON"
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 ($(tail -n 2 "$T/out" | tr '\n' '|' | cut -c1-300))"; fail=1; fi; }
line() { echo "$(date -u -d "@$(( NOWS - $1 ))" +%FT%TZ) $2 LOAD $3 60.00 60.00 PSI 0 0"; }   # NOWS: one clock reading for a whole log
log() { NOWS=$(date +%s); : > "$T/st/load-spikes.log"; for a in 140 105 70 35 5; do line $a worker_a "$1"; line $a worker_b "$2"; done >> "$T/st/load-spikes.log"; }
# on <minutes ago>: the rule switched on, its file dated that long ago (a run counts only if it ended after the rule went on)
on() { bash "$H/load1.sh" on test > /dev/null; touch -d "-${1:-10} minutes" "$T/rr/SCHED-V3-LOAD1"; }
bash "$H/load1.sh" observe test > /dev/null; on
log 60.0 60.0; python3 -B "$H/load1-watch.py" --once > "$T/out" 2>&1; rc=$?
ok 'on, both hosts calm: the watch says so and leaves the rule on (exit 0)' '[ $rc = 0 ] && grep -q " on; worker_a 1-minute load 60" "$T/out" && [ "$(head -n 1 "$T/rr/SCHED-V3-LOAD1")" = "mode on" ]'
log 60.0 101.0; n=$(wc -l < "$T/rr/CHANGES.md"); python3 -B "$H/load1-watch.py" --once > "$T/out" 2>&1; rc=$?
ok 'on, worker_b over 96 on every reading for 135 s: pulled back to observe, exit 3, one CHANGES line naming the watch and the run' \
  '[ $rc = 3 ] && grep -q "PULLED THE 1-MINUTE START BACK TO OBSERVE: A: worker_b ran over its 96 cores for 135 s" "$T/out" && [ "$(head -n 1 "$T/rr/SCHED-V3-LOAD1")" = "mode observe" ] && [ "$(wc -l < "$T/rr/CHANGES.md")" = $((n + 1)) ] && tail -n 1 "$T/rr/CHANGES.md" | grep -q "LOAD1 OBSERVE (1-minute-start watch pull A: worker_b"'
on 0; log 60.0 101.0; python3 -B "$H/load1-watch.py" --once > "$T/out" 2>&1; rc=$?
ok 'the same run with the rule switched on only this second: the run ended before the rule, no pull (exit 0)' '[ $rc = 0 ] && [ "$(head -n 1 "$T/rr/SCHED-V3-LOAD1")" = "mode on" ]'
bash "$H/load1.sh" observe test > /dev/null; python3 -B "$H/load1-watch.py" --once > "$T/out" 2>&1; rc=$?
ok 'the file in observe: nothing to watch, the watch ends (exit 0)' '[ $rc = 0 ] && grep -q "is observe, not on" "$T/out"'
on; : > "$T/st/load-spikes.log"; python3 -B "$H/load1-watch.py" --once > "$T/out" 2>&1; rc=$?
ok 'on, and the sampler log is empty: pulled (blind), exit 3' '[ $rc = 3 ] && grep -q "B: no load reading for worker_a" "$T/out" && [ "$(head -n 1 "$T/rr/SCHED-V3-LOAD1")" = "mode observe" ]'
on; log 60.0 60.0; : > "$T/rr/SCHED-V3-ON.tripped-20261209T000000Z"; python3 -B "$H/load1-watch.py" --once > "$T/out" 2>&1; rc=$?
ok 'on, and a tripped flag file: pulled, exit 3' '[ $rc = 3 ] && grep -q "C: the engine.s flag is gone or tripped" "$T/out" && [ "$(head -n 1 "$T/rr/SCHED-V3-LOAD1")" = "mode observe" ]'
# the wrapper keeps it up: watch-run.sh reads the file's FIRST line, which load1.sh writes as "mode on"
rm -f "$T/rr/SCHED-V3-ON.tripped-20261209T000000Z"; bash "$H/load1.sh" on test > /dev/null
ok 'the rule file written by load1.sh starts with the line the wrapper looks for' '[ "$(head -n 1 "$T/rr/SCHED-V3-LOAD1")" = "mode on" ]'
[ $fail = 0 ] && echo "LOAD1-WATCH-TEST: PASS" || echo "LOAD1-WATCH-TEST: FAIL"; exit $fail
