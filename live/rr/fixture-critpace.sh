#!/bin/bash
# fixture.sh <slotpick file> [reference file] (L6 13 Dec; XO, observer YES, Captain 'Yes, build it'; 4-h CRIT pacing trial).
# Stub test of the CRIT pacing trial. Temp dirs only; a stub bh.sh runs the picker's host read against fixture homes (the
# test-slotpick-ordered2.sh approach: HOME=<fixture>/<host>, a .slotpick-hostload file gives the 5-min load), so no ssh, nothing
# launched. The picker runs with the ordered picker ON (rr/PICKER-ORDERED in the temp dir) and the class lists retired, as live.
# Reference (REQUIRED second argument: the pre-trial slotpick) is used by the identity cases (e2, h, i). Exit 0 = every case PASS.
set -u
SP=${1:?usage: fixture.sh <slotpick file> [reference]}; HERE=$(cd "$(dirname "$0")" && pwd); REF=${2:?usage: fixture.sh <slotpick file> <reference = the pre-trial slotpick, e.g. rr/slotpick.sh.bak-l6-critpace-20261213T141641Z> (required, observer 13 Dec)}
T=$(mktemp -d /tmp/lane_six/critpace-stage/fx.XXXX); ALIVE=; trap '[ -n "$ALIVE" ] && kill $ALIVE 2>/dev/null; rm -rf "${T:?}"' EXIT
sleep 900 & ALIVE=$!
pass=0; fail=0; FAILED=
ok() { if eval "$3"; then pass=$((pass + 1)); echo "PASS $1 $2"; else fail=$((fail + 1)); FAILED="$FAILED $1"
  echo "FAIL $1 $2 (out='${out:-}' rc=${rc:-} err=$(tail -n 2 "$D/err" 2>/dev/null | tr '\n' ' ' | cut -c1-300))"; fi; }
for h in worker_a worker_b; do mkdir -p "$T/fix/$h/locks"; for x in b c 9 4; do mkdir -p "$T/fix/$h/review_lane-$x/remote-target-l6/debug/deps"; done; done
cat > "$T/bh.sh" <<'EOF'
#!/bin/bash
HOME=$FIX/$1 bash -c "$3"
EOF
hl() { echo "HOSTLOAD $2 96 2 $2" > "$T/fix/$1/.slotpick-hostload"; }
loads() { hl worker_a "$1"; hl worker_b "$2"; }
export SLOTPICK_BH="$T/bh.sh" FIX="$T/fix" SLOTPICK_COLD_MIN=0 SLOTPICK_COLD_MIN_WORKER_B=0 SLOTPICK_WAITER_PID=$ALIVE SLOTPICK_HOLD_OK=1
unset SLOTPICK_CRIT SLOTPICK_CRITPACE_FILE SLOTPICK_CRITPACE_LOG SLOTPICK_CRITPACE_STATE SLOTPICK_HOST_GAP_S SLOTPICK_PICK_CHARGE SLOTPICK_LEDGER SLOTPICK_TIMING
# fresh picker dir <d> holding the file <f> (its rr/: LOAD-HOLD 90, PICKER-ORDERED, empty ledger)
fresh() { D=$1; rm -rf "$D"; mkdir -p "$D"; cp "$2" "$D/slotpick.sh"; echo 90 > "$D/LOAD-HOLD"; touch "$D/PICKER-ORDERED" "$D/ledger"; }
trial() { echo "# trial file (fixture)" > "$D/CRIT-PACE-TRIAL"; echo "until $(( $(date +%s) + ${1:-3600} ))" >> "$D/CRIT-PACE-TRIAL"; }
# call <crit 0|1> <hint> [env...]: one pick in $D, letters b c (worker_a) 9 4 (worker_b)
N=0; call() { local cr=$1 hint=$2; shift 2; N=$((N + 1))
  out=$(cd "$D" && env SLOTPICK_LEDGER="$D/ledger" SLOTPICK_WAITER_ID="w$N" SLOTPICK_TAGHINT="$hint" $([ "$cr" = 1 ] && echo SLOTPICK_CRIT=1) "$@" bash "$D/slotpick.sh" b c 9 4 2>"$D/err"); rc=$?; }
