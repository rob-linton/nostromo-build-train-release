#!/bin/bash
# test-slotpick-herd.sh [slotpick-file] [mode] (L6 9 Dec, XO 12:3xZ, observer's terms): stub test of step A (answers side file)
# and step B (the herd cut). Temp dirs only, a stub bh.sh reads fixture files (no ssh, nothing launched); the ledger, waiters,
# class files and answers log all live under a fresh fixture dir per arm. mode: B (default, every arm) or A (the arms A must pass:
# P parity + L answers log; the herd arms must FAIL on A, proving the cut is B's alone).
#   H  50 stub waiters, lock free: 20 non-head callers (ranks 2-50, run together) all answer WAIT (exit 4, HOLD), none picks;
#      then the head is answered with a pick (exit 0, a slot) in under 3 s.
#   R  a rank-30 waiter seen 60 s ago, while another process HOLDS the ledger lock: answered WAIT-UNLOCKED in under 1.5 s,
#      exit 4 + HOLD, no lockbusy line (it never waited on the lock), ledger and waiters byte-identical.
#   S  the same waiter seen 310 s ago, lock free: it takes the lock and its "seen" is refreshed (within 5 s of now).
#   T  a rank-5 waiter seen 60 s ago, lock held: it is NOT cut (goes to the lock: lockbusy HOLD after the 2 s wait).
#   U  the rank-30 waiter whose class changed (its PR now in class-release), lock held: NOT cut (goes to the lock).
#   P  PACE parity: the same fixture (2 recent picks on each host, charge 6, gap 120) gives the same "HOLD: PACE:" line and the same
#      ledger (epochs normalised) on this file as on the live base copy /tmp/lane_six/slotpick.sh.base733.
#   L  answers log: one "<epoch> <hint> <word>" line per answer (H's callers: 20 WAIT-ish + 1 slot letter).
set -u
SP=${1:-/tmp/lane_six/slotpick.sh.B}; MODE=${2:-B}; BASE=/tmp/lane_six/slotpick.sh.base733; RR=/var/tmp/example-lane/rr
TOP=$(mktemp -d /tmp/l6-sphd.XXXX); HOLDER=; ALIVE=
trap '[ -n "$HOLDER" ] && kill $HOLDER 2>/dev/null; [ -n "$ALIVE" ] && kill $ALIVE 2>/dev/null; rm -rf "${TOP:?}"' EXIT
pass=0; fail=0; FAILED=
ok() { if eval "$3"; then pass=$((pass + 1)); echo "PASS $1 $2"; else fail=$((fail + 1)); FAILED="$FAILED $1"; echo "FAIL $1 $2 (out='${out:-}' rc=${rc:-} el=${el:-} err=$(tail -n 2 "$T/err" 2>/dev/null | tr '\n' ' ' | cut -c1-240))"; fi; }
sleep 900 & ALIVE=$!
cat > "$TOP/bh.sh" <<'EOF'
#!/bin/bash
HOME=$FIX/$1 bash -c "$3"
EOF
# fx <dir> <slotpick file>: a fresh fixture; 50 waiters: "head #111" class 1 oldest, then w02..w50 class 5 (#900+i), all alive, seen now
fx() { T=$1; mkdir -p "$T"; cp "$2" "$T/slotpick.sh"; cp "$RR/slotdefault.sh" "$T/" 2>/dev/null
  for h in worker_a worker_b; do mkdir -p "$T/fix/$h/locks"; echo "HOSTLOAD 10.0 96 2 10.0" > "$T/fix/$h/.slotpick-hostload"; done
  mkdir -p "$T/fix/worker_a/review_lane-b/remote-target-l6/debug/deps" "$T/fix/worker_a/review_lane-c/remote-target-l6/debug/deps"
  printf '111\n' > "$T/class-release.txt"; : > "$T/class-members.txt"; : > "$T/class-onething.txt"; touch "$T/PICKER-ORDERED"
  printf '# 1 seed line\n' > "$T/ledger"; local n; n=$(date +%s)
  { printf 'head #111|%s\t1\t%s\t%s\t%s\t0\thead #111\n' "$ALIVE" $((n - 5000)) "$n" "$ALIVE"
    for i in $(seq 2 50); do printf 'w%02d #%d|%s\t5\t%s\t%s\t%s\t0\tw%02d #%d\n' "$i" $((900 + i)) "$ALIVE" $((n - 5000 + i)) "$n" "$ALIVE" "$i" $((900 + i)); done; } > "$T/w.tsv"; }
