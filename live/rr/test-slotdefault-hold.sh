#!/bin/bash
# test-slotdefault-hold.sh (L6 3 Dec, XO): slotdefault.sh on slotpick HOLD, under set -eu, with a fake slotpick in a temp copy.
# Cases: HOLD then free -> launches; over the hold for 3 picks -> nothing queued until the pick; HOLD past the cap ->
# HELD-NOT-LAUNCHED line rc 4; PAUSED -> rc 3; empty -> rc 3. A row is never queued while slotpick says HOLD.
RR=$(cd "$(dirname "$0")" && pwd); bad=0
run() { local T; T=$(mktemp -d); cp "$RR/slotdefault.sh" "$T/"; : > "$T/SLOT-EXCLUSIVE"
  printf '%s\n' 'set -eu' '. "$(dirname "$0")/slotdefault.sh"; echo "LAUNCH slot=$L6_SLOT"' > "$T/queue-X-t.sh"
  printf '%s\n' '#!/bin/bash' "$1" > "$T/slotpick.sh"
  OUT=$(SLOTPICK_HOLD_SLEEP_S=0 SLOTPICK_HOLD_WAIT_S=${W:-120} bash "$T/queue-X-t.sh" a1 2>&1); RC=$?; rm -rf "$T"; }
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (rc=$RC out=$OUT)"; bad=$((bad+1)); fi; }
run 'n=$(cat "$(dirname "$0")/n" 2>/dev/null || echo 0); echo $((n+1)) > "$(dirname "$0")/n"; [ "$n" -lt 1 ] && { echo HOLD; exit 4; } || echo h'
ok "HOLD then a free host -> launched on it" '[ $RC = 0 ] && grep -q "LAUNCH slot=h" <<< "$OUT"'
# host over the hold for 3 picks, then under: the row is not queued (no LAUNCH, no slot) until the pick, then launched there
W=300 run 'n=$(cat "$(dirname "$0")/n" 2>/dev/null || echo 0); echo $((n+1)) > "$(dirname "$0")/n"; [ "$n" -lt 3 ] && { echo HOLD; exit 4; } || echo 2c'
ok "over the hold: nothing queued for 3 HOLD picks (3 wait lines, LAUNCH comes after them), then launched on 2c" '[ $RC = 0 ] && [ "$(grep -c "HOLD (every host over" <<< "$OUT")" = 3 ] && [ "$(grep -n "LAUNCH slot=2c" <<< "$OUT" | cut -d: -f1)" -gt "$(grep -n "HOLD (every host over" <<< "$OUT" | tail -n 1 | cut -d: -f1)" ]'
run 'echo HOLD; exit 4'
ok "HOLD past the wait cap -> one HELD-NOT-LAUNCHED line, rc 4, nothing queued" '[ $RC = 4 ] && grep -q "^HELD-NOT-LAUNCHED queue-X-t.sh a1 " <<< "$OUT" && ! grep -q LAUNCH\ slot <<< "$OUT"'
run 'echo PAUSED; exit 3'
ok "PAUSED -> rc 3 (unchanged)" '[ $RC = 3 ]'
run 'exit 3'
ok "no readable host -> rc 3 (unchanged)" '[ $RC = 3 ]'
echo "TEST-SLOTDEFAULT-HOLD $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
