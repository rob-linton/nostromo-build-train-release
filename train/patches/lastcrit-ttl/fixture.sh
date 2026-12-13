#!/bin/bash
# fixture.sh <slotpick file> (L6 13 Dec; XO order: the anti-starvation demotion must EXPIRE; the observer reads rr/CHANGES).
# Same stub harness as ../crit-pace-trial/fixture.sh (fixture homes, a stub bh.sh, .slotpick-hostload loads; nothing launched).
# Each case: CRIT-PACE trial on, load5 95/95 (an ordinary row is refused by LOAD-HOLD 90, a CRIT one may start under the trial's
# bar of 100), one ordinary class-5 waiter at the head (live pid, seen now), then a CRIT picker arrives.
#  (a) last-crit = 1, 300 s old: the demotion has expired, so the CRIT row picks.             (FAILS on the pre-fix file)
#  (b) last-crit = 1, 30 s old : still demoted, the ordinary head goes first, the CRIT row WAITs.
#  (c) last-crit = 0           : no demotion; the CRIT row picks as before.
#  (d) SLOTPICK_LASTCRIT_TTL=20 with a 30 s old critical start: expired, picks (the knob works).
#  (e) a malformed stamp ("soon 1"): treated as old, picks (never an arithmetic error).
set -u
SP=${1:?usage: fixture.sh <slotpick file>}
mkdir -p /tmp/lane_six/lastcrit-fx; T=$(mktemp -d /tmp/lane_six/lastcrit-fx/fx.XXXX); ALIVE=; trap '[ -n "$ALIVE" ] && kill $ALIVE 2>/dev/null; rm -rf "${T:?}"' EXIT
sleep 900 & ALIVE=$!
pass=0; fail=0; FAILED=
ok() { if eval "$3"; then pass=$((pass + 1)); echo "PASS $1 $2"; else fail=$((fail + 1)); FAILED="$FAILED $1"
  echo "FAIL $1 $2 (out='${out:-}' rc=${rc:-} err=$(tail -n 2 "$D/err" 2>/dev/null | tr '\n' ' ' | cut -c1-300))"; fi; }
for h in worker_a worker_b; do mkdir -p "$T/fix/$h/locks"; for x in b c 9 4; do mkdir -p "$T/fix/$h/review_lane-$x/remote-target-l6/debug/deps"; done; done
printf '#!/bin/bash\nHOME=$FIX/$1 bash -c "$3"\n' > "$T/bh.sh"
hl() { echo "HOSTLOAD $2 96 2 $2" > "$T/fix/$1/.slotpick-hostload"; }
export SLOTPICK_BH="$T/bh.sh" FIX="$T/fix" SLOTPICK_COLD_MIN=0 SLOTPICK_COLD_MIN_WORKER_B=0 SLOTPICK_WAITER_PID=$ALIVE SLOTPICK_HOLD_OK=1
unset SLOTPICK_CRIT SLOTPICK_CRITPACE_FILE SLOTPICK_CRITPACE_LOG SLOTPICK_CRITPACE_STATE SLOTPICK_HOST_GAP_S SLOTPICK_PICK_CHARGE SLOTPICK_LEDGER SLOTPICK_TIMING SLOTPICK_LASTCRIT SLOTPICK_LASTCRIT_TTL SLOTPICK_WAITERS SLOTPICK_CLASS_DIR
# case <dir> <last-crit line>: fresh picker dir, trial on, loads 95/95, one ordinary head waiting 60 s
setup() { D=$1; rm -rf "$D"; mkdir -p "$D"; cp "$SP" "$D/slotpick.sh"; echo 90 > "$D/LOAD-HOLD"; touch "$D/PICKER-ORDERED" "$D/ledger"
  local now; now=$(date +%s); printf '# trial file (fixture)\nuntil %s\n' $((now + 3600)) > "$D/CRIT-PACE-TRIAL"; hl worker_a 95.0; hl worker_b 95.0
  printf 'ord1\t5\t%s\t%s\t%s\t%s\tl6one16101 #86101\n' $((now - 60)) "$now" "$ALIVE" "$now" > "$D/slotpick-waiters.tsv"
  [ -n "$2" ] && echo "$2" > "$D/slotpick-last-crit"; }
call() { out=$(cd "$D" && env SLOTPICK_LEDGER="$D/ledger" SLOTPICK_WAITER_ID=crit1 SLOTPICK_TAGHINT="l6one16102 #86102" SLOTPICK_CRIT=1 "$@" bash "$D/slotpick.sh" b c 9 4 2>"$D/err"); rc=$?; }
picked() { [ "$rc" = 0 ] && [[ " b c 9 4 " == *" $out "* ]]; }
waited() { ! picked && grep -q "WAIT: head is ord1" "$D/err"; }
now=$(date +%s)
setup "$T/a" "$((now - 300)) 1 lane_six16100 #86100"; call
ok a "last-crit=1 300 s old, ordinary head refused by load 95, crit waiter: the CRIT row picks" 'picked'
setup "$T/b" "$((now - 30)) 1 lane_six16100 #86100"; call
ok b "last-crit=1 30 s old: the ordinary head still goes first (CRIT WAITs, demoted)" 'waited && grep -q "the last start was critical" "$D/err"'
setup "$T/c" "$((now - 30)) 0 lane_six16100 #86100"; call
ok c "last-crit=0: no demotion, the CRIT row picks (unchanged)" 'picked'
setup "$T/d" "$((now - 30)) 1 lane_six16100 #86100"; call SLOTPICK_LASTCRIT_TTL=20
ok d "SLOTPICK_LASTCRIT_TTL=20, last critical start 30 s old: expired, picks" 'picked'
setup "$T/e" "soon 1 lane_six16100"; call
ok e "malformed stamp: treated as old, picks, no arithmetic error" 'picked && ! grep -qi "syntax error\|arithmetic" "$D/err"'
echo "RESULT file=$SP pass=$pass fail=$fail${FAILED:+ failed:$FAILED}"
[ "$fail" = 0 ]
