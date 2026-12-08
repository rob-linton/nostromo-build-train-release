#!/bin/bash
# caphead-e2e.sh: the confined head (rr/SCHED-V3-CAPHEAD) through the picker's real interface, on a stub fixture (no ssh):
# the engine shim, real files, the real ledger, waiter file and decision log; then through the hand-over lines of the
# patched bash picker, deciding and in shadow. Everything lives in a temp dir. Exit 0 = PASS.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out='${out:-}' rc=${rc:-} err: $(tr '\n' '|' < "$T/err" | cut -c1-300))"; bad=1; fi; }
mkfix "$T"; cp "$HERE/../slotpick.sh" "$T/slotpick.sh"; for x in b c; do mk "$T" worker_a $x none; done; for x in 9 4; do mk "$T" worker_b $x none; done
: > "$T/PICKER-ORDERED"; echo 5 > "$T/TL-CAP"; printf 'mode on\n' > "$T/SCHED-V3-HEAD"
export SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " SLOTPICK_HOLD_OK=1 SLOTPICK_HOST_GAP_S=120 SLOTPICK_PICK_CHARGE=0
export SLOTPICK_WAITER_ID=me SLOTPICK_WAITER_PID=$$ SLOTPICK_TAGHINT='cover1 #555'
export SCHED_V3_ENGINE="$HERE/../pick.py"   # the engine beside this test, not the one the shim names by default
ask() { out=$(bash "$T/slotpick.sh" b c 9 4 2> "$T/err"); rc=$?; }
# q <full test-suite rows on worker_b> <ledger: paced|open>: the head is a full test-suite row (class 2, asked 3 s ago); this
# caller is an ordinary class 5 row. paced = worker_a started a row 5 s ago, so only worker_b is open to a start.
q() { now=$(date +%s); : > "$T/decisions.jsonl"; : > "$T/ledger"; [ "$2" = paced ] && echo "b $((now - 5))" >> "$T/ledger"
  printf 'TLCOUNT 0\nHOSTLOAD 20.0 96 2 20.0\n' > "$T/fix/worker_a/.slotpick-hostload"; printf 'TLCOUNT %s\nHOSTLOAD 20.0 96 2 20.0\n' "$1" > "$T/fix/worker_b/.slotpick-hostload"
  printf 'hd\t2\t%s\t%s\t%s\t0\tl1tl15926 #222\nme\t5\t%s\t%s\t%s\t0\tcover1 #555\n' $((now - 600)) $((now - 3)) $$ $((now - 900)) $((now - 30)) $$ > "$T/w.tsv"; }
last() { tail -n 1 "$T/decisions.jsonl"; }
q 5 paced; ask
ok 'no file: the head cannot use worker_b (at its cap) and worker_a is paced; this ordinary row is told to WAIT; nothing about the rule is logged' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "\"caphead\": null"'
printf 'mode observe\n' > "$T/SCHED-V3-CAPHEAD"; q 5 paced; ask
ok 'observe: the same answer, and the log line says the row is confined to worker_b and would have gone on' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "\"confined\": true" && last | grep -q "\"capped\": \[\"worker_b\"\]" && last | grep -q "\"caphead\": {[^}]*\"would_go_on\": true" && ! grep -q CAPHEAD "$T/ledger"'
printf 'mode on\n' > "$T/SCHED-V3-CAPHEAD"; q 5 paced; ask
ok 'on: the row starts on worker_b; the ledger carries the CAPHEAD line and its start; the head keeps its line in the waiter file' \
  '[ $rc = 0 ] && { [ "$out" = 9 ] || [ "$out" = 4 ]; } && grep -q "CAPHEAD: me starts on worker_b, at its cap for full test-suite rows; the head hd cannot use it" "$T/ledger" && grep -q "^$out [0-9]*$" "$T/ledger" && grep -q "^hd	" "$T/w.tsv"'
q 4 paced; ask
ok 'on, worker_b one under its cap: WAIT (the head could start there)' '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "\"confined\": false" && ! grep -q CAPHEAD "$T/ledger"'
q 5 open; ask
ok 'on, worker_a open as well: WAIT (the head can start on worker_a)' '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "\"confined\": false"'
rm -f "$T/SCHED-V3-HEAD"; q 5 paced; ask
ok 'on, but no asking-head file: the rule is not read; WAIT' '[ $rc = 4 ] && last | grep -q "\"caphead\": null"'
printf 'mode on\n' > "$T/SCHED-V3-HEAD"
# through the hand-over lines of the patched bash picker (the engine pinned by sha; test mode only inside this temp dir)
cp "$HERE/../slotpick.sh.install2-on-000000000000" "$T/slotpick.sh"; : > "$T/SCHED-V3-TESTMODE"
sha256sum "$SCHED_V3_ENGINE" | cut -d' ' -f1 > "$T/SCHED-V3-ON"
q 5 paced; ask
ok 'hand-over lines + rule on: the answer is accepted, the row starts on worker_b, the engine flag stays, no fallback' \
  '[ $rc = 0 ] && { [ "$out" = 9 ] || [ "$out" = 4 ]; } && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ] && grep -q "CAPHEAD: me starts on worker_b" "$T/ledger"'
q 4 paced; ask
ok 'hand-over lines + rule on, not confined: WAIT, flag stays, no fallback' '[ $rc = 4 ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ] && ! grep -q CAPHEAD "$T/ledger"'
rm -f "$T/SCHED-V3-ON"; echo 1 > "$T/SCHED-V3-SHADOW"; printf 'mode observe\n' > "$T/SCHED-V3-CAPHEAD"; : > "$T/shadow.jsonl"
q 5 paced; ask; sleep 2
ok 'shadow + observe: the bash picker answers WAIT, the two agree, and the shadow line carries what the rule would have done' \
  '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger" && tail -n 1 "$T/shadow.jsonl" | grep -q "\"same\": true" && tail -n 1 "$T/shadow.jsonl" | grep -q "\"confined\": true"'
[ $bad = 0 ] && echo "CAPHEAD-E2E: PASS" || echo "CAPHEAD-E2E: FAIL"; exit $bad