picked() { [ "$rc" = 0 ] && [[ " b c 9 4 " == *" $out "* ]]; }
held() { [ "$rc" = 4 ] && [ "$out" = HOLD ]; }
nlog() { [ -r "$D/crit-pace.log" ] && wc -l < "$D/crit-pace.log" || echo 0; }
nstate() { [ -r "$D/slotpick-crit-pace" ] && wc -l < "$D/slotpick-crit-pace" || echo 0; }
seedled() { local now; now=$(date +%s); printf '%s %s\n' b $((now - $1)) 9 $((now - $1)) >> "$D/ledger"; }

# (a) CRIT at load5 95 on both hosts picks during the trial
fresh "$T/a" "$SP"; loads 95.0 95.0; trial; call 1 "l6one16001 #86001"
ok a "CRIT pick at load5 95/95 picks during the trial" 'picked'
# (b) non-CRIT at 95 still HOLDs, even with the trial on
fresh "$T/b" "$SP"; loads 95.0 95.0; trial; call 0 "l6one16002 #86002"
ok b "non-CRIT pick at load5 95/95 HOLDs (LOAD-HOLD 90) during the trial" 'held && grep -q "HOLD: LOAD-HOLD 90:" "$D/err" && [ "$(nlog)" = 0 ]'
# (c) CRIT right after a start on both hosts (inside the 120 s gap, load5 60) picks; a non-CRIT one is held by PACE
fresh "$T/c" "$SP"; loads 60.0 60.0; trial; seedled 5; call 0 "l6one16003 #86003"; c0=$rc; c0o=$out
call 1 "l6one16004 #86004"
ok c "CRIT pick inside the start gap (start 5 s ago on both hosts) picks; non-CRIT is held by PACE" '[ $c0 = 4 ] && [ "$c0o" = HOLD ] && picked && [ "$(nlog)" = 1 ] && grep -q "start(s) in the last 120s" "$D/err"'
# j: the exempt pick's ledger line still counts for the next non-CRIT pick (gap and charge): load5 40 (gap 10 s), no seed
fresh "$T/j" "$SP"; loads 40.0 40.0; trial; seedled 5; call 1 "l6one16005 #86005"; jo=$out; call 0 "l6one16006 #86006"
ok j "the exempt CRIT pick is written to the ledger and counts for the next non-CRIT pick (its host: 2 starts in the gap)" \
  '[ "$rc" = 4 ] && [ "$out" = HOLD ] && [ "$(awk -v x="$jo" '"'"'$1 == x'"'"' "$D/ledger" | wc -l)" = 1 ] && grep -q "2 start(s) in the last 10s" "$D/err"'
