#!/bin/bash
# test-slotpick-aging.sh [slotpick-file] (L6 9 Dec 21:3xZ; observer direction via XO, Captain's never-stop order): stub test of
# the AGING rule (one class per SLOTPICK_AGE_STEP_S waited, never above class 2, waited from the row's FIRST ask carried through
# re-placers via rr/slotpick-first-ask.tsv). Harness as test-slotpick-ordered2.sh: temp dirs, a stub bh.sh, nothing launched.
# Default file: rr/slotpick.sh.aging.new. CONTROL: run against rr/slotpick.sh (live): arms A1 and A6b must FAIL there.
set -u; RR=/var/tmp/example-lane/rr
SP=${1:-$RR/slotpick.sh.aging.new}
T=$(mktemp -d /tmp/l6-spa.XXXX); ALIVE=; trap '[ -n "$ALIVE" ] && kill $ALIVE 2>/dev/null; rm -rf "${T:?}"' EXIT
pass=0; fail=0; FAILED=
ok() { if eval "$3"; then pass=$((pass + 1)); echo "PASS $1 $2"; else fail=$((fail + 1)); FAILED="$FAILED $1"; echo "FAIL $1 $2 (out='${out:-}' rc=${rc:-} err=$(grep -E 'WAIT|HOLD|PICK' "$T/err" 2>/dev/null | tail -n 2 | tr '\n' ' ' | cut -c1-300))"; fi; }
cp "$SP" "$T/slotpick.sh"; cp "$RR/slotdefault.sh" "$T/"
for h in worker_a worker_b; do mkdir -p "$T/fix/$h/locks"; done
hl() { echo "HOSTLOAD $2 96 2 $2" > "$T/fix/$1/.slotpick-hostload"; }
mk() { mkdir -p "$T/fix/$1/review_lane-$2/remote-target-l6/debug/deps"; rm -f "$T/fix/$1/locks/BUILD-VM-IN-USE-${2^^}.lock"
  [ "$3" = none ] && return; : > "$T/fix/$1/locks/BUILD-VM-IN-USE-${2^^}.lock"; for _ in $(seq "$3"); do echo 'HOLDER {}' >> "$T/fix/$1/locks/BUILD-VM-IN-USE-${2^^}.lock"; done; }
cat > "$T/bh.sh" <<'EOF'
#!/bin/bash
HOME=$FIX/$1 bash -c "$3"
EOF
hl worker_a 60.0; hl worker_b 60.0; mk worker_a b none; mk worker_a c 1; mk worker_b 9 none; mk worker_b 4 1
export SLOTPICK_BH="$T/bh.sh" FIX="$T/fix" SLOTPICK_LEDGER="$T/ledger" SLOTPICK_COLD_MIN=0 SLOTPICK_COLD_MIN_WORKER_B=0
export SLOTPICK_ORDERED_FLAG="$T/PICKER-ORDERED" SLOTPICK_WAITERS="$T/w.tsv" SLOTPICK_CLASS_DIR="$T" SLOTPICK_CLASS4_JSON="$T/c4.json"
export SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0 SLOTPICK_FIRSTASK="$T/fa.tsv"
sleep 600 & ALIVE=$!
printf '111\n' > "$T/class-release.txt"; printf '222\n' > "$T/class-members.txt"; printf '333\n' > "$T/class-onething.txt"
reset() { rm -f "$T/ledger" "$T/w.tsv" "$T/fa.tsv"; touch "$T/PICKER-ORDERED"; }
addw() { local now; now=$(date +%s); printf '%s\t%s\t%s\t%s\t%s\t0\t%s\n' "$1" "$2" $((now - $3)) $((now - $4)) "$5" "$6" >> "$T/w.tsv"; }
addfa() { local now; now=$(date +%s); printf '%s\t%s\t%s\n' "$1" $((now - $2)) $((now - $3)) >> "$T/fa.tsv"; }
call() { local id=$1 hint=$2; shift 2; out=$(env ${id:+SLOTPICK_WAITER_ID="$id"} ${hint:+SLOTPICK_TAGHINT="$hint"} SLOTPICK_HOLD_OK=1 "$@" bash "$T/slotpick.sh" b c 2>"$T/err"); rc=$?; }
picked() { [ "$rc" = 0 ] && { [ "$out" = b ] || [ "$out" = c ]; }; }
held() { [ "$rc" = 4 ] && [[ "$out" == HOLD* ]]; }
enq() { awk -F'\t' -v i="$1" '$1 == i {print $3}' "$T/w.tsv" 2>/dev/null; }
faf() { awk -F'\t' -v k="$1" '$1 == k {print $'"$2"'}' "$T/fa.tsv" 2>/dev/null; }

