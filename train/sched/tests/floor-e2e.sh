#!/bin/bash
# floor-e2e.sh: the class floor (rr/SCHED-V3-FLOOR) through the picker's real interface, on a stub fixture (no ssh):
# the engine shim, real files, the real ledger, waiter file and decision log; then through the hand-over lines of the
# patched bash picker, deciding and in shadow. Everything lives in a temp dir. Exit 0 = PASS.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out='${out:-}' rc=${rc:-} err: $(tr '\n' '|' < "$T/err" | cut -c1-300))"; bad=1; fi; }
mkfix "$T"; cp "$HERE/../slotpick.sh" "$T/slotpick.sh"; for x in b c; do mk "$T" worker_a $x none; done; for x in 9 4; do mk "$T" worker_b $x none; done
: > "$T/PICKER-ORDERED"; echo 5 > "$T/TL-CAP"
for h in worker_a worker_b; do printf 'TLCOUNT 0\nHOSTLOAD 20.0 96 2 20.0\n' > "$T/fix/$h/.slotpick-hostload"; done
export SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " SLOTPICK_HOLD_OK=1 SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0
export SLOTPICK_WAITER_ID=me SLOTPICK_WAITER_PID=$$ SLOTPICK_TAGHINT='cover1 #555'
export SCHED_V3_ENGINE="$HERE/../pick.py"   # the engine beside this test, not the one the shim names by default
ask() { out=$(bash "$T/slotpick.sh" b c 9 4 2> "$T/err"); rc=$?; }
# q <my wait s> <head class> <ledger starts>: this caller (class 5) has waited <my wait>; a head of <class> arrived 60 s ago
# and asked 3 s ago; the ledger holds <starts> ordinary starts
q() { now=$(date +%s); : > "$T/decisions.jsonl"; : > "$T/ledger"; i=0; while [ $i -lt $3 ]; do echo "b $((now - 400 + i))" >> "$T/ledger"; i=$((i + 1)); done
  printf 'hd\t%s\t%s\t%s\t%s\t0\tl5g91x15913 #222\nme\t5\t%s\t%s\t%s\t0\tcover1 #555\n' "$2" $((now - 60)) $((now - 3)) $$ $((now - $1)) $((now - 30)) $$ > "$T/w.tsv"; }
last() { tail -n 1 "$T/decisions.jsonl"; }
q 7300 2 2; ask
ok 'no file, a class 5 row past two hours behind a class 2 head: WAIT, as today; nothing about the rule is logged' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "\"floor\": null"'
printf 'mode observe\n' > "$T/SCHED-V3-FLOOR"; q 7300 2 2; ask
ok 'observe: the same answer, and the log line says this row is the floor row and would have gone on' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "\"would_go_on\": true" && last | grep -q "\"row\": \"me\"" && ! grep -q "FLOOR" "$T/ledger"'
printf 'mode on\n' > "$T/SCHED-V3-FLOOR"; q 7300 2 2; ask
ok 'on, two ordinary starts since the last floor start: the row starts; the ledger carries the turn line, its start, then the FLOOR mark; the head keeps its line' \
  '[ $rc = 0 ] && [ -n "$out" ] && grep -q "FLOOR-TURN: me (waiting 73[0-9][0-9]s) takes the 1-in-3 start ahead of 1 better-ranked waiter(s); head is hd" "$T/ledger" && [ "$(grep -A1 "^$out [0-9]*$" "$T/ledger" | tail -n 1 | cut -d" " -f1,3,4)" = "# FLOOR me" ] && [ "$(grep -c "^# [0-9]* FLOOR me$" "$T/ledger")" = 1 ] && [ "$(cut -f1 "$T/w.tsv")" = hd ]'
# the next long-waiting row asks straight after that floor start: the same ledger (it now holds the mark), a fresh waiter file
now=$(date +%s); printf 'hd\t2\t%s\t%s\t%s\t0\tl5g91x15913 #222\nme\t5\t%s\t%s\t%s\t0\tcover1 #555\n' $((now - 60)) $((now - 3)) $$ $((now - 7400)) $((now - 30)) $$ > "$T/w.tsv"; : > "$T/decisions.jsonl"; ask
ok 'on, the next row past two hours asks straight after a floor start: WAIT; no ordinary start has been made since the mark' \
  '[ $rc = 4 ] && last | grep -q "\"due\": false" && last | grep -q "\"since\": 0" && [ "$(grep -c "^# [0-9]* FLOOR me$" "$T/ledger")" = 1 ]'
q 7300 2 1; ask
ok 'on, only one ordinary start since: WAIT (not its turn yet)' '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "\"due\": false" && ! grep -q "FLOOR" "$T/ledger"'
q 7100 2 2; ask
ok 'on, a row under two hours: WAIT (the floor is for rows past the time)' '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "\"row\": \"\""'
q 7300 1 2; ask
ok 'on, the head is a release row (class 1): WAIT, a release row is never passed over' \
  '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "a release row (class 1) is waiting" && ! grep -q "FLOOR" "$T/ledger"'
printf 'mode on\nevery 99\nover 60\n' > "$T/SCHED-V3-FLOOR"; q 7300 2 2; ask
ok 'out-of-range settings keep the defaults (one in three, two hours)' '[ $rc = 0 ] && last | grep -q "\"every\": 3" && last | grep -q "\"over\": 7200"'
# through the hand-over lines of the patched bash picker (the engine pinned by sha; test mode only inside this temp dir)
cp "$HERE/../slotpick.sh.install2-on-000000000000" "$T/slotpick.sh"; : > "$T/SCHED-V3-TESTMODE"
sha256sum "$SCHED_V3_ENGINE" | cut -d' ' -f1 > "$T/SCHED-V3-ON"; printf 'mode on\n' > "$T/SCHED-V3-FLOOR"
q 7300 2 2; ask
ok 'hand-over lines + rule on: the answer is accepted, the row starts, the engine flag stays, the FLOOR mark is in the ledger' \
  '[ $rc = 0 ] && [ -n "$out" ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ] && grep -q "FLOOR-TURN: me" "$T/ledger" && grep -q "^# [0-9]* FLOOR me$" "$T/ledger"'
q 7300 1 2; ask
ok 'hand-over lines + rule on, a release head: WAIT, flag stays, no fallback' '[ $rc = 4 ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ] && ! grep -q "FLOOR" "$T/ledger"'
rm -f "$T/SCHED-V3-ON"; echo 1 > "$T/SCHED-V3-SHADOW"; printf 'mode observe\n' > "$T/SCHED-V3-FLOOR"; : > "$T/shadow.jsonl"
q 7300 2 2; ask; sleep 2
ok 'shadow + observe: the bash picker answers WAIT, the two agree, and the shadow line carries what the rule would have done' \
  '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger" && tail -n 1 "$T/shadow.jsonl" | grep -q "\"same\": true" && tail -n 1 "$T/shadow.jsonl" | grep -q "\"would_go_on\": true"'
# the bash picker itself, with a FLOOR mark already in its ledger and no engine: the mark is a comment to it
rm -f "$T/SCHED-V3-SHADOW" "$T/SCHED-V3-FLOOR"; q 7300 2 2; echo "# $(date +%s) FLOOR someone" >> "$T/ledger"; cp "$T/ledger" "$T/ledger.before"; ask
ok 'the bash picker alone reads a ledger holding a FLOOR mark as it reads any comment: it answers WAIT and keeps the line' \
  '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger" && grep -q "FLOOR someone" "$T/ledger"'
[ $bad = 0 ] && echo "FLOOR-E2E: PASS" || echo "FLOOR-E2E: FAIL"; exit $bad
