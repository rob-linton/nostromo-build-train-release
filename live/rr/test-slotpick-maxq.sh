#!/bin/bash
# test-slotpick-maxq.sh [slotpick-file] [reference-file] (L6 20 Dec, XO + observer YES 12:28, optimiser trial): the DEPTH CAP
# (rr/SLOTPICK-MAX-QUEUED, "max <n>"). Harness = test-slotpick-ordered.sh lines 8-33: temp dirs under /var/tmp, a stub bh.sh that
# reads fixture lock files (no ssh, nothing launched); every state path (ledger, waiters, answers log, class files, the cap file)
# is inside the temp dir. Defaults: rr/slotpick.sh.new-maxq against the reference rr/slotpick.sh. Exit 0 = every arm PASS.
# In plain English: with no cap file the picker answers exactly as today; with "max 1" a row is not bound to a slot that already
# has a row queued, it waits in the picker instead and keeps its place, an empty slot still takes the head, class order still holds,
# and a broken cap file is ignored.
set -u; RR=/var/tmp/example-lane/rr
SP=${1:-$RR/slotpick.sh.new-maxq}; REF=${2:-$RR/slotpick.sh}
T=$(mktemp -d /var/tmp/l6-maxq.XXXX); ALIVE=; trap '[ -n "$ALIVE" ] && kill $ALIVE 2>/dev/null; rm -rf "${T:?}"' EXIT
pass=0; fail=0; FAILED=
ok() { if eval "$3"; then pass=$((pass + 1)); echo "PASS $1 $2"; else fail=$((fail + 1)); FAILED="$FAILED $1"; echo "FAIL $1 $2 (out='${out:-}' rc=${rc:-} err=$(tail -n 2 "$D/err" 2>/dev/null | tr '\n' ' ' | cut -c1-300))"; fi; }
for h in worker_a worker_b; do mkdir -p "$T/fix/$h/locks"; done
hl() { echo "HOSTLOAD $2 96 2 $2" > "$T/fix/$1/.slotpick-hostload"; }
# mk <host> <slot> none|<lines>: a lock file with one HOLDER line and <lines>-1 WAITING lines (the real queue format)
mk() { mkdir -p "$T/fix/$1/review_lane-$2/remote-target-l6/debug/deps"; rm -f "$T/fix/$1/locks/BUILD-VM-IN-USE-${2^^}.lock"
  [ "$3" = none ] && return; local f="$T/fix/$1/locks/BUILD-VM-IN-USE-${2^^}.lock" k; echo 'HOLDER {}' > "$f"
  for k in $(seq 2 "$3"); do echo 'WAITING {}' >> "$f"; done; }
cat > "$T/bh.sh" <<'EOF'
#!/bin/bash
HOME=$FIX/$1 bash -c "$3"
EOF
hl worker_a 60.0; hl worker_b 60.0
export SLOTPICK_BH="$T/bh.sh" FIX="$T/fix" SLOTPICK_COLD_MIN=0 SLOTPICK_COLD_MIN_WORKER_B=0 SLOTPICK_SAMPLE=0
export SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0
sleep 600 & ALIVE=$!
# two run dirs: N (file under test) and R (reference); each has its own copy, ledger, waiters, answers log and class files
for d in N R; do mkdir -p "$T/$d"; printf '111\n' > "$T/$d/class-release.txt"; printf '222\n' > "$T/$d/class-members.txt"; printf '333\n' > "$T/$d/class-onething.txt"
  cp "$RR/slotdefault.sh" "$T/$d/"; done
cp "$SP" "$T/N/slotpick.sh"; cp "$REF" "$T/R/slotpick.sh"
reset() { local d; for d in N R; do rm -f "$T/$d/ledger" "$T/$d/ledger.lock" "$T/$d/w.tsv" "$T/$d/first-ask.tsv" "$T/$d/slotpick-last-crit" "$T/$d/SLOTPICK-MAX-QUEUED" "$T/$d/slotpick-answers.log"
  if [ "${1:-on}" = on ]; then touch "$T/$d/PICKER-ORDERED"; else rm -f "$T/$d/PICKER-ORDERED"; fi
  echo "111 crit=redfix until=$(( $(date +%s) + 3600 )) who=fixture why=class-1-route" > "$T/$d/crit-prs.txt"; done; }   # the only class-1 route today (class lists retired 12 Dec)
