#!/bin/bash
# load1-e2e.sh: the 1-minute start (rr/SCHED-V3-LOAD1) through the picker's real interface, on a stub fixture (no ssh): the
# engine shim, real files, the real ledger and decision log; then through the hand-over lines of the patched bash picker,
# deciding and in shadow; and the engine setting its own file aside. Everything lives in a temp dir. Exit 0 = PASS.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out='${out:-}' rc=${rc:-} err: $(tr '\n' '|' < "$T/err" | cut -c1-300))"; bad=1; fi; }
mkfix "$T"; cp "$HERE/../slotpick.sh" "$T/slotpick.sh"; mk "$T" worker_a b none; mk "$T" worker_b 9 none; echo 5 > "$T/TL-CAP"
export SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " SLOTPICK_HOLD_OK=1 SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=10 SLOTPICK_TAGHINT='cover1 #555'
export SCHED_V3_ENGINE="$HERE/../pick.py"   # the engine beside this test, not the one the shim names by default
ask() { out=$(bash "$T/slotpick.sh" "$@" 2> "$T/err"); rc=$?; }
# hl1 <host> <load1> <load5>; led <slot>: that slot's host started a row 100 s ago (one charge of 10)
hl1() { printf 'TLCOUNT 0\nHOSTLOAD %s 96 2 %s\n' "$2" "$3" > "$T/fix/$1/.slotpick-hostload"; }
led() { : > "$T/decisions.jsonl"; : > "$T/ledger"; for x in "$@"; do echo "$x $(( $(date +%s) - 100 ))" >> "$T/ledger"; done; }
last() { tail -n 1 "$T/decisions.jsonl"; }
# a host gone quiet: 5-minute load 85, 1-minute load 40, one start 100 s ago
hl1 worker_a 40.0 85.0; led b; ask b
ok 'no file, the quiet host: held on the 5-minute load, nothing about the rule is logged' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && grep -q "load5 85.0 + 1 pick(s) x 10 = 95.00 over hold 90" "$T/ledger" && last | grep -q "\"load1\": null"'
printf 'mode observe\n' > "$T/SCHED-V3-LOAD1"; led b; ask b
ok 'observe, the quiet host: the same answer, and the log line says the rule would have opened it' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && last | grep -q "\"mode\": \"observe\"" && last | grep -q "\"ok5\": \[\], \"ok1\": \[\"worker_a\"\]"'
printf 'mode on\n' > "$T/SCHED-V3-LOAD1"; led b; ask b
ok 'on, the quiet host: the row starts and the ledger has its start line' '[ $rc = 0 ] && [ "$out" = b ] && grep -qE "^b [0-9]+$" "$T/ledger"'
# a host climbing: 5-minute load 60, 1-minute load 88, one start 100 s ago
rm -f "$T/SCHED-V3-LOAD1"; hl1 worker_a 88.0 60.0; led b; ask b
ok 'no file, the climbing host: the row starts' '[ $rc = 0 ] && [ "$out" = b ]'
printf 'mode observe\n' > "$T/SCHED-V3-LOAD1"; led b; ask b
ok 'observe, the climbing host: it starts as without the file, and the log line says the rule would have held it' \
  '[ $rc = 0 ] && [ "$out" = b ] && last | grep -q "\"ok5\": \[\"worker_a\"\], \"ok1\": \[\]"'
printf 'mode on\n' > "$T/SCHED-V3-LOAD1"; led b; ask b
ok 'on, the climbing host: held, and the line names the 1-minute load and the window' \
  '[ $rc = 4 ] && [ "$out" = HOLD ] && grep -q "PACE: worker_a(load1 88.0 + 1 pick(s) x 10 in the last 300s = 98.00 over hold 90)" "$T/ledger" && [ "$(grep -cE "^b [0-9]+$" "$T/ledger")" = 1 ]'
