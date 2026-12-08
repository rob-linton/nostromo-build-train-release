#!/bin/bash
# place-e2e.sh: the placement rule (rr/SCHED-V3-PLACE) through the picker's real interface, on a stub fixture (no ssh):
# the engine shim, real files, the real ledger and decision log. Also once through the hand-over lines of the patched
# bash picker. Everything lives in a temp dir. Exit 0 = PASS.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out='${out:-}' rc=${rc:-} err: $(tr '\n' '|' < "$T/err" | cut -c1-300))"; bad=1; fi; }
mkfix "$T"; cp "$HERE/../slotpick.sh" "$T/slotpick.sh"; mk "$T" worker_a b 1; mk "$T" worker_a c none; for x in 9 4; do mk "$T" worker_b $x none; done
# slot b holds the row that started a moment ago (so the rule charges it: a row is charged while it runs); slot c is free
export SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " SLOTPICK_HOLD_OK=1
# The shim runs the engine named by SCHED_V3_ENGINE and otherwise the INSTALLED one. Until 8 Dec 2026 this file set it only
# for its last section, so its first cases tested the installed engine whenever it was run from a side branch. Set here,
# and checked: the cases below must be judged on THIS checkout's engine.
export SCHED_V3_ENGINE="$HERE/../pick.py"
h1() { case $1 in b|c) echo worker_a;; 9|4) echo worker_b;; *) echo none;; esac; }
ask() { out=$(bash "$T/slotpick.sh" b c 9 4 2> "$T/err"); rc=$?; }
seed() { now=$(date +%s); : > "$T/decisions.jsonl"; printf 'b %s\n' $((now - $1)) > "$T/ledger"; }
last() { tail -n 1 "$T/decisions.jsonl"; }
# the overload case of 6 Dec: worker_a at 50.5 started a row 30 s ago; worker_b is at 67.5
hl "$T" worker_a 50.5; hl "$T" worker_b 67.5
seed 30; ask
ok 'no file: the row goes to the busier host (worker_a is inside its 120 s start gap), and nothing about the rule is logged' \
  '[ $rc = 0 ] && [ "$(h1 "$out")" = worker_b ] && last | grep -q "\"place\": null"'
printf 'mode observe\n' > "$T/SCHED-V3-PLACE"; seed 30; ask
ok 'observe: the same answer as with no file, and the log line says where the rule would have sent it' \
  '[ $rc = 0 ] && [ "$(h1 "$out")" = worker_b ] && last | grep -q "\"mode\": \"observe\"" && last | grep -q "\"prefer\": \"worker_a\""'
printf 'mode on\n' > "$T/SCHED-V3-PLACE"; seed 30; ask
ok 'on: the row goes to the lighter host; the ledger carries the PLACE line and the pick' \
  '[ $rc = 0 ] && [ "$(h1 "$out")" = worker_a ] && grep -q "PLACE: worker_b projected 67.50 is more than 5 over worker_a (60.50)" "$T/ledger" && tail -n 3 "$T/ledger" | grep -q "^$out [0-9]*$"'
seed 5; ask
ok 'on, 5 s after a start on the lighter host: HOLD (the busier host waits for it); nothing is started' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && grep -q "HOLD: PACE: worker_a(1 start(s) in the last 15s) worker_b(worker_a is in its 15s spacing and lighter" "$T/ledger" && ! grep -q "^[a-z0-9]* '"$now"'$" "$T/ledger"'
# the rule sets itself aside when a host passes its bar
hl "$T" worker_b 93.0; seed 30; ask
ok 'a host over 92: the file is set aside (kept as .reverted-<UTC>), the ledger says so, and the answer is the bash rule again' \
  '[ ! -e "$T/SCHED-V3-PLACE" ] && ls "$T"/SCHED-V3-PLACE.reverted-* >/dev/null 2>&1 && grep -q "PLACE-REVERT: worker_b load5 93.0 is over revert-over 92" "$T/ledger" && last | grep -q "\"place\": null"'