addw() { local now; now=$(date +%s); printf '%s\t%s\t%s\t%s\t%s\t0\t%s\n' "$1" "$2" $((now - $3)) $((now - $4)) "$5" "$6" >> "$T/N/w.tsv"; }
cap() { printf '%s\n' "$1" > "$T/N/SLOTPICK-MAX-QUEUED"; }
# call <dir N|R> <waiter id> <hint> <letters...>
call() { local d=$1 id=$2 hint=$3; shift 3; D="$T/$d"
  out=$(cd "$D" && env SLOTPICK_LEDGER="$D/ledger" SLOTPICK_ORDERED_FLAG="$D/PICKER-ORDERED" SLOTPICK_WAITERS="$D/w.tsv" SLOTPICK_CLASS_DIR="$D" \
    SLOTPICK_CLASS4_JSON="$D/c4.json" SLOTPICK_ANSWERS_LOG="$D/slotpick-answers.log" SLOTPICK_CRITLIST="$D/crit-prs.txt" SLOTPICK_FIRSTASK="$D/first-ask.tsv" ${id:+SLOTPICK_WAITER_ID="$id"} ${hint:+SLOTPICK_TAGHINT="$hint"} \
    SLOTPICK_HOLD_OK=1 bash "$D/slotpick.sh" "$@" 2>"$D/err"); rc=$?; }
enq() { awk -F'\t' -v i="$1" '$1 == i {print $3}' "$T/N/w.tsv" 2>/dev/null; }
held() { [ "$rc" = 4 ] && [[ "$out" == HOLD* ]]; }
norm() { sed -E 's/[0-9]{10}/E/g; s/waiting [0-9]+s/waiting Ns/g; s/seen [0-9]+s/seen Ns/g'; }

# 1 file ABSENT: the file under test answers exactly as the reference (stdout, exit code, normalised stderr), in 8 states,
#   ordered picker on and off
same=1; diffs=
for flag in on off; do for st in "none 1" "1 2" "2 2" "2 3" "none none"; do set -- $st
  reset $flag; mk worker_a b "$1"; mk worker_a c "$2"; call N n1 "a #555" b c; o1=$out; r1=$rc; e1=$(norm < "$T/N/err")
  reset $flag; mk worker_a b "$1"; mk worker_a c "$2"; call R n1 "a #555" b c; o2=$out; r2=$rc; e2=$(norm < "$T/R/err")
  [ "$o1|$r1|$e1" = "$o2|$r2|$e2" ] || { same=0; diffs="$diffs [$flag b=$1 c=$2: new '$o1' $r1 ref '$o2' $r2]"; }; done; done
out=; rc=; D=$T/N; ok 1 "file absent: identical answers to the reference in 10 states (ordered on/off)$diffs" '[ $same = 1 ]'

# 2 max 1: the only candidate slot has 1 row queued (holder + 1 waiter): WAIT (exit 4, HOLD), DEPTH-CAP line, waiter line kept
reset on; mk worker_a c 2; cap "max 1"; call N q2 "q #555" c; e2=$(enq q2)
ok 2a "max 1, only slot c has 1 queued: WAIT/HOLD rc 4, DEPTH-CAP said, waiter kept" 'held && grep -q "WAIT: DEPTH-CAP max 1" "$T/N/err" && [ -n "$e2" ]'
call N q2 "q #555" c
ok 2b "the retry keeps its place (same enq) and still waits" 'held && [ "$(enq q2)" = "$e2" ] && [ "$(grep -c "^q2	" "$T/N/w.tsv")" = 1 ]'
ok 2c "no pick line was written to the ledger" '! grep -qE "^c [0-9]+" "$T/N/ledger" 2>/dev/null'
# both candidates at the cap (b holder+1, c holder+2): WAIT
reset on; mk worker_a b 2; mk worker_a c 3; cap "max 1"; call N q2 "q #555" b c
ok 2d "max 1, every candidate has 1+ queued: WAIT" 'held && grep -q "DEPTH-CAP" "$T/N/err"'
# a slot with a holder and NO waiter has 0 queued: still bound under max 1 (the deep slot c is skipped)
reset on; mk worker_a b 1; mk worker_a c 2; cap "max 1"; call N q2 "q #555" b c
ok 2e "max 1: holder-only slot b (0 queued) is bound, c (1 queued) is not a candidate" '[ "$rc" = 0 ] && [ "$out" = b ] && grep -q "not candidates, slot(queued): c(1)" "$T/N/err"'
# max 2 admits a slot with 1 queued
reset on; mk worker_a c 2; cap "max 2"; call N q2 "q #555" c
ok 2f "max 2: a slot with 1 queued is still bound" '[ "$rc" = 0 ] && [ "$out" = c ]'
# a pick made on an EMPTY slot in the last 90 s: that row becomes the holder, so the next caller would be the first queued: bound under max 1;
# a second recent pick there makes 1 queued: WAIT
reset on; mk worker_a c none; cap "max 1"; echo "c $(( $(date +%s) - 10 ))" > "$T/N/ledger"; call N q2 "q #555" c
ok 2g "max 1: one recent pick on an empty slot counts as its holder: bound" '[ "$rc" = 0 ] && [ "$out" = c ]'
reset on; mk worker_a c none; cap "max 1"; { echo "c $(( $(date +%s) - 20 ))"; echo "c $(( $(date +%s) - 10 ))"; } > "$T/N/ledger"; call N q2 "q #555" c
ok 2h "max 1: two recent picks on an empty slot = 1 queued: WAIT" 'held && grep -q "DEPTH-CAP" "$T/N/err"'