printf 'mode on\nwindow 60\n' > "$T/SCHED-V3-LOAD1"; hl1 worker_a 85.0 60.0; led b; ask b
ok 'on, window 60: a start 100 s old is not charged, so 85 is under the hold and the row starts' '[ $rc = 0 ] && [ "$out" = b ] && last | grep -q "\"window\": 60"'
# two hosts: worker_a climbing, worker_b quiet with a start 100 s ago
printf 'mode on\n' > "$T/SCHED-V3-LOAD1"; hl1 worker_a 95.0 60.0; hl1 worker_b 50.0 86.0; led 9; ask b 9
ok 'on, two hosts: the row goes to the quiet host, not the climbing one' '[ $rc = 0 ] && [ "$out" = 9 ]'
rm -f "$T/SCHED-V3-LOAD1"; led 9; ask b 9
ok 'no file, the same two hosts: it goes to the climbing one' '[ $rc = 0 ] && [ "$out" = b ]'
# the 5-minute load over the hold still shuts a host, whatever the 1-minute load
printf 'mode on\n' > "$T/SCHED-V3-LOAD1"; hl1 worker_a 20.0 91.0; led; ask b
ok 'on, a 5-minute load over the hold with a 1-minute load of 20: LOAD-HOLD, as without the file' '[ $rc = 4 ] && grep -q "HOLD: LOAD-HOLD 90" "$T/ledger"'
# the engine sets its own file aside: on, and a host's 5-minute load over revert-over
printf 'mode on\nrevert-over 80\n' > "$T/SCHED-V3-LOAD1"; hl1 worker_a 40.0 82.0; led b; ask b
ok 'on, a 5-minute load over revert-over: the file is set aside, the ledger says so, and the answer is the old hold' \
  '[ $rc = 4 ] && [ ! -e "$T/SCHED-V3-LOAD1" ] && ls "$T" | grep -q "^SCHED-V3-LOAD1.reverted-" && grep -q "LOAD1-REVERT: worker_a load5 82.0 is over revert-over 80" "$T/ledger"'
rm -f "$T"/SCHED-V3-LOAD1.reverted-*; printf 'mode observe\nrevert-over 80\n' > "$T/SCHED-V3-LOAD1"; led b; ask b
ok 'observe is never set aside' '[ -e "$T/SCHED-V3-LOAD1" ] && ! grep -q LOAD1-REVERT "$T/ledger"'
# through the hand-over lines of the patched bash picker (the engine pinned by sha; test mode only inside this temp dir)
cp "$HERE/../slotpick.sh.install2-on-000000000000" "$T/slotpick.sh"; : > "$T/SCHED-V3-TESTMODE"
sha256sum "$SCHED_V3_ENGINE" | cut -d' ' -f1 > "$T/SCHED-V3-ON"
printf 'mode on\n' > "$T/SCHED-V3-LOAD1"; hl1 worker_a 40.0 85.0; led b; ask b
ok 'hand-over lines + rule on, the quiet host: the row starts; the engine flag stays; no fallback' \
  '[ $rc = 0 ] && [ "$out" = b ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ]'
hl1 worker_a 88.0 60.0; led b; ask b
ok 'hand-over lines + rule on, the climbing host: HOLD; flag stays; no fallback' '[ $rc = 4 ] && [ "$out" = HOLD ] && [ -e "$T/SCHED-V3-ON" ] && [ ! -e "$T/sched-v3-fallback.log" ]'
rm -f "$T/SCHED-V3-ON"; echo 1 > "$T/SCHED-V3-SHADOW"; printf 'mode observe\n' > "$T/SCHED-V3-LOAD1"; : > "$T/shadow.jsonl"
hl1 worker_a 88.0 60.0; led b; ask b; sleep 2
ok 'shadow + observe: the bash picker starts the row, the two agree, and the shadow line carries what the rule would do' \
  '[ $rc = 0 ] && [ "$out" = b ] && tail -n 1 "$T/shadow.jsonl" | grep -q "\"same\": true" && tail -n 1 "$T/shadow.jsonl" | grep -q "\"ok1\": \[\]"'
[ $bad = 0 ] && echo "LOAD1-E2E: PASS" || echo "LOAD1-E2E: FAIL"; exit $bad
