#!/bin/bash
# floor-watch-test.sh: the floor watch's three pulls and its two non-pulls, against a temporary folder (never the live rr).
set -u; H=$(cd "$(dirname "$0")/.." && pwd); T=$(mktemp -d); export FLOOR_RR=$T FLOOR_ENGINE=$H/pick.py; now=$(date +%s); fail=0
ok() { echo "PASS $1"; }; bad() { echo "FAIL $1"; fail=1; }
w() { printf '%s |1\t%s\t%s\t%s\t1\t%s\t%s  \n' "$1" "$2" "$3" "$now" "$now" "$1" >> $T/slotpick-waiters.tsv; }   # label class enqueued
fresh() { rm -f $T/slotpick-waiters.tsv $T/slotpick-recent.txt $T/SCHED-V3-FLOOR $T/SCHED-V3-ON.tripped; : > $T/slotpick-waiters.tsv; : > $T/slotpick-recent.txt; touch $T/SCHED-V3-ON; bash $H/floor.sh observe t >/dev/null; bash $H/floor.sh on t >/dev/null; }
run() { python3 -B $H/floor-watch.py --once > $T/out 2>&1; echo $?; }
fresh; w rowa 2 $((now - 600)); w rowb 5 $((now - 9000)); [ "$(run)" = 0 ] && [ "$(head -n 1 $T/SCHED-V3-FLOOR)" = "mode on" ] && ok "a quiet queue: no pull, the file stays on" || bad "quiet queue"
fresh; w rel 1 $((now - 700)); [ "$(run)" = 0 ] && [ "$(head -n 1 $T/SCHED-V3-FLOOR)" = "mode on" ] && ok "a class 1 row over 10 minutes with NO floor start made: no pull" || bad "class 1 without floor starts"
fresh; w rel 1 $((now - 700)); echo "# $((now - 100)) FLOOR rowb" >> $T/slotpick-recent.txt; [ "$(run)" = 3 ] && [ "$(head -n 1 $T/SCHED-V3-FLOOR)" = "mode observe" ] && grep -q 'PULLED.*A:' $T/out && ok "pull A: a class 1 row over 10 minutes while floor starts are made" || bad "pull A"
fresh; w rel 0 $((now - 500)); echo "# $((now - 100)) FLOOR rowb" >> $T/slotpick-recent.txt; [ "$(run)" = 0 ] && ok "a class 0 row under 10 minutes: no pull" || bad "class 0 under 10"
fresh; w lifted 2 $((now - 7300)); [ "$(run)" = 0 ] && grep -q 'not counted' $T/out && ok "a class 2 row already over 60 minutes when first seen is not counted (lifted by hand)" || bad "lifted row"
fresh; w c2 2 $((now - 3550)); python3 -B - <<PY > $T/out 2>&1; rc=$?
import importlib.util, os, time
s = importlib.util.spec_from_file_location('fw', '$H/floor-watch.py'); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
seen = {}; now = int(time.time())
a = m.check(now, seen)[0]; b = m.check(now + 100, seen)[0]
print(a, '|', b); raise SystemExit(0 if a is None and b and b.startswith('B:') else 1)
PY
[ $rc = 0 ] && ok "pull B: a class 2 row seen under 60 minutes that then passes 60" || bad "pull B ($(cat $T/out | tail -n 1))"
fresh; rm $T/SCHED-V3-ON; [ "$(run)" = 0 ] && [ "$(head -n 1 $T/SCHED-V3-FLOOR)" = "mode on" ] && grep -q "flag is absent" $T/out && ok "the engine's flag absent on ONE look (an engine swap takes it away for seconds): no pull, the file stays on" || bad "one look"
fresh; rm $T/SCHED-V3-ON; timeout 60 python3 -B $H/floor-watch.py --every 2 > $T/out 2>&1; rc=$?
[ $rc = 3 ] && [ "$(head -n 1 $T/SCHED-V3-FLOOR)" = "mode observe" ] && grep -q "PULLED.*C: the engine's flag is gone or tripped (rr/SCHED-V3-ON absent for 2[0-9] s)" $T/out && ok "pull C: the engine's flag absent on looks 20 s apart" || bad "pull C ($rc; $(tail -n 1 $T/out))"
fresh; rm $T/SCHED-V3-ON; ( sleep 5; touch $T/SCHED-V3-ON; sleep 9; bash $H/floor.sh observe t > /dev/null ) & timeout 60 python3 -B $H/floor-watch.py --every 2 > $T/out 2>&1; rc=$?; wait
[ $rc = 0 ] && ! grep -q PULLED $T/out && grep -q "not on: nothing to watch" $T/out && ok "the flag absent for 5 s and back: no pull (the watch ran on until the file was put to observe by hand)" || bad "flag back ($rc; $(tail -n 2 $T/out | head -n 1))"
fresh; touch $T/SCHED-V3-ON.tripped-x; [ "$(run)" = 3 ] && [ "$(head -n 1 $T/SCHED-V3-FLOOR)" = "mode observe" ] && ok "pull C: a tripped flag file, at once" || bad "tripped"
fresh; bash $H/floor.sh observe t >/dev/null; [ "$(run)" = 0 ] && grep -q 'not on' $T/out && ok "the file in observe: the watch ends without touching it" || bad "observe ends"
grep -c 'FLOOR' $T/CHANGES.md | sed 's/^/CHANGES lines written in the temp folder: /'
[ $fail = 0 ] && echo "FLOOR-WATCH-TEST PASS" || { echo "FLOOR-WATCH-TEST FAIL"; exit 1; }