# 2i max 2 (the trial value, observer 13:02): a slot with 2 queued (holder + 2 waiters) answers WAIT, with the optimiser's CAP line
reset on; mk worker_a c 3; cap "max 2"; call N q2 "q #555" c
ok 2i "max 2: a slot with 2 queued answers WAIT; 'WAIT: CAP head=light room=-' said" 'held && grep -q "WAIT: DEPTH-CAP max 2" "$T/N/err" && grep -q "WAIT: CAP head=light room=-" "$T/N/err"'
# 2j room=: slot b has 0 queued but its holder is older than the stale limit (left out by the stale rule), c is at the cap:
#   WAIT, and the CAP line names b as room the call could not take
reset on; mk worker_a c 2; mkdir -p "$T/fix/worker_a/review_lane-b/remote-target-l6/debug/deps"
printf 'HOLDER {"since_utc":"%s"}\n' "$(date -u -d '-3 hours' +%Y-%m-%dT%H:%M:%SZ)" > "$T/fix/worker_a/locks/BUILD-VM-IN-USE-B.lock"
cap "max 1"; call N q2 "q #555" b c
ok 2j "max 1: stale holder-only slot b skipped, c at the cap: WAIT and 'room=b'" 'held && grep -q "WAIT: CAP head=light room=b" "$T/N/err"'
# 3 max 1, an empty slot exists: the picker's head is bound to it and leaves the waiters list
reset on; mk worker_a b none; mk worker_a c 3; cap "max 1"; addw h3 3 300 0 $ALIVE "h #333"; addw t5 5 200 0 $ALIVE "t #555"
call N h3 "h #333" b c
ok 3 "max 1: the head (class 3) takes the empty slot b; its waiter line is dropped; the class-5 waiter keeps its line" '[ "$rc" = 0 ] && [ "$out" = b ] && [ -z "$(enq h3)" ] && [ -n "$(enq t5)" ]'

# 4 class order under the cap: a class 1 waiter is answered before an OLDER class 5 waiter
reset on; mk worker_a b none; mk worker_a c 3; cap "max 1"; addw o5 5 600 0 $ALIVE "o #555"; addw n1 1 60 0 $ALIVE "n #111"
call N o5 "o #555" b c; r4a=$rc; o4a=$out; grep -q "WAIT: head is n1 (class 1" "$T/N/err"; g4=$?
call N n1 "n #111" b c
ok 4 "class 1 (newer) before class 5 (older): o5 held behind n1, then n1 takes b; o5 keeps its line" '[ $r4a = 4 ] && [ "$o4a" = HOLD ] && [ $g4 = 0 ] && [ "$rc" = 0 ] && [ "$out" = b ] && [ -n "$(enq o5)" ]'
# and when the class-1 head is at the cap it waits too, still first in line (the class-5 waiter does not jump it)
reset on; mk worker_a c 2; cap "max 1"; addw o5 5 600 0 $ALIVE "o #555"; addw n1 1 60 0 $ALIVE "n #111"
call N n1 "n #111" c; r4b=$rc; call N o5 "o #555" c
ok 4b "max 1, the only slot is deep: the class-1 head waits (DEPTH-CAP) and the class-5 waiter is held behind it" '[ $r4b = 4 ] && held && grep -q "WAIT: head is n1 (class 1" "$T/N/err"'

# 5 malformed file: answers as with no file (the deep slot c is bound), one "no valid" say line
bad=0; for m in "max 0" "max x" "maximum 1" "max 1 2" "" "max -1"; do
  reset on; mk worker_a c 3; cap "$m"; call N q5 "q #555" c
  { [ "$rc" = 0 ] && [ "$out" = c ] && grep -q "has no valid" "$T/N/err"; } || { bad=1; echo "  malformed '$m': out='$out' rc=$rc"; }; done
out=; rc=; D=$T/N; ok 5 "malformed cap file (6 forms): ignored, the deep slot is bound as today, a 'no valid' line said" '[ $bad = 0 ]'

echo "maxq: $pass PASS, $fail FAIL${FAILED:+ (failed:$FAILED)}"; [ $fail = 0 ]