env1() { export SLOTPICK_BH="$TOP/bh.sh" FIX="$T/fix" SLOTPICK_LEDGER="$T/ledger" SLOTPICK_COLD_MIN=0 SLOTPICK_COLD_MIN_WORKER_B=0 \
  SLOTPICK_ORDERED_FLAG="$T/PICKER-ORDERED" SLOTPICK_WAITERS="$T/w.tsv" SLOTPICK_CLASS_DIR="$T" SLOTPICK_CLASS4_JSON="$T/c4.json" \
  SLOTPICK_ANSWERS_LOG="$T/answers.log" SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0 SLOTPICK_LOCK_WAIT=2; }
call() { local s e; s=$(date +%s%N); out=$(SLOTPICK_TAGHINT="$1" SLOTPICK_WAITER_ID="$1|$ALIVE" SLOTPICK_HOLD_OK=1 bash "$T/slotpick.sh" b c 2>"$T/err"); rc=$?
  e=$(date +%s%N); el=$(( (e - s) / 1000000 )); }
setseen() { awk -F'\t' -v OFS='\t' -v id="$1|$ALIVE" -v s="$2" '$1 == id {$4 = s} 1' "$T/w.tsv" > "$T/w.tmp" && mv "$T/w.tmp" "$T/w.tsv"; }
holdlock() { rm -f "$T/held"; ( exec 9>>"$T/ledger.lock"; flock 9; echo LOCKED > "$T/held"; sleep 60 ) & HOLDER=$!
  for _ in $(seq 50); do [ -e "$T/held" ] && break; sleep 0.1; done; }
freelock() { [ -n "$HOLDER" ] && { kill $HOLDER 2>/dev/null; wait $HOLDER 2>/dev/null; }; HOLDER=; }

# H: 20 non-heads together, then the head
fx "$TOP/h" "$SP"; env1
for i in $(seq 2 21); do ( c="w$(printf %02d $i) #$((900 + i))"; o=$(SLOTPICK_TAGHINT="$c" SLOTPICK_WAITER_ID="$c|$ALIVE" SLOTPICK_HOLD_OK=1 bash "$T/slotpick.sh" b c 2>/dev/null); echo "$? $o" > "$T/nh.$i" ) & NHP="${NHP:-} $!"; done; wait $NHP
nhok=0; for i in $(seq 2 21); do [ "$(cat "$T/nh.$i")" = "4 HOLD" ] && nhok=$((nhok + 1)); done
ok H1 "20 non-head callers all answered WAIT (exit 4, HOLD), none picked ($nhok/20)" '[ $nhok = 20 ]'
ok H2 "no pick line in the ledger before the head's call" '[ "$(grep -vc "^#" "$T/ledger")" = 0 ]'
call "head #111"
ok H3 "the head is picked: exit 0, a slot, in under 3 s (${el} ms)" '[ "$rc" = 0 ] && { [ "$out" = b ] || [ "$out" = c ]; } && [ "$el" -lt 3000 ]'
ok L1 "answers log: 21 lines, the head's line ends in its slot" '[ "$(wc -l < "$T/answers.log" 2>/dev/null)" = 21 ] && grep -qE "^[0-9]+ head #111 [bc]$" "$T/answers.log"'
echo "  non-head answer words: $(grep -oE "^[0-9]+ w[0-9]{2} #9[0-9]{2} [^ ]+$" "$T/answers.log" 2>/dev/null | awk '{print $4}' | sort | uniq -c | tr '\n' ' ')"
ok L2 "answers log: each non-head line names its hint and a no-pick word (WAIT:, WAIT-UNLOCKED: or HOLD:)" '[ "$(grep -cE "^[0-9]+ w[0-9]{2} #9[0-9]{2} (WAIT:|WAIT-UNLOCKED:|HOLD:)$" "$T/answers.log" 2>/dev/null)" = 20 ]'