# (d) 4 exempt CRIT starts at 95 pick; the 5th inside 600 s is held by the normal rules (LOAD-HOLD 90)
fresh "$T/d" "$SP"; loads 95.0 95.0; trial; dp=0; for k in 1 2 3 4; do call 1 "l6one1601$k #1601$k"; picked && dp=$((dp + 1)); done
call 1 "l6one16015 #86015"; d5o=$out; d5r=$rc; cp "$D/err" "$T/d5err"
ok d1 "4 CRIT picks at 95 inside 600 s all pick (exempt)" '[ $dp = 4 ] && [ "$(nstate)" = 4 ] && [ "$(nlog)" = 4 ]'
ok d2 "the 5th CRIT pick inside 600 s is held by the normal rules (HOLD: LOAD-HOLD 90), no 5th log line" '[ "$d5r" = 4 ] && [ "$d5o" = HOLD ] && grep -q "HOLD: LOAD-HOLD 90:" "$T/d5err" && [ "$(nlog)" = 4 ] && [ "$(nstate)" = 4 ]'
ok d3 "the four log lines count n10=1..4" '[ "$(grep -oE "n10=[0-9]+" "$D/crit-pace.log" 2>/dev/null | tr "\n" " ")" = "n10=1 n10=2 n10=3 n10=4 " ]'
# rolling window: 4 places used but one is 601 s old -> a place is free (n10 counts 4 in window); 4 inside -> held
fresh "$T/d4" "$SP"; loads 95.0 95.0; trial; now=$(date +%s); printf '%s\n' $((now - 601)) $((now - 500)) $((now - 300)) $((now - 10)) > "$D/slotpick-crit-pace"
call 1 "l6one16016 #86016"
ok d4 "rolling 600 s: with 3 places in the window (a 4th 601 s old) a CRIT pick at 95 picks with n10=4; the old entry is dropped" 'picked && grep -q "n10=4$" "$D/crit-pace.log" && [ "$(nstate)" = 4 ]'
fresh "$T/d5" "$SP"; loads 95.0 95.0; trial; now=$(date +%s); printf '%s\n' $((now - 590)) $((now - 500)) $((now - 300)) $((now - 10)) > "$D/slotpick-crit-pace"
call 1 "l6one16017 #86017"
ok d5 "rolling 600 s: 4 places in the window (oldest 590 s): a CRIT pick at 95 HOLDs, nothing logged" 'held && grep -q "HOLD: LOAD-HOLD 90:" "$D/err" && [ "$(nlog)" = 0 ]'
# race: 3 places used, two CRIT pickers at once at 95: exactly one exempt start, the other held
fresh "$T/d6" "$SP"; loads 95.0 95.0; trial; now=$(date +%s); printf '%s\n' $((now - 100)) $((now - 90)) $((now - 80)) > "$D/slotpick-crit-pace"
rp=(); for k in 1 2; do ( cd "$D" && env SLOTPICK_LEDGER="$D/ledger" SLOTPICK_WAITER_ID="race$k" SLOTPICK_TAGHINT="l6one1602$k #1602$k" SLOTPICK_CRIT=1 bash "$D/slotpick.sh" b c 9 4 > "$D/race$k.out" 2> "$D/race$k.err"; echo $? > "$D/race$k.rc" ) & rp+=($!); done; wait "${rp[@]}"
rcs="$(cat "$D/race1.rc" "$D/race2.rc" 2>/dev/null | sort | tr '\n' ' ')"
ok d6 "race: two CRIT pickers at once with 3 places used: one picks (n10=4), one HOLDs; state 4, one log line" '[ "$rcs" = "0 4 " ] && [ "$(nlog)" = 1 ] && [ "$(nstate)" = 4 ] && grep -q "n10=4$" "$D/crit-pace.log"'
# (e) trial absent, past, malformed: CRIT at 95 HOLDs as today, writes no log or state
fresh "$T/e1" "$SP"; loads 95.0 95.0; call 1 "l6one16031 #86031"; e1=$([ "$rc" = 4 ] && [ "$out" = HOLD ] && [ "$(nlog)" = 0 ] && [ "$(nstate)" = 0 ] && echo 1)
fresh "$T/e2" "$SP"; loads 95.0 95.0; trial -5; call 1 "l6one16032 #86032"; e2=$([ "$rc" = 4 ] && [ "$out" = HOLD ] && [ "$(nlog)" = 0 ] && [ "$(nstate)" = 0 ] && echo 1)
fresh "$T/e3" "$SP"; loads 95.0 95.0; echo "until soon" > "$D/CRIT-PACE-TRIAL"; call 1 "l6one16033 #86033"; e3=$([ "$rc" = 4 ] && [ "$out" = HOLD ] && [ "$(nlog)" = 0 ] && echo 1)
fresh "$T/e4" "$SP"; loads 95.0 95.0; trial; chmod 000 "$D/CRIT-PACE-TRIAL"; call 1 "l6one16034 #86034"; e4=$([ "$rc" = 4 ] && [ "$out" = HOLD ] && [ "$(nlog)" = 0 ] && echo 1)
[ "$(id -u)" = 0 ] && e4=1   # root reads a 000 file: the case does not apply
ok e1 "trial file absent / past / malformed / unreadable: CRIT at 95 HOLDs, no log, no state" '[ "$e1$e2$e3$e4" = 1111 ]'
# e2: trial off, CRIT: byte-identical to the reference (stdout, rc, stderr, ledger, answers log) at several loads and gap states
norm() { sed -E "s#$T/[a-z0-9]+#T#g; s/[0-9]{10}/E/g; s/[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}Z/ISO/g"; }
pair() { local tag=$1 cr=$2 l1=$3 l2=$4 gap=$5 tr=$6 x; shift 6; loads "$l1" "$l2"
  for side in A B; do if [ $side = A ]; then fresh "$T/pa" "$REF"; else fresh "$T/pb" "$SP"; fi
    [ "$gap" -gt 0 ] && seedled "$gap"; [ "$tr" = on ] && trial; [ "$tr" = past ] && trial -5
    [ -n "${PAIRSEED:-}" ] && { now=$(date +%s); for x in $PAIRSEED; do echo $((now - x)); done > "$D/slotpick-crit-pace"; }
    N=0; call "$cr" "l6one16099 #86099" "$@"; echo "$out" > "$D/out"; echo "$rc" > "$D/rc"; done
  for x in out rc err ledger slotpick-answers.log slotpick-waiters.tsv slotpick-last-crit; do
    [ "$( { norm < "$T/pa/$x"; } 2>/dev/null)" = "$( { norm < "$T/pb/$x"; } 2>/dev/null)" ] || { echo "  DIFF $tag $x: $(diff <( { norm < "$T/pa/$x"; } 2>/dev/null) <( { norm < "$T/pb/$x"; } 2>/dev/null) | head -n 4 | tr '\n' ' ' | cut -c1-300)"; return 1; }; done
  [ ! -e "$T/pb/crit-pace.log" ] || { [ "$tr" = on ] && [ "$cr" = 1 ]; } || { echo "  $tag: crit-pace.log written"; return 1; }; return 0; }
