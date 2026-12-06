#!/bin/bash
# callers-test.sh [patched picker file]: every form in which the live scripts call rr/slotpick.sh, run with the engine
# DECIDING through the real hand-over lines (rr/SCHED-V3-ON present), hosts stubbed. One line per form: the call, the
# answer, whether the hand-over lines ACCEPTED the engine's answer or SET THE ENGINE ASIDE, and how many pick lines the
# call left in the ledger (two would mean the engine and the bash picker both started a row).
# The forms are copied from the callers' own lines (file and line in each case; the census is docs/CALLERS.md, made by
# train/bin/callers.py). A caller missing from this list is the failure this test exists to prevent: lane 6 checks it.
# Default picker: the fixed hand-over lines (slotpick.sh.handover2-on-97b3c0d2). Give slotpick.sh.handover-on-97b3c0d2 to
# see today's live file (598d9a4ecd1a): its bare forms are set aside. Exit 0 = every form accepted with one pick line.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
PICKER=${1:-$HERE/../slotpick.sh.handover2-on-97b3c0d2}; ENG=${SCHED_V3_ENGINE:-$HERE/../pick.py}; bad=0; n=0
I1="h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e"; I2="l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g"; LET="b c d"
fresh() { D=$T/$1; mkfix "$D"; for x in $I1; do mk "$D" worker_a $x none; done; for x in $I2; do mk "$D" worker_b $x none; done
  cp "$PICKER" "$D/slotpick.sh"; : > "$D/SCHED-V3-TESTMODE"; : > "$D/PICKER-ORDERED"; export SCHED_V3_ENGINE=$ENG
  sha256sum "$ENG" | cut -d' ' -f1 > "$D/SCHED-V3-ON"; unset SLOTPICK_HOLD_OK SLOTPICK_TAGHINT SLOTPICK_DB SLOTPICK_HEAVY SLOTPICK_WAITER_ID SLOTPICK_FASTPOLL_OK SLOTPICK_KIND; }
# form '<who: file:line>' '<the call as written>' [ledger file name, when the caller names its own]: the call is run by
# `eval` in the fixture dir, twice: in one fixture with the flag removed (the bash picker alone: the expected answer),
# and in a fresh twin with the engine deciding.
form() { local who=$1 call=$2 lname=${3:-ledger} out rc verdict picks ref refrc; n=$((n + 1))
  fresh ref$n; rm -f "$D/SCHED-V3-ON"; ref=$(cd "$D" && eval "$call" 2> "$D/err"); refrc=$?
  fresh f$n; out=$(cd "$D" && eval "$call" 2> "$D/err"); rc=$?
  if [ -e "$D/SCHED-V3-ON" ] && [ ! -e "$D/sched-v3-fallback.log" ]; then verdict=ACCEPTED; else verdict="SET ASIDE ($(cut -d' ' -f3- "$D/sched-v3-fallback.log" 2>/dev/null | cut -c1-70))"; bad=1; fi
  picks=$(grep -cE '^[a-z0-9]{1,2} [0-9]{10}$' "$D/$lname" 2>/dev/null); [ "${picks:-0}" = 1 ] || bad=1
  [ "$verdict" != ACCEPTED ] || { [ "$out" = "$ref" ] && [ "$rc" = "$refrc" ]; } || { verdict="$verdict BUT NOT THE BASH PICKER'S ANSWER"; bad=1; }
  printf '%-58s | %s\n    answer %-4s exit %s | bash alone: %-4s exit %s | %s | pick lines in the ledger: %s\n' "$who" "$call" "'${out}'" "$rc" "'${ref}'" "$refrc" "$verdict" "${picks:-0}"; }
