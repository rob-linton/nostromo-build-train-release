#!/bin/bash
# next-e2e.sh: the fast poll for the rows next to start (rr/SCHED-V3-NEXT) through the picker's real interface, on a stub
# fixture (no ssh): the engine shim, real files, the real ledger, waiter file and decision log; then through the hand-over
# lines of the patched bash picker, deciding and in shadow. Everything lives in a temp dir. Exit 0 = PASS.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out='${out:-}' rc=${rc:-} err: $(tr '\n' '|' < "$T/err" | cut -c1-300))"; bad=1; fi; }
mkfix "$T"; cp "$HERE/../slotpick.sh" "$T/slotpick.sh"; for x in b c; do mk "$T" worker_a $x none; done; for x in 9 4; do mk "$T" worker_b $x none; done
: > "$T/PICKER-ORDERED"; echo 5 > "$T/TL-CAP"
for h in worker_a worker_b; do printf 'TLCOUNT 0\nHOSTLOAD 20.0 96 2 20.0\n' > "$T/fix/$h/.slotpick-hostload"; done
export SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " SLOTPICK_HOLD_OK=1 SLOTPICK_HOST_GAP_S=120 SLOTPICK_PICK_CHARGE=0 SLOTPICK_FASTPOLL_OK=1
export SLOTPICK_WAITER_ID=me SLOTPICK_WAITER_PID=$$ SLOTPICK_TAGHINT='l5g91x15913 #222'
export SCHED_V3_ENGINE="$HERE/../pick.py"   # the engine beside this test, not the one the shim names by default
ask() { out=$(bash "$T/slotpick.sh" b c 9 4 2> "$T/err"); rc=$?; }
# q <rows ahead of me> <open|paced>: <rows ahead> class 2 rows, all asking 3 s ago, are ahead of this caller (class 2 too).
# open = no recent start, a host would take one; paced = both hosts started a row 5 s ago.
q() { now=$(date +%s); : > "$T/decisions.jsonl"; : > "$T/ledger"; : > "$T/w.tsv"; [ "$2" = paced ] && { echo "b $((now - 5))" >> "$T/ledger"; echo "9 $((now - 5))" >> "$T/ledger"; }
  i=1; while [ $i -le $1 ]; do printf 'r%s\t2\t%s\t%s\t%s\t0\tl5g91x15913 #222\n' $i $((now - 900 + i)) $((now - 3)) $$ >> "$T/w.tsv"; i=$((i + 1)); done
  printf 'me\t2\t%s\t%s\t%s\t0\tl5g91x15913 #222\n' $((now - 100)) $((now - 30)) $$ >> "$T/w.tsv"; }
last() { tail -n 1 "$T/decisions.jsonl"; }
q 1 open; ask
ok 'no file, second in the queue, a host open: HOLD (wait behind the head), nothing about the rule is logged' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && grep -q "WAIT: head is r1" "$T/ledger" && last | grep -q "\"next\": null"'
printf 'mode observe\n' > "$T/SCHED-V3-NEXT"; q 1 open; ask
ok 'observe: the same answer, and the log line says this row is second and would be told to poll soon' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && last | grep -q "\"next\": {\"mode\": \"observe\", \"rows\": 4, \"pos\": 2, \"would_fastpoll\": true}"'
printf 'mode on\n' > "$T/SCHED-V3-NEXT"; q 1 open; ask
ok 'on: the second row is answered HOLD-FASTPOLL at its wait behind the head; it is not started and the ledger has no start line' \
  '[ $rc = 4 ] && [ "$out" = HOLD-FASTPOLL ] && grep -q "WAIT: head is r1" "$T/ledger" && ! grep -qE "^[0-9a-z]+ [0-9]+$" "$T/ledger"'
q 3 open; ask
ok 'on: the fourth row is told too' '[ $rc = 4 ] && [ "$out" = HOLD-FASTPOLL ] && last | grep -q "\"pos\": 4"'
q 4 open; ask
ok 'on: the fifth row is not (four rows by default)' '[ $rc = 4 ] && [ "$out" = HOLD ] && last | grep -q "\"pos\": 0"'
printf 'mode on\nrows 2\n' > "$T/SCHED-V3-NEXT"; q 2 open; ask
ok 'on, rows 2: the third row is not told' '[ $rc = 4 ] && [ "$out" = HOLD ] && last | grep -q "\"rows\": 2"'
printf 'mode on\n' > "$T/SCHED-V3-NEXT"; q 1 open; SLOTPICK_FASTPOLL_OK=0 ask
ok 'on, a caller that does not ask for the word: HOLD, as before' '[ $rc = 4 ] && [ "$out" = HOLD ]'
q 1 paced; ask
ok 'on, at a pacing hold: the second row is answered HOLD-FASTPOLL and the ledger line says why' \
  '[ $rc = 4 ] && [ "$out" = HOLD-FASTPOLL ] && grep -q "HOLD: PACE:.*; NEXT-FASTPOLL: me is asking row 2 of the 4 next to start, re-poll in 5 s" "$T/ledger"'
q 0 paced; ask
ok 'on, at a pacing hold, the head itself: the HEAD-FASTPOLL line of before, not the new one' \
  '[ $rc = 4 ] && [ "$out" = HOLD-FASTPOLL ] && grep -q "; HEAD-FASTPOLL: me is the head" "$T/ledger" && ! grep -q NEXT-FASTPOLL "$T/ledger"'
q 0 open; ask
ok 'on, the head with a host open: it starts, exactly as without the file' '[ $rc = 0 ] && { [ "$out" = b ] || [ "$out" = 9 ]; } && grep -qE "^$out [0-9]+$" "$T/ledger"'
# through the hand-over lines of the patched bash picker (the engine pinned by sha; test mode only inside this temp dir)
cp "$HERE/../slotpick.sh.install2-on-000000000000" "$T/slotpick.sh"; : > "$T/SCHED-V3-TESTMODE"
sha256sum "$SCHED_V3_ENGINE" | cut -d' ' -f1 > "$T/SCHED-V3-ON"
q 1 open; ask
ok 'hand-over lines + rule on: HOLD-FASTPOLL is accepted for a caller that set both variables; the engine flag stays; no fallback' \
  '[ $rc = 4 ] && [ "$out" = HOLD-FASTPOLL ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ]'
q 1 open; SLOTPICK_FASTPOLL_OK=0 ask
ok 'hand-over lines + rule on, a caller that did not ask for the word: HOLD, flag stays, no fallback' '[ $rc = 4 ] && [ "$out" = HOLD ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ]'
q 0 open; ask
ok 'hand-over lines + rule on, the head: it starts, flag stays, no fallback' '[ $rc = 0 ] && [ -n "$out" ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ]'
rm -f "$T/SCHED-V3-ON"; echo 1 > "$T/SCHED-V3-SHADOW"; printf 'mode observe\n' > "$T/SCHED-V3-NEXT"; : > "$T/shadow.jsonl"
q 1 open; ask; sleep 2
ok 'shadow + observe: the bash picker answers HOLD, the two agree, and the shadow line carries who would have been told' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && tail -n 1 "$T/shadow.jsonl" | grep -q "\"same\": true" && tail -n 1 "$T/shadow.jsonl" | grep -q "\"would_fastpoll\": true"'
[ $bad = 0 ] && echo "NEXT-E2E: PASS" || echo "NEXT-E2E: FAIL"; exit $bad