same=0; tot=0; for st in "95.0 95.0 0" "60.0 60.0 5" "30.0 30.0 0" "89.0 91.0 0" "101.0 101.0 0" "95.0 60.0 5"; do read -r l1 l2 g <<< "$st"
  for tr in off past; do tot=$((tot + 1)); pair "e2:$st:$tr" 1 "$l1" "$l2" "$g" "$tr" && same=$((same + 1)); done; done
ok e2 "trial absent or past: CRIT picks are byte-identical to the reference ($same/$tot states)" '[ $same = $tot ]'
# (f) an exempt pick writes exactly one crit-pace.log line with the tag hint, host, load5 and n10
fresh "$T/f" "$SP"; loads 95.0 93.5; trial; call 1 "l6one16041 #86041"; fh=; [ "$rc" = 0 ] && { case $out in b|c) fh=worker_a; fl=95.0;; *) fh=worker_b; fl=93.5;; esac; }
ok f "exempt pick: exactly one log line '<ISO> CRIT-PACE-EXEMPT <hint> host=<h> load5=<v> n10=1' naming the picked host" \
  'picked && [ "$(nlog)" = 1 ] && grep -qE "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z CRIT-PACE-EXEMPT l6one16041 #86041 host=$fh load5=$fl n10=1$" "$D/crit-pace.log"'