# R: rank-30 seen 60 s ago, lock held
fx "$TOP/r" "$SP"; env1; setseen "w30 #930" $(( $(date +%s) - 60 )); holdlock
L0=$(sha256sum < "$T/ledger"); W0=$(sha256sum < "$T/w.tsv")
call "w30 #930"
ok R1 "rank 30, seen 60 s: exit 4 + HOLD in under 1.5 s (${el} ms)" '[ "$rc" = 4 ] && [ "$out" = HOLD ] && [ "$el" -lt 1500 ]'
ok R2 "stderr says WAIT-UNLOCKED, never lock busy; no lockbusy side-file line" 'grep -q "^slotpick: WAIT-UNLOCKED: you are w30 #930|.*30th" "$T/err" && ! grep -q "lock busy" "$T/err" && [ ! -s "$T/ledger.lockbusy" ]'
ok R3 "ledger and waiters byte-identical (no write)" '[ "$(sha256sum < "$T/ledger")" = "$L0" ] && [ "$(sha256sum < "$T/w.tsv")" = "$W0" ]'
freelock

# S: same waiter seen 310 s ago, lock free: takes the lock, seen refreshed
fx "$TOP/s" "$SP"; env1; setseen "w30 #930" $(( $(date +%s) - 310 ))
call "w30 #930"; sn=$(awk -F'\t' -v id="w30 #930|$ALIVE" '$1 == id {print $4}' "$T/w.tsv")
ok S1 "rank 30, seen 310 s: not cut (no WAIT-UNLOCKED), exit 4 + HOLD" '[ "$rc" = 4 ] && [ "$out" = HOLD ] && ! grep -q WAIT-UNLOCKED "$T/err"'
ok S2 "its seen is refreshed under the lock (now - ${sn:+$(( $(date +%s) - sn ))}s)" '[ -n "$sn" ] && [ $(( $(date +%s) - sn )) -le 5 ]'

# T: rank-5 seen 60 s ago, lock held: goes to the lock
fx "$TOP/t" "$SP"; env1; setseen "w05 #905" $(( $(date +%s) - 60 )); holdlock
call "w05 #905"
ok T1 "rank 5 is never cut: it waits on the lock (lock busy HOLD)" '[ "$rc" = 4 ] && grep -q "HOLD: lock busy" "$T/err" && ! grep -q WAIT-UNLOCKED "$T/err"'
freelock

# U: rank-30, class changed (now class 1 by class-release), lock held: goes to the lock
fx "$TOP/u" "$SP"; env1; setseen "w30 #930" $(( $(date +%s) - 60 )); printf '111\n930\n' > "$T/class-release.txt"; holdlock
call "w30 #930"
ok U1 "class changed: not cut, it waits on the lock" '[ "$rc" = 4 ] && grep -q "HOLD: lock busy" "$T/err" && ! grep -q WAIT-UNLOCKED "$T/err"'
freelock

# P: PACE parity against the live base copy
pace() { fx "$1" "$2"; env1; export SLOTPICK_HOST_GAP_S=120 SLOTPICK_PICK_CHARGE=6 SLOTPICK_GAP_FLOOR_LOAD=1; local n; n=$(date +%s)
  printf '# 1 seed line\nb %s\nc %s\n' $((n - 30)) $((n - 40)) > "$T/ledger"; echo 20 > "$T/LOAD-HOLD"; call "head #111"; }
pace "$TOP/p0" "$BASE"; P0=$(grep -o 'HOLD: PACE:.*' "$T/err" | head -n 1); G0=$(sed -E 's/^# [0-9]+ /# T /; s/ [0-9]{10}$/ T/' "$T/ledger")
pace "$TOP/p1" "$SP"; P1=$(grep -o 'HOLD: PACE:.*' "$T/err" | head -n 1); G1=$(sed -E 's/^# [0-9]+ /# T /; s/ [0-9]{10}$/ T/' "$T/ledger")
echo "  PACE base: $P0"; echo "  PACE file: $P1"
ok P1 "the same HOLD: PACE: line as the live base" '[ -n "$P0" ] && [ "$P0" = "$P1" ]'
ok P2 "the same ledger as the live base (epochs normalised)" '[ "$G0" = "$G1" ]'

echo "RESULT pass=$pass fail=$fail${FAILED:+ failed:$FAILED} mode=$MODE file=$SP sha=$(sha256sum "$SP" | cut -c1-16)"
[ "$fail" = 0 ]