RRp=.    # the callers run in rr/ or name it by an absolute path; here the fixture dir stands for rr/
form '/tmp/lane_six/lp.sh:10, 757 launcher files, lp-pick.ordered.sh:12' 'SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
form 'rr/lp-pick.ordered.sh:20 (the ordered launcher poll)' 'SLOTPICK_WAITER_ID="l5t15000 #85000|4242" SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
form '/tmp/lane_six/placer-r37-*.sh:26 (41 placers)' 'SLOTPICK_ORDERED_FLAG=/nonexistent SLOTPICK_TAGHINT="l5tl15915m #85915" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null'
form 'rr/slotdefault.sh:16,26 (609 queue-X scripts), light row' 'SLOTPICK_TAGHINT="queue-X-gaterow.sh 9d570c945c765a2b2c5a5339a0c9f88d151556b8 cover15000g0dac scripts/x.sh" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null'
form 'rr/slotdefault.sh:16,26, heavy row (cut pre-proof, --all)' 'SLOTPICK_TAGHINT="queue-X-cut33pp.sh abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=1 SLOTPICK_HEAVY=1 bash "$PWD/slotpick.sh" </dev/null'
form 'rr/slotdefault.sh via queue-X-l9union.sh (the union launch)' 'SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 abc" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash "$PWD/slotpick.sh" </dev/null'
form 'rr/slot-mover.py:101, light row, its own ledger' 'SLOTPICK_HEAVY=0 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 bash "$PWD/slotpick.sh" </dev/null' mover-ledger
form 'rr/slot-mover.py:101, heavy row' 'SLOTPICK_HEAVY=1 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 bash "$PWD/slotpick.sh" </dev/null' mover-ledger
form 'rr/slot-mover.py:99-101, a union row with its hint' 'SLOTPICK_HEAVY=0 SLOTPICK_LEDGER="$PWD/mover-ledger" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=0 SLOTPICK_TAGHINT="l9unionc15000-5643b53b" bash "$PWD/slotpick.sh" </dev/null' mover-ledger
form '/var/tmp/lane-nine/union-check.sh:106 (the union probe, letters given)' 'SLOTPICK_TAGHINT="queue-X-l9union.sh 15000 lab" SLOTPICK_DB=0 SLOTPICK_HEAVY=0 bash $RRp/slotpick.sh 1b 1c m u </dev/null'
form 'rr/launch-covers-*.sh:10-11, rr/pp-loop.sh:19 (one host'"'"'s letters)' "bash slotpick.sh $I2 </dev/null"
form 'rr/pp-loop2.sh:40 (heavy, L6_PP_SLOTS unset)' 'SLOTPICK_HEAVY=1 bash slotpick.sh ${L6_PP_SLOTS:-} </dev/null'
form '/tmp/lane_six/postcut-rows-454.sh:30 (a letter list)' 'SLOTPICK_TAGHINT="l5t15000 #85000" SLOTPICK_DB=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh 1c 1d d b e z g p x r 1e j a i c k f s q h 1b y </dev/null'
form '/tmp/lane_six/postcut-heldq.sh:9 (heavy flag, one host)' "SLOTPICK_TAGHINT=\"l5t15000 #85000\" SLOTPICK_DB=1 SLOTPICK_HEAVY=1 SLOTPICK_HOLD_OK=1 bash slotpick.sh $I2 </dev/null"
form '/tmp/lane_six/crall-when-settled2.sh:8, relaunch-t21-special.sh:22, launchlist-t21.sh:23' "SLOTPICK_HOLD_OK=1 bash slotpick.sh $LET </dev/null"
form '/var/tmp/lane-nine/launch-when-free.sh:7 (bare, no hint)' 'SLOTPICK_HOLD_OK=1 bash slotpick.sh'
form '/var/tmp/lane-nine/bvq/tl-waves.sh:74 (the letters as ONE quoted word)' "SLOTPICK_HOLD_OK=1 bash slotpick.sh \"$I1\""
echo; echo "picker under test: $(sha256sum "$PICKER" | cut -c1-12) ($(basename "$PICKER")); engine $(sha256sum "$ENG" | cut -c1-12); $n forms"
[ $bad = 0 ] && echo "CALLERS-TEST: PASS (every form accepted, one pick line each)" || echo "CALLERS-TEST: FAIL"; exit $bad
