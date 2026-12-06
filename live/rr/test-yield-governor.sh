#!/bin/bash
# test-yield-governor.sh [governor] (L6 5 Dec 19:1xZ): the governor bounds the launchers' yield to covers. Temp dir only; the
# REAL lp.sh pick() runs with a stub slotpick.sh that records each call. Short phases: cover 4 s, open 6 s, tick 1 s, yield 1 s.
GV=${1:-$(cd "$(dirname "$0")" && pwd)/yield-governor.sh}; LP=${LP:-/tmp/lane_six/lp.sh}; T=$(mktemp -d); bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=$((bad+1)); fi; }
mkdir -p $T/launch; cd $T
printf '#!/bin/bash\necho "$(date +%%s) $SLOTPICK_TAGHINT" >> %s/calls; echo q\n' "$T" > slotpick.sh
okhead() { return 0; }; . "$LP"
gv() { env LPG_DIR=$T/launch LPG_FRESH_S=4 LPG_OPEN_S=6 LPG_TICK_S=1 LPG_LOG=$T/gv.log "$@" bash "$GV" & GP=$!; }
# 1. control: a fresh wait file and NO governor -> the launcher never picks in 25 s (the starvation)
: > $T/launch/.autocover-wait-1-aaaaaaaa
( LP_YIELD_S=1 LP_WAITDIR=$T/launch timeout 25 bash -c "cd $T; okhead() { return 0; }; . $LP; pick t1 1 0" > $T/p1 2>/dev/null ); ok "1 control: fresh wait file, no governor: no pick in 25 s" '[ ! -s $T/p1 ] && [ ! -e $T/calls ]'
# 2. with the governor: the same launcher picks within one cycle + one yield (<= 12 s)
rm -f $T/calls; gv; t0=$(date +%s)
( cd $T; LP_YIELD_S=1 LP_WAITDIR=$T/launch timeout 25 bash -c "okhead() { return 0; }; . $LP; pick t2 2 0" > $T/p2 2>/dev/null ); t1=$(date +%s)
ok "2 governor: the launcher picks (slot q) within 12 s despite the fresh cover file" '[ "$(cat $T/p2)" = q ] && [ $((t1 - t0)) -le 12 ]'
# 3. every launcher slotpick call happened in an OPEN phase (cover window: launchers yield, covers pick first)
ok "3 no launcher call in a cover window" '[ -s $T/calls ] && awk "{ if ((\$1 % 10) < 4) bad=1 } END { exit bad }" $T/calls'
# 4. in a cover window the wait file is back under its own name with its original mtime; in an open window it is paused
for i in $(seq 1 30); do [ $(( $(date +%s) % 10 )) -ge 5 ] && break; sleep 0.3; done; sleep 1.2
ok "4a open window: the wait file is paused" '[ ! -e $T/launch/.autocover-wait-1-aaaaaaaa ] && [ -e $T/launch/.autocover-paused-1-aaaaaaaa ]'
for i in $(seq 1 40); do [ $(( $(date +%s) % 10 )) -lt 3 ] && [ $(( $(date +%s) % 10 )) -ge 1 ] && break; sleep 0.3; done; sleep 1.2
ok "4b cover window: the wait file is restored" '[ -e $T/launch/.autocover-wait-1-aaaaaaaa ] && [ ! -e $T/launch/.autocover-paused-1-aaaaaaaa ]'
# 5. a paused file older than the yield horizon is dropped, not restored; a fresh one is restored
touch -d '30 minutes ago' $T/launch/.autocover-wait-1-aaaaaaaa; : > $T/launch/.autocover-wait-2-bbbbbbbb
for i in $(seq 1 60); do [ -e $T/launch/.autocover-paused-2-bbbbbbbb ] && break; sleep 0.3; done
for i in $(seq 1 60); do [ -e $T/launch/.autocover-wait-2-bbbbbbbb ] && break; sleep 0.3; done
ok "5 an old paused file is dropped, a fresh one comes back" '[ ! -e $T/launch/.autocover-wait-1-aaaaaaaa ] && [ ! -e $T/launch/.autocover-paused-1-aaaaaaaa ] && [ -e $T/launch/.autocover-wait-2-bbbbbbbb ]'
# 6. a second copy refuses (one copy); TERM restores every paused file
env LPG_DIR=$T/launch LPG_LOG=$T/gv.log bash "$GV" > $T/second 2>&1; ok "6a a second copy exits 75" 'grep -q "another copy runs" $T/second'
for i in $(seq 1 60); do [ -e $T/launch/.autocover-paused-2-bbbbbbbb ] && break; sleep 0.3; done; kill -TERM $GP; wait $GP 2>/dev/null
ok "6b TERM in an open window restores the paused file" '[ -e $T/launch/.autocover-wait-2-bbbbbbbb ] && ! ls $T/launch/.autocover-paused-* >/dev/null 2>&1 && grep -q STOP $T/gv.log'
cd /; rm -rf "${T:?}"; echo "TEST-YIELD-GOVERNOR $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