ask; ok 'the next call finds no file and no second revert line is written' '[ "$(grep -c PLACE-REVERT "$T/ledger")" = 1 ]'
# mode redirect (8 Dec): the picker's own choice, moved only to a host the picker had open. worker_b has the LOWER 5-minute
# load (55 against 60), so the picker prefers it; its 1-minute load has just jumped to 90, so its projected load is higher.
spike() { echo "HOSTLOAD 55.0 96 2 60.0" > "$T/fix/worker_a/.slotpick-hostload"; echo "HOSTLOAD 90.0 96 2 55.0" > "$T/fix/worker_b/.slotpick-hostload"; }
rm -f "$T"/SCHED-V3-PLACE*; spike; seed 200; ask
ok 'redirect fixture, no file: the picker takes the host with the lower 5-minute load (worker_b)' '[ $rc = 0 ] && [ "$(h1 "$out")" = worker_b ]'
printf 'mode observe\n' > "$T/SCHED-V3-PLACE"; seed 200; ask
ok 'observe: the picker'"'"'s answer, and the log line says redirect would have moved it to slot c on worker_a' \
  '[ $rc = 0 ] && [ "$(h1 "$out")" = worker_b ] && last | grep -q "\"redirect\": {\"from\": \"$out\", \"to\": \"c\"" && ! grep -q PLACE-REDIRECT "$T/ledger"'
printf 'mode redirect\n' > "$T/SCHED-V3-PLACE"; seed 200; ask
ok 'redirect: the start goes to the lighter host, slot c; the ledger carries the PLACE-REDIRECT line and ONE pick, on c' \
  '[ $rc = 0 ] && [ "$out" = c ] && grep -q "PLACE-REDIRECT: worker_a (projected 70.00) is more than 5 lighter than worker_b (90.00): slot c takes the start the picker gave to" "$T/ledger" && [ "$(grep -c "^[a-z0-9]* $now$" "$T/ledger")" = 1 ] && grep -q "^c $now$" "$T/ledger"'
seed 30; ask
ok 'redirect, the lighter host inside its 120 s start gap: the picker'"'"'s answer (worker_b), nothing moved, no redirect line' \
  '[ $rc = 0 ] && [ "$(h1 "$out")" = worker_b ] && ! grep -q PLACE-REDIRECT "$T/ledger" && last | grep -q "\"redirect\": null"'
hl "$T" worker_a 79.0; hl "$T" worker_b 79.0; seed 200; ask
ok 'redirect, both hosts over the rule'"'"'s target of 80 with this pick: a start all the same (mode on would hold): the rule never holds' '[ $rc = 0 ] && [ -n "$out" ] && [ "$out" != HOLD ]'
rm -f "$T"/SCHED-V3-PLACE*; hl "$T" worker_a 50.5
# through the hand-over lines of the patched bash picker (the engine pinned by sha, test mode only inside this temp dir)
rm -f "$T"/SCHED-V3-PLACE*; hl "$T" worker_b 67.5; cp "$HERE/../slotpick.sh.install2-on-000000000000" "$T/slotpick.sh"; : > "$T/SCHED-V3-TESTMODE"
export SCHED_V3_ENGINE="$HERE/../pick.py"; sha256sum "$SCHED_V3_ENGINE" | cut -d' ' -f1 > "$T/SCHED-V3-ON"; printf 'mode on\n' > "$T/SCHED-V3-PLACE"
seed 30; ask
ok 'hand-over lines + rule on: the answer is accepted, the row goes to the lighter host, the engine flag stays' \
  '[ $rc = 0 ] && [ "$(h1 "$out")" = worker_a ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ]'
hl "$T" worker_b 93.0; seed 200; ask   # 200 s after the last start: outside the bash picker's 120 s gap
ok 'hand-over lines, a host over 92: the RULE is set aside, the ENGINE flag stays (no trip), and a slot is still answered' \
  '[ $rc = 0 ] && [ -n "$out" ] && [ ! -e "$T/SCHED-V3-PLACE" ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ]'
# the engine that answered is this checkout's: a planted marker in a copy of it must show in the answer
sed 's/PLACE-REDIRECT: /PLACE-REDIRECT-MARKED: /' "$HERE/../pick.py" > "$T/pick-marked.py"; rm -f "$T"/SCHED-V3-PLACE* "$T/SCHED-V3-TESTMODE" "$T/SCHED-V3-ON"; cp "$HERE/../slotpick.sh" "$T/slotpick.sh"
spike; printf 'mode redirect\n' > "$T/SCHED-V3-PLACE"; seed 200; SCHED_V3_ENGINE="$T/pick-marked.py" ask
ok 'the shim runs the engine it is pointed at (a marked copy answers with its mark)' '[ $rc = 0 ] && grep -q "PLACE-REDIRECT-MARKED: " "$T/ledger"'
[ $bad = 0 ] && echo "PLACE-E2E: PASS" || echo "PLACE-E2E: FAIL"; exit $bad
