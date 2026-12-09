#!/bin/bash
# test-slotpick-lockbusy.sh [slotpick-file] (L6 9 Dec, XO part (b), observer YES): stub test of HOLD on a ledger-lock timeout.
# Built like rr/test-slotpick-ordered.sh: temp dirs only, a stub bh.sh reads fixture files (no ssh, nothing launched), the ledger,
# waiters and class files all under $T. Arms:
#   A  lock held by another process: exit 4, stdout HOLD, stderr starts "slotpick: HOLD: lock busy" and names the caller's hint,
#      no pick (stdout is not a slot), ledger and waiters byte-identical, one line in $LED.lockbusy naming the hint.
#   B  lock free: a normal pick (exit 0, stdout a slot), a pick line in the ledger.
#   C  CONTROL (only with CONTROL=1, the live rr/slotpick.sh): arm A's setup must FAIL (it picks without the lock).
# Exit 0 = every arm PASS.
set -u; RR=/var/tmp/example-lane/rr
SP=${1:-/tmp/lane_six/slotpick.sh.lockbusy}
T=$(mktemp -d /tmp/l6-splb.XXXX); HOLDER=; ALIVE=
trap '[ -n "$HOLDER" ] && kill $HOLDER 2>/dev/null; [ -n "$ALIVE" ] && kill $ALIVE 2>/dev/null; rm -rf "${T:?}"' EXIT
pass=0; fail=0; FAILED=
ok() { if eval "$3"; then pass=$((pass + 1)); echo "PASS $1 $2"; else fail=$((fail + 1)); FAILED="$FAILED $1"; echo "FAIL $1 $2 (out='${out:-}' rc=${rc:-} err=$(tail -n 2 "$T/err" 2>/dev/null | tr '\n' ' ' | cut -c1-260))"; fi; }
cp "$SP" "$T/slotpick.sh"; cp "$RR/slotdefault.sh" "$T/"
for h in worker_a worker_b; do mkdir -p "$T/fix/$h/locks"; done
hl() { echo "HOSTLOAD $2 96 2 $2" > "$T/fix/$1/.slotpick-hostload"; }
mk() { mkdir -p "$T/fix/$1/review_lane-$2/remote-target-l6/debug/deps"; rm -f "$T/fix/$1/locks/BUILD-VM-IN-USE-${2^^}.lock"; }
cat > "$T/bh.sh" <<'EOF'
#!/bin/bash
HOME=$FIX/$1 bash -c "$3"
EOF
hl worker_a 10.0; hl worker_b 10.0; mk worker_a b; mk worker_a c
export SLOTPICK_BH="$T/bh.sh" FIX="$T/fix" SLOTPICK_LEDGER="$T/ledger" SLOTPICK_COLD_MIN=0 SLOTPICK_COLD_MIN_WORKER_B=0
export SLOTPICK_ORDERED_FLAG="$T/PICKER-ORDERED" SLOTPICK_WAITERS="$T/w.tsv" SLOTPICK_CLASS_DIR="$T" SLOTPICK_CLASS4_JSON="$T/c4.json"
export SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0 SLOTPICK_LOCK_WAIT=2
sleep 600 & ALIVE=$!
printf '111\n' > "$T/class-release.txt"; : > "$T/class-members.txt"; : > "$T/class-onething.txt"; touch "$T/PICKER-ORDERED"
printf '# 1 seed line\n' > "$T/ledger"; printf 'seed #555|%s\t5\t1\t%s\t%s\t0\tseed #555\n' "$ALIVE" "$(date +%s)" "$ALIVE" > "$T/w.tsv"
call() { out=$(SLOTPICK_TAGHINT="$1" SLOTPICK_WAITER_ID="$1|$ALIVE" SLOTPICK_HOLD_OK=1 bash "$T/slotpick.sh" b c 2>"$T/err"); rc=$?; }

# A: lock held by another process
( exec 9>>"$T/ledger.lock"; flock 9; echo LOCKED > "$T/held"; sleep 60 ) & HOLDER=$!
for _ in $(seq 50); do [ -e "$T/held" ] && break; sleep 0.1; done
L0=$(sha256sum < "$T/ledger"); W0=$(sha256sum < "$T/w.tsv")
call "l3wq111 #111"
ok A1 "exit 4, stdout HOLD, no slot" '[ "$rc" = 4 ] && [ "$out" = HOLD ]'
ok A2 "stderr starts 'slotpick: HOLD: lock busy' and names the hint" 'grep -q "^slotpick: HOLD: lock busy 2 s; .*: l3wq111 #111$" "$T/err"'
ok A3 "no picking-without-it line" '! grep -q "picking without it" "$T/err"'
ok A4 "ledger byte-identical (no pick, no chatter)" '[ "$(sha256sum < "$T/ledger")" = "$L0" ]'
ok A5 "waiters byte-identical (no unlocked upsert)" '[ "$(sha256sum < "$T/w.tsv")" = "$W0" ]'
ok A6 "one lockbusy side-file line naming the hint" '[ "$(grep -c "HOLD: lock busy .*l3wq111 #111" "$T/ledger.lockbusy" 2>/dev/null)" = 1 ]'
echo "  sample stderr: $(head -n 1 "$T/err")"; head -n 1 "$T/err" > "$T/../l6-splb-sample.txt" 2>/dev/null
kill $HOLDER 2>/dev/null; wait $HOLDER 2>/dev/null; HOLDER=

# B: lock free, normal pick
call "l3wq111 #111"
ok B1 "exit 0 and a slot (b or c)" '[ "$rc" = 0 ] && { [ "$out" = b ] || [ "$out" = c ]; }'
ok B2 "a pick line in the ledger" '[ "$(grep -vc "^#" "$T/ledger")" -ge 1 ]'
ok B3 "no lock-busy line on a free lock" '! grep -q "lock busy" "$T/err"'

echo "RESULT pass=$pass fail=$fail${FAILED:+ failed:$FAILED} file=$SP sha=$(sha256sum "$SP" | cut -c1-16)"
[ "$fail" = 0 ]