# env overrides: SLOTPICK_CRITPACE_FILE / _LOG / _STATE
fresh "$T/f2" "$SP"; loads 95.0 95.0; echo "until $(( $(date +%s) + 600 ))" > "$T/f2-trial"; call 1 "l6one16042 #86042" SLOTPICK_CRITPACE_FILE="$T/f2-trial" SLOTPICK_CRITPACE_LOG="$T/f2-log" SLOTPICK_CRITPACE_STATE="$T/f2-state"
ok f2 "env overrides (trial file, log, state) are honoured" 'picked && [ "$(wc -l < "$T/f2-log" 2>/dev/null)" = 1 ] && [ "$(wc -l < "$T/f2-state" 2>/dev/null)" = 1 ] && [ "$(nlog)" = 0 ]'
# (g) CRIT at load5 101 HOLDs (hold 100); 101/95 picks the 95 host
fresh "$T/g" "$SP"; loads 101.0 101.0; trial; call 1 "l6one16051 #86051"
ok g "CRIT at load5 101/101 HOLDs (LOAD-HOLD 100), nothing logged" 'held && grep -q "HOLD: LOAD-HOLD 100:" "$D/err" && [ "$(nlog)" = 0 ] && [ "$(nstate)" = 0 ]'
fresh "$T/g2" "$SP"; loads 101.0 95.0; trial; call 1 "l6one16052 #86052"
ok g2 "CRIT at load5 101 (worker_a) / 95 (worker_b) picks on worker_b" 'picked && { [ "$out" = 9 ] || [ "$out" = 4 ]; } && grep -q "host=worker_b load5=95.0" "$D/crit-pace.log"'
# a CRIT pick the normal rules allow anyway (load5 30, no recent start) uses no place and writes no line
fresh "$T/g3" "$SP"; loads 30.0 30.0; trial; call 1 "l6one16053 #86053"
ok g3 "CRIT pick the normal rules allow (load5 30, no recent start): picks, no log line, no place used" 'picked && [ "$(nlog)" = 0 ] && [ "$(nstate)" = 0 ]'
# d7: the 5th CRIT pick (4 places used) is byte-identical to the reference: the normal rules exactly as today
same=0; tot=0; for st in "95.0 95.0 0" "60.0 60.0 5" "95.0 60.0 5" "30.0 30.0 0"; do read -r l1 l2 g <<< "$st"; tot=$((tot + 1))
  PAIRSEED="500 400 300 10" pair "d7:$st" 1 "$l1" "$l2" "$g" on && [ "$(nlog)" = 0 ] && [ "$(nstate)" = 4 ] && same=$((same + 1)); done
ok d7 "the 5th CRIT pick in 600 s (4 places used) is byte-identical to the reference ($same/$tot states)" '[ $same = $tot ]'
# (h) non-CRIT identical to the reference, trial on and off, several loads and gap states
same=0; tot=0; for st in "30.0 30.0 0" "60.0 60.0 0" "60.0 60.0 5" "89.0 91.0 0" "95.0 95.0 0" "95.0 60.0 5" "120.0 50.0 0" "85.0 85.0 200"; do read -r l1 l2 g <<< "$st"
  for tr in on off; do tot=$((tot + 1)); pair "h:$st:$tr" 0 "$l1" "$l2" "$g" "$tr" && same=$((same + 1)); done; done
ok h "non-CRIT picks byte-identical to the reference, trial on and off ($same/$tot states)" '[ $same = $tot ]'
# (i) a CRIT pick in the trial that needs no exemption is byte-identical to the reference
same=0; tot=0; for st in "30.0 30.0 0" "60.0 60.0 200"; do read -r l1 l2 g <<< "$st"; tot=$((tot + 1)); pair "i:$st" 1 "$l1" "$l2" "$g" on && same=$((same + 1)); done
ok i "CRIT pick in the trial that the normal rules allow: byte-identical to the reference ($same/$tot)" '[ $same = $tot ]'
echo "RESULT file=$SP pass=$pass fail=$fail${FAILED:+ failed:$FAILED}"
[ "$fail" = 0 ]
