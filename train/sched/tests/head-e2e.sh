#!/bin/bash
# head-e2e.sh: the asking-head rule (rr/SCHED-V3-HEAD) through the picker's real interface, on a stub fixture (no ssh):
# the engine shim, real files, the real ledger, waiter file and decision log; then through the hand-over lines of the
# patched bash picker, deciding and in shadow. Everything lives in a temp dir. Exit 0 = PASS.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out='${out:-}' rc=${rc:-} err: $(tr '\n' '|' < "$T/err" | cut -c1-300))"; bad=1; fi; }
mkfix "$T"; cp "$HERE/../slotpick.sh" "$T/slotpick.sh"; for x in b c; do mk "$T" worker_a $x none; done; for x in 9 4; do mk "$T" worker_b $x none; done
: > "$T/PICKER-ORDERED"; echo 5 > "$T/TL-CAP"
export SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " SLOTPICK_HOLD_OK=1 SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0
export SLOTPICK_WAITER_ID=me SLOTPICK_WAITER_PID=$$ SLOTPICK_TAGHINT='gated1 #555'
export SCHED_V3_ENGINE="$HERE/../pick.py"   # the engine beside this test, not the one the shim names by default
ask() { out=$(bash "$T/slotpick.sh" b c 9 4 2> "$T/err"); rc=$?; }
# head <seen seconds ago> <hint>: one better-ranked waiter (class 2, waiting 600 s), held by a live process
head() { now=$(date +%s); : > "$T/decisions.jsonl"; : > "$T/ledger"; printf 'hd\t2\t%s\t%s\t%s\t0\t%s\n' $((now - 600)) $((now - $1)) $$ "$2" > "$T/w.tsv"; ENQ=$((now - 600)); }
tl() { for h in worker_a worker_b; do printf 'TLCOUNT %s\nHOSTLOAD 20.0 96 2 20.0\n' "$1" > "$T/fix/$h/.slotpick-hostload"; shift; done; }
last() { tail -n 1 "$T/decisions.jsonl"; }
tl 0 0
head 110 'l5g91x15913 #222'; ask
ok 'no file, a head that went quiet 110 s ago: WAIT, as the bash picker answers; nothing about the rule is logged' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "\"head\": null"'
printf 'mode observe\n' > "$T/SCHED-V3-HEAD"; head 110 'l5g91x15913 #222'; ask
ok 'observe: the same answer, and the log line says this call would have gone on past 1 waiter' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && grep -q "WAIT: head is hd" "$T/ledger" && last | grep -q "\"would_go_on\": true" && last | grep -q "\"n_passed\": 1" && ! grep -q "HEAD:" "$T/ledger"'
printf 'mode on\n' > "$T/SCHED-V3-HEAD"; head 110 'l5g91x15913 #222'; ask
ok 'on: the caller starts; the ledger carries the HEAD line and the pick; the passed-over waiter keeps its line and its enqueue time' \
  '[ $rc = 0 ] && [ -n "$out" ] && grep -q "HEAD: me goes ahead of 1 better-ranked waiter(s): hd (not asking: last seen 11[0-9]s ago)" "$T/ledger" && grep -q "^$out [0-9]*$" "$T/ledger" && [ "$(cut -f1,3 "$T/w.tsv")" = "hd	$ENQ" ]'
head 30 'l5g91x15913 #222'; ask
ok 'on, a head seen 30 s ago: WAIT (a live head is not jumped)' '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger" && ! grep -q "HEAD:" "$T/ledger"'
tl 5 5; head 3 'l1tl15926 #222'; ask
ok 'on, the head is a full test-suite row and both hosts are at the cap: the caller starts' \
  '[ $rc = 0 ] && grep -q "HEAD: me goes ahead of 1 better-ranked waiter(s): hd (a full test-suite row and every host is at the cap)" "$T/ledger"'
tl 5 4; head 3 'l1tl15926 #222'; ask
ok 'on, one host has room for the test-suite head: WAIT (order holds)' '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger"'
tl 5 5; head 3 'l1tl15926 #222'; SLOTPICK_TAGHINT='l3tl15916 #555' ask
ok 'on, the caller is itself a full test-suite row: refused at the cap like any head' '[ $rc = 4 ] && grep -q "HOLD: TL-CAP" "$T/ledger" && ! grep -q "HEAD:" "$T/ledger"'
printf 'mode on\nasking 200\n' > "$T/SCHED-V3-HEAD"; tl 0 0; head 110 'l5g91x15913 #222'; ask
ok 'an out-of-range asking value keeps 105 (the quiet head is still passed over)' '[ $rc = 0 ] && last | grep -q "\"asking\": 105"'
# through the hand-over lines of the patched bash picker (the engine pinned by sha; test mode only inside this temp dir)
cp "$HERE/../slotpick.sh.install2-on-000000000000" "$T/slotpick.sh"; : > "$T/SCHED-V3-TESTMODE"
sha256sum "$SCHED_V3_ENGINE" | cut -d' ' -f1 > "$T/SCHED-V3-ON"; printf 'mode on\n' > "$T/SCHED-V3-HEAD"
head 110 'l5g91x15913 #222'; ask
ok 'hand-over lines + rule on: the answer is accepted, the caller starts, the engine flag stays' \
  '[ $rc = 0 ] && [ -n "$out" ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ] && grep -q "HEAD: me goes ahead" "$T/ledger"'
rm -f "$T/SCHED-V3-ON"; echo 1 > "$T/SCHED-V3-SHADOW"; printf 'mode observe\n' > "$T/SCHED-V3-HEAD"; : > "$T/shadow.jsonl"
head 110 'l5g91x15913 #222'; ask; sleep 2
ok 'shadow + observe: the bash picker answers WAIT, the two agree, and the shadow line carries what the rule would have done' \
  '[ $rc = 4 ] && grep -q "WAIT: head is hd" "$T/ledger" && tail -n 1 "$T/shadow.jsonl" | grep -q "\"same\": true" && tail -n 1 "$T/shadow.jsonl" | grep -q "\"would_go_on\": true"'
[ $bad = 0 ] && echo "HEAD-E2E: PASS" || echo "HEAD-E2E: FAIL"; exit $bad