# A1 a starved row, re-placed under a new waiter id (wx-replace / old-giveup: same hint), rises: first ask 130 min ago, its old
# line left 1 min ago -> class 5 - 2 = 3; it ties a fresh class-3 row and, older, takes the start.
reset; addfa "s #555" 7800 60; addw w3 3 600 0 $ALIVE "t #333"
call s2 "s #555"; ok A1 "starved re-placed class-5 row (first ask 130 min ago) rises to 3 and picks ahead of a fresh class 3" 'picked'
# A5 the pick deletes the hint's first-ask entry: the next row with that hint starts fresh
ok A5 "a pick deletes the hint's first-ask entry" '[ -z "$(faf "s #555" 2)" ]'
# A2 a fresh class-5 row does not jump a class-4 waiter
reset; addw w4 4 300 0 $ALIVE "u #444"
call f "f #555"; ok A2 "fresh class 5 stays behind a class-4 waiter" 'held && grep -q "WAIT: head is w4 (class 4" "$T/err"'
# A2b an entry whose line left more than the gap (60 min) ago is not reused: the row starts fresh
reset; addfa "g #555" 36000 7200; addw w4 4 300 0 $ALIVE "u #444"
call g "g #555"; ok A2b "first-ask entry stale (left 2 h ago) is not reused: fresh class 5 held" 'held && [ $(( $(date +%s) - $(enq g) )) -lt 30 ]'
# A3 class 1 is never displaced: a 10-hour starved row waits behind a fresh class-1 row
reset; addfa "s #555" 36000 60; addw w1 1 10 0 $ALIVE "r #111"
call s3 "s #555"; ok A3 "10 h starved row held behind a fresh class 1" 'held && grep -q "WAIT: head is w1 (class 1" "$T/err"'
# A4 nothing rises above class 2: the 10 h row reports class 2 (not 1), and an older class-2 row stays ahead of it
reset; addfa "s #555" 36000 60; addw w2 2 40000 0 $ALIVE "m #222"
call s4 "s #555"; ok A4 "10 h starved row tops out at class 2 and waits behind an older class 2" 'held && grep -q "WAIT: head is w2 (class 2" "$T/err" && grep -q "you are s4 (class 2)" "$T/err"'
# A4b a class-2 and a class-3 waiter are not moved below 2 / class 2 itself never rises
reset; addw w2 2 40000 0 $ALIVE "m #222"; addw w1 1 5 0 $ALIVE "r #111"
call w2 "m #222"; ok A4b "an 11 h class-2 waiter stays class 2 behind a fresh class 1" 'held && grep -q "WAIT: head is w1 (class 1" "$T/err" && grep -q "you are w2 (class 2)" "$T/err"'
# A6 the prune stamps <last> on a removed line's entry; a re-ask within the gap inherits <first>
reset; DEAD=4194000; while [ -d /proc/$DEAD ]; do DEAD=$((DEAD - 1)); done   # a pid with no process (a killed child would run the EXIT trap)
addfa "x #555" 5000 5000; addw xold 5 5000 0 $DEAD "x #555"; addw w4 4 30 0 $ALIVE "u #444"
call w4 "u #444"; l3=$(faf "x #555" 3)
ok A6 "the prune of a dead line stamps its first-ask entry's last = now" '[ -n "$l3" ] && [ $(( $(date +%s) - l3 )) -lt 30 ] && [ -z "$(enq xold)" ]'
reset2() { rm -f "$T/ledger" "$T/w.tsv"; touch "$T/PICKER-ORDERED"; }
reset2; addw w4 4 30 0 $ALIVE "u #444"; f0=$(faf "x #555" 2)
call x2 "x #555"; ok A6b "the re-ask inherits first (5000 s ago): class 5 - 1 = 4, older than w4, picks" 'picked && [ -n "$f0" ]'
# A7 a waiter keeps its enq across calls (no reset by aging) and the first-ask file stays one line per hint
reset; addw w1 1 10 0 $ALIVE "r #111"; for k in 1 2 3; do call k1 "k #555"; done; e1=$(enq k1)
ok A7 "three calls: one waiter line, one first-ask line, enq kept" '[ "$(grep -c "^k1	" "$T/w.tsv")" = 1 ] && [ "$(grep -c "^k #555	" "$T/fa.tsv")" = 1 ] && [ "$(faf "k #555" 2)" = "$e1" ]'
echo "TOTAL pass=$pass fail=$fail${FAILED:+ failed:$FAILED}"
[ "$fail" = 0 ]
