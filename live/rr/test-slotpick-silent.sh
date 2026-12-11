#!/bin/bash
# test-slotpick-silent.sh [slotpick-file] (L6 12 Dec; XO order B (D): the silent-head rule, SLOTPICK_HEAD_SILENT_S, default 120 s). Harness =
# test-slotpick-ordered.sh lines 8-33 (temp dirs, stub bh.sh over fixture files: no ssh, nothing launched). The waiter prune stays at 600 s.
# Default file: rr/slotpick.sh.new-silent. CONTROL: today's rr/slotpick.sh must FAIL s1 and s4. In plain English: a queue head that stopped
# asking steps aside after 2 minutes, a head that is still asking does not, and the one that stepped aside gets its place back.
set -u; RR=/var/tmp/example-lane/rr
SP=${1:-$RR/slotpick.sh.new-silent}
T=$(mktemp -d /tmp/l6-spo.XXXX); ALIVE=; trap '[ -n "$ALIVE" ] && kill $ALIVE 2>/dev/null; rm -rf "${T:?}"' EXIT
pass=0; fail=0; FAILED=
ok() { if eval "$3"; then pass=$((pass + 1)); echo "PASS $1 $2"; else fail=$((fail + 1)); FAILED="$FAILED $1"; echo "FAIL $1 $2 (out='${out:-}' rc=${rc:-} err=$(tail -n 2 "$T/err" 2>/dev/null | tr '\n' ' ' | cut -c1-260))"; fi; }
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
export SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0
sleep 600 & ALIVE=$!
printf '111\n' > "$T/class-release.txt"; printf '222\n' > "$T/class-members.txt"; printf '333\n' > "$T/class-onething.txt"
reset() { rm -f "$T/ledger" "$T/w.tsv" "$T/PRIO-PRS.txt"; touch "$T/PICKER-ORDERED"; }
addw() { local now; now=$(date +%s); printf '%s\t%s\t%s\t%s\t%s\t0\t%s\n' "$1" "$2" $((now - $3)) $((now - $4)) "$5" "$6" >> "$T/w.tsv"; }
call() { local id=$1 hint=$2; shift 2; out=$(env ${id:+SLOTPICK_WAITER_ID="$id"} ${hint:+SLOTPICK_TAGHINT="$hint"} SLOTPICK_HOLD_OK=1 "$@" bash "$T/slotpick.sh" b c 2>"$T/err"); rc=$?; }
picked() { [ "$rc" = 0 ] && { [ "$out" = b ] || [ "$out" = c ]; }; }
held() { [ "$rc" = 4 ] && [[ "$out" == HOLD* ]]; }
enq() { awk -F'\t' -v i="$1" '$1 == i {print $3}' "$T/w.tsv" 2>/dev/null; }
export SLOTPICK_WAITER_STALE_S=600
# s1 a class-2 head silent 150 s (alive pid): the class-3 caller picks; the silent head is NOT pruned (keeps its line)
reset; addw sil 2 900 150 $ALIVE "s #222"; call me "m #333"
ok s1 "silent head (150 s) steps aside: the class-3 caller picks, the head keeps its line" 'picked && [ -n "$(enq sil)" ]'
# s2 a class-2 head that asked 60 s ago (a normal 60 s HOLD sleep): it still holds the line
reset; addw act 2 900 60 $ALIVE "a #222"; call me "m #333"
ok s2 "active head (60 s) keeps the line: the class-3 caller waits" 'held && grep -q "WAIT: head is act (class 2" "$T/err"'
# s3 SLOTPICK_HEAD_SILENT_S=0 = off: the silent head holds the line as before
reset; addw sil 2 900 150 $ALIVE "s #222"; call me "m #333" SLOTPICK_HEAD_SILENT_S=0
ok s3 "rule off (0): the silent head holds the line as before" 'held && grep -q "WAIT: head is sil (class 2" "$T/err"'
# s4 the silent head asks again: it is the head again, with its old enq (place kept), and picks
reset; addw sil 2 900 150 $ALIVE "s #222"; addw me 3 100 0 $ALIVE "m #333"; e0=$(enq sil); call sil "s #222"
ok s4 "the silent head asks again: it picks from its old place" 'picked'
echo "SLOTPICK-SILENT-TEST pass=$pass fail=$fail ($SP)"; [ $fail = 0 ]
