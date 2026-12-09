#!/bin/bash
# test-slotpick-ordered.sh [slotpick-file] [lp-pick-file] (L6 5 Dec 20:4xZ, XO GO: 13-arm stub test of the ORDERED picker, design
# /var/tmp/lane_six/PICKER-DESIGN.md, plus arm 14 (REPLAY: live vs new with the flag OFF, byte-identical), 15 (HEAD-FASTPOLL start within
# 5 s of PACE opening) and 16 (class-5 aging)). Temp dirs only; a stub bh.sh reads fixture files (no ssh, nothing launched).
# Defaults: rr/slotpick.sh.ordered.new + rr/lp-pick.ordered.new.sh. CONTROL: pass today's rr/slotpick.sh and /tmp/lane_six/lp.sh; they
# must FAIL arms 1, 2, 4 and 12 (arm 11 fails against the pre-removal backup slotpick.sh.bak-prio-*, the live file already pays).
# REPLAY_REF (default rr/slotpick.sh) is the reference for arms 6, 7 and 14. Exit 0 = every arm PASS.
set -u; RR=/var/tmp/example-lane/rr
SP=${1:-$RR/slotpick.sh.ordered2.new}; LPF=${2:-$RR/lp-pick.ordered.new.sh}; REF=${REPLAY_REF:-$RR/slotpick.sh}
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

# 1 class order
reset; addw w5 5 300 0 $ALIVE "x #555"; addw w3 3 200 0 $ALIVE "x #333"
call w5 "x #555"; ok 1a "class order: the oldest waiter (class 5) is held while class 3 waits" 'held && grep -q "WAIT: head is w3 (class 3" "$T/err"'
call w2 "x #222"; ok 1b "class order: the newest waiter, class 2 (members), takes the start" 'picked && [ -z "$(enq w2)" ] && [ -n "$(enq w5)" ]'
# 2 age within a class
reset; addw a 3 300 0 $ALIVE "a #333"; addw bb 3 200 0 $ALIVE "b #333"
call cc "c #333"; r1=$rc; call bb "b #333"; r2=$rc; call a "a #333"
ok 2 "age within class 3: the two younger are held, the oldest (a) picks" '[ $r1 = 4 ] && [ $r2 = 4 ] && picked'
# 3 retries keep their place (PACE holds: a start 10 s ago on worker_a, the 120 s gap)
reset; e0=; same=1; for k in $(seq 10); do echo "b $(( $(date +%s) - 10 ))" > "$T/ledger"; call r3 "r #555" SLOTPICK_HOST_GAP_S=120; [ -z "$e0" ] && e0=$(enq r3); [ "$(enq r3)" = "$e0" ] || same=0; done
ok 3 "retries keep their place: 10 calls, one line, the first enq kept" '[ -n "$e0" ] && [ $same = 1 ] && [ "$(grep -c "^r3	" "$T/w.tsv")" = 1 ]'
# 4 a stale head (seen 121 s ago: a frozen or stopped launcher) is pruned
reset; addw st 1 600 121 $ALIVE "s #111"; call n4 "n #555"
ok 4 "stale head (seen 121 s ago) pruned: the class-5 caller picks" 'picked && [ -z "$(enq st)" ]'
# 5 a dead pid is pruned
bash -c 'exit 0' & dp=$!; wait $dp
reset; addw dd 1 600 0 $dp "d #111"; call n5 "n #555"
ok 5 "dead-pid head pruned: the class-5 caller picks" 'picked && [ -z "$(enq dd)" ]'

# replay engine (arms 6, 14): the same fixture through REF and the file under test, normalised (epochs -> E)
norm() { sed -E 's/[0-9]{10}/E/g; s/; HEAD-FASTPOLL: [^"]*$//' | grep -v 'WAIT: head is'; }
run1() { local f=$1 d=$2 flag=$3; shift 3; rm -rf "$d"; mkdir -p "$d"; cp "$f" "$d/slotpick.sh"; cp "$T/st/"* "$d/" 2>/dev/null
  [ "$flag" = on ] && touch "$d/PICKER-ORDERED"
  ( cd "$d" && env SLOTPICK_LEDGER="$d/ledger" SLOTPICK_ORDERED_FLAG="$d/PICKER-ORDERED" SLOTPICK_WAITERS="$d/w.tsv" SLOTPICK_CLASS_DIR="$d" "${ENVS[@]}" \
    bash "$d/slotpick.sh" "${LET[@]}" > "$d/out" 2> "$d/err"; echo $? > "$d/rc" ); }
cmp1() { local a=$1 b=$2; for x in out rc err ledger; do [ "$(norm < "$a/$x" 2>/dev/null)" = "$(norm < "$b/$x" 2>/dev/null)" ] || return 1; done; }
LETS=("b c 9 4" "b c" "9 4" "b 4" "c 9 2b" "")
randstate() { local k ag n; rm -rf "$T/st"; mkdir -p "$T/st"; ENVS=(); read -r -a LET <<< "${LETS[$((RANDOM % 6))]}"
  for h in worker_a worker_b; do hl $h "$(( RANDOM % 130 )).$(( RANDOM % 10 ))"; done
  for x in b c; do k=$((RANDOM % 4)); [ $k = 3 ] && k=none; mk worker_a $x $k; done; for x in 9 4 2b; do k=$((RANDOM % 4)); [ $k = 3 ] && k=none; mk worker_b $x $k; done
  n=$((RANDOM % 7)); for _ in $(seq $n); do ag=(10 40 70 100 150 200 250 280); echo "$(echo b c 9 4 | tr ' ' '\n' | sed -n "$((RANDOM % 4 + 1))p") $(( $(date +%s) - ${ag[$((RANDOM % 8))]} ))" >> "$T/st/ledger"; done
  case $((RANDOM % 3)) in 0) echo 70 > "$T/st/LOAD-HOLD";; 1) echo 90 > "$T/st/LOAD-HOLD";; esac
  [ $((RANDOM % 2)) = 0 ] && printf '15563 prio\n' > "$T/st/PRIO-PRS.txt"
  case $((RANDOM % 3)) in 0) ENVS+=(SLOTPICK_TAGHINT="q.sh cover15563 #85563");; 1) ENVS+=(SLOTPICK_TAGHINT="q.sh #85564");; esac
  [ $((RANDOM % 2)) = 0 ] && ENVS+=(SLOTPICK_HOLD_OK=1); [ $((RANDOM % 2)) = 0 ] && ENVS+=(SLOTPICK_DB=0)
  case $((RANDOM % 3)) in 0) ENVS+=(SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0);; 1) ENVS+=(SLOTPICK_HOST_GAP_S=120 SLOTPICK_PICK_CHARGE=10);; 2) ENVS+=(SLOTPICK_HOST_GAP_S= SLOTPICK_PICK_CHARGE=);; esac; }
replay() { local flag=$1 i same=0 tot=0; RANDOM=4242; for i in $(seq 1 30); do randstate
    run1 "$REF" "$T/ra" off; run1 "$T/slotpick.sh" "$T/rb" "$flag"; tot=$((tot + 1))
    if cmp1 "$T/ra" "$T/rb"; then same=$((same + 1)); else echo "  REPLAY-DIFF state $i flag=$flag: $(diff <(norm < "$T/ra/err") <(norm < "$T/rb/err") | head -n 3 | tr '\n' ' ' | cut -c1-300)"; fi
    [ "$flag" = off ] && [ -e "$T/rb/w.tsv" ] && WTOUCH=1; done; RSAME=$same; RTOT=$tot; }
# 6 PACE unchanged with ordering ON and one caller: 30 random states, decision trace identical to the reference
fixreset() { hl worker_a 60.0; hl worker_b 60.0; mk worker_a b none; mk worker_a c 1; mk worker_b 9 none; mk worker_b 4 1; mk worker_b 2b none; }
replay on; fixreset; ok 6 "ordering ON, one caller: 30 random states give the reference's stdout/rc/stderr/ledger ($RSAME/$RTOT identical)" '[ $RSAME = $RTOT ] && [ $RTOT = 30 ]'
# 7 flag off = today: the existing suite passes on this file, and the waiters file is never written
WTOUCH=0; replay off; fixreset; R14A="$RSAME/$RTOT"; R14OK=$([ $RSAME = $RTOT ] && [ $RTOT = 30 ] && echo 1 || echo 0)
mkdir -p "$T/suite"; cp "$T/slotpick.sh" "$RR/slotdefault.sh" "$T/suite/"; st=$(env -u SLOTPICK_ORDERED_FLAG -u SLOTPICK_WAITERS -u SLOTPICK_HOST_GAP_S -u SLOTPICK_PICK_CHARGE -u SLOTPICK_BH -u FIX -u SLOTPICK_LEDGER bash "$RR/test-slotpick.sh" "$T/suite" 2>&1 | tail -n 1)
ok 7 "flag off: test-slotpick.sh on this file says '$st', and no waiters file was written in 30 flag-off states" '[ "$st" = "TEST-SLOTPICK PASS" ] && [ $WTOUCH = 0 ]'
# 8 a no-hint caller is class 5 and picks when alone
reset; call "" ""; ok 8 "no hint, no id: class 5, the only waiter, picks" 'picked && [ ! -s "$T/w.tsv" ]'
# 9 concurrency: 20 callers at once, PACE allows one start per window (one host, 120 s gap); then a class-2 head
reset; cp9=(); dp9=(); export SLOTPICK_HOST_GAP_S=120; for i in $(seq 20); do ( SLOTPICK_WAITER_ID=k$i SLOTPICK_TAGHINT="k #555" SLOTPICK_HOLD_OK=1 bash "$T/slotpick.sh" b c > "$T/c9.$i" 2>/dev/null ) & cp9+=($!); done; wait "${cp9[@]}"
np=$(cat "$T"/c9.* | grep -cxE 'b|c'); nd=$(cut -f1 "$T/w.tsv" | sort | uniq -d | wc -l); nl=$(wc -l < "$T/w.tsv")
rm -f "$T/ledger"; addw head2 2 5 0 $ALIVE "h #222"; for i in $(seq 20); do ( SLOTPICK_WAITER_ID=k$i SLOTPICK_TAGHINT="k #555" SLOTPICK_HOLD_OK=1 bash "$T/slotpick.sh" b c > "$T/d9.$i" 2>/dev/null ) & dp9+=($!); done; wait "${dp9[@]}"
np2=$(cat "$T"/d9.* | grep -cxE 'b|c'); call head2 "h #222"
ok 9 "concurrency: 20 at once -> exactly 1 start ($np), no duplicate waiter ($nd dup, $nl lines); with a class-2 head waiting the 20 get 0 ($np2) and the head picks" '[ "$np" = 1 ] && [ "$nd" = 0 ] && [ "$nl" = 19 ] && [ "$np2" = 0 ] && picked'
export SLOTPICK_HOST_GAP_S=0
# 10 class files fail closed
reset; addw o3 3 100 0 $ALIVE "o #333"; mv "$T/class-members.txt" "$T/cm.bak"; call m10 "m #222"; r1=$rc
cp "$T/cm.bak" "$T/class-members.txt"; chmod 000 "$T/class-members.txt"; call m10b "m #222"; r2=$rc; chmod 644 "$T/class-members.txt"
reset; addw o5 5 100 0 $ALIVE "o #555"; printf '[{"number": 444, "isDraft": false, "updatedAt": "%s"}]' "$(date -u +%FT%TZ)" > "$T/c4.json"
call f4 "f #444"; r3=$rc; reset; addw o5 5 100 0 $ALIVE "o #555"; touch -d '2 hours ago' "$T/c4.json"; call s4 "s #444"; r4=$rc; rm -f "$T/c4.json"; call m4 "m #444"; r5=$rc
ok 10 "fail closed: members file missing ($r1) or unreadable ($r2) -> class 5, held behind class 3; fresh ready cache -> class 4 picks ($r3); stale ($r4) or missing ($r5) cache -> class 5, held" '[ $r1 = 4 ] && [ $r2 = 4 ] && [ $r3 = 0 ] && [ $r4 = 4 ] && [ $r5 = 4 ]'
# 11 PRIO pays the charge (flag off: this is today's PACE)
reset; rm -f "$T/PICKER-ORDERED"; printf '15563 prio\n' > "$T/PRIO-PRS.txt"; now=$(date +%s); for k in 280 250 220 190; do echo "b $((now - k))" >> "$T/ledger"; done
call "" "q.sh cover15563" SLOTPICK_PICK_CHARGE=10; r1=$rc; o1=$out
ok 11 "PRIO pays: load5 60 + 4 picks x 10 = 100 over 90 holds a PRIO-PRS launch too (no bypass)" '[ "$r1" = 4 ] && grep -q "load5 60.0 + 4 pick(s) x 10 = 100.00 over hold 90" "$T/err"'
# 12 lp pick(): no 480 bound, okhead every 10th try, STALLED-24H, never "no pick"
mkdir -p "$T/lp"; cat > "$T/lp/slotpick.sh" <<'EOF'
n=$(cat "$LPN" 2>/dev/null || echo 0); n=$((n + 1)); echo $n > "$LPN"; [ $n -gt "$LPH" ] && echo b || echo HOLD
EOF
lpt() { ( cd "$T/lp"; touch "$T/PICKER-ORDERED"; sleep() { :; }; okhead() { [ "${OKFAIL:-0}" = 0 ] || { echo "SKIP #$1 $3: head now 'ffff OPEN', want ${2:0:8}"; return 1; }; }
  . "$LPF"; H=aaaa; export LPN="$T/lp/n" LPH=$1; rm -f "$LPN"; pick l12 15999 1; echo "N=$(cat "$LPN")" >&2 ) > "$T/lp/o" 2> "$T/lp/e"; }
lpt 600; a1=$(cat "$T/lp/o"); OKFAIL=1 lpt 600; a2=$(cat "$T/lp/o"); a2e=$(cat "$T/lp/e"); LP_CEIL_S=0 lpt 600; a3=$(cat "$T/lp/o"); a3e=$(cat "$T/lp/e")
ok 12 "lp pick: a slot after 600 HOLDs ('$a1'); okhead failing -> '' with 'head now' by try 10; a 0 s ceiling -> STALLED-24H; never 'no pick'" '[ "$a1" = b ] && [ -z "$a2" ] && grep -q "head now" <<< "$a2e" && grep -q "^N=9$" <<< "$a2e" && [ -z "$a3" ] && grep -q STALLED-24H <<< "$a3e" && ! cat "$T/lp/o" "$T/lp/e" | grep -q "no pick"'
# 14 REPLAY: flag OFF, the reference and this file over (a) the whole test-slotpick.sh case set (a dual wrapper runs both on the same
# state, restoring the ledger and fixture between them) and (b) 30 random states from seed 4242
mkdir -p "$T/dual"; cp "$RR/slotdefault.sh" "$T/dual/"; cat > "$T/dual/slotpick.sh" <<EOF
#!/bin/bash
D=\$(cd "\$(dirname "\$0")" && pwd); exec 8>>"$T/dual.lock"; flock 8; L=\${SLOTPICK_LEDGER:-/nonexistent}
cp "$REF" "\$D/.spl.sh"; cp "$T/slotpick.sh" "\$D/.spn.sh"; S=\$(mktemp -d); [ -e "\$L" ] && cp -p "\$L" "\$S/led"
for f in "\${FIX:-/nonexistent}"/fail-*; do [ -e "\$f" ] && cp "\$f" "\$S/\$(basename "\$f")"; done
env SLOTPICK_ORDERED_FLAG=/nonexistent/flag bash "\$D/.spn.sh" "\$@" > "\$S/on" 2> "\$S/en"; echo \$? > "\$S/rn"; [ -e "\$L" ] && cp "\$L" "\$S/ln"
rm -f "\$L"; [ -e "\$S/led" ] && cp -p "\$S/led" "\$L"; for f in "\$S"/fail-*; do [ -e "\$f" ] && cp "\$f" "\$FIX/\$(basename "\$f")"; done
bash "\$D/.spl.sh" "\$@" > "\$S/ol" 2> "\$S/el"; r=\$?; echo \$r > "\$S/rl"; [ -e "\$L" ] && cp "\$L" "\$S/ll"
n() { sed -E 's/[0-9]{10}/E/g' "\$1" 2>/dev/null; }
if [ "\$(n "\$S/on")\$(n "\$S/rn")\$(n "\$S/en")\$(n "\$S/ln")" = "\$(n "\$S/ol")\$(n "\$S/rl")\$(n "\$S/el")\$(n "\$S/ll")" ]; then echo SAME >> "$T/dual.log"; else echo "DIFF \$*" >> "$T/dual.log"; fi
cat "\$S/ol"; cat "\$S/el" >&2; rm -rf "\$S"; exit \$r
EOF
: > "$T/dual.log"; env -u SLOTPICK_ORDERED_FLAG -u SLOTPICK_WAITERS -u SLOTPICK_HOST_GAP_S -u SLOTPICK_PICK_CHARGE -u SLOTPICK_BH -u FIX -u SLOTPICK_LEDGER bash "$RR/test-slotpick.sh" "$T/dual" > "$T/dual.suite" 2>&1
ds=$(grep -c '^SAME$' "$T/dual.log"); dd=$(grep -c '^DIFF' "$T/dual.log")
ok 14 "REPLAY flag OFF: test-slotpick.sh case set $ds identical / $dd different calls; random seed 4242: $R14A identical" '[ "$ds" -gt 30 ] && [ "$dd" = 0 ] && [ "$R14OK" = 1 ]'
# 15 HEAD-FASTPOLL: the head starts within 5 s of PACE opening (120 s gap, the last start on each host 114 s ago; pick() offers every slot)
reset; export SLOTPICK_HOST_GAP_S=120; now=$(date +%s); printf 'b %s\n9 %s\n' $((now - 114)) $((now - 114)) > "$T/ledger"; topen=$((now - 114 + 120))   # L6 6 Dec: the gap opens at +120 (slotpick.sh:265 -gt), review of -54 handover (a)
call t15:fp15 "fp15 #85998" SLOTPICK_FASTPOLL_OK=1; f1=$out
( cd "$T"; okhead() { :; }; . "$LPF"; H=; LP_UNIT=t15 pick fp15 15998 1 > "$T/fp.out" 2>/dev/null ); tdone=$(date +%s)
ok 15 "HEAD-FASTPOLL: the lone head is told '$f1', then picks $((tdone - topen)) s after PACE opens (<= 6)" '[ "$f1" = HOLD-FASTPOLL ] && [ -s "$T/fp.out" ] && [ $((tdone - topen)) -ge 0 ] && [ $((tdone - topen)) -le 6 ]'
export SLOTPICK_HOST_GAP_S=0
# 16 class aging (XO 9 Dec rule, staged slotpick.sh.aging.new): a waiter rises one class per 60 min waited, never above class 2, so a class-5 waiter 3 h old is class 2: it heads the young class 4 AND the class 3, and picks first
reset; addw old5 5 10810 0 $ALIVE "o #555"; addw new3 3 10 0 $ALIVE "n #333"; printf '[{"number": 444, "isDraft": false, "updatedAt": "%s"}]' "$(date -u +%FT%TZ)" > "$T/c4.json"
call y4 "y #444"; r1=$rc; w1=$(grep -o 'WAIT: head is [^ ]* (class [0-9]' "$T/err"); call old5 "o #555"; r2=$rc; call new3 "n #333"; r3=$rc; call y4 "y #444" SLOTPICK_WAIT_LOG_S=0; r4=$rc; w4=$(grep -o 'WAIT: head is [^ ]* (class [0-9]' "$T/err"); rm -f "$T/c4.json"
ok 16 "aging: the young class 4 is held ($w1); the 3 h class 5, now class 2, picks ahead of class 3 ($r2); class 3 picks ($r3); then the young class 4 picks ($r4)" '[ $r1 = 4 ] && [ "$w1" = "WAIT: head is old5 (class 2" ] && [ $r2 = 0 ] && [ $r3 = 0 ] && [ $r4 = 0 ]'
# 17 a merge-gating union row is class 1 by its script name (pre-merge union of a signed change, and the post-merge union)
reset; addw o3 3 300 0 $ALIVE "o #333"; call u17 "queue-X-l9union.sh 9d570c945c765a2b2c5a5339a0c9f88d151556b8  l9union15045"; r1=$rc; c1=$(awk -F'\t' '$1 == "u17" {print $2}' "$T/w.tsv")
reset; addw o3 3 300 0 $ALIVE "o #333"; call u17c "queue-X-l9union.sh 9d570c945c765a2b2c5a5339a0c9f88d151556b8  l9unionc15772"; r2=$rc
reset; addw o3 3 300 0 $ALIVE "o #333"; call u17x "queue-X-chatfull.sh 9d570c945c765a2b2c5a5339a0c9f88d151556b8"; r3=$rc
ok 17 "union by script: l9union ($r1) and chat union l9unionc ($r2) pick ahead of an older class 3; a plain chat row is not a union ($r3, held)" '[ $r1 = 0 ] && [ $r2 = 0 ] && [ $r3 = 4 ]'
# 18 tag:<stem> lines class rows without a PR number (release rows "gatedr36 #int")
printf '111\ntag:gatedr36\n' > "$T/class-release.txt"; printf '222\ntag:l6vb\n' > "$T/class-members.txt"
reset; addw o2 2 300 0 $ALIVE "o #222"; call g18 "gatedr36 #int"; r1=$rc
reset; addw o2 2 300 0 $ALIVE "o #222"; call g18b "gatedr37 #int"; r2=$rc
reset; addw o3 3 300 0 $ALIVE "o #333"; call v18 "l6vbc #int"; r3=$rc
reset; addw o3 3 300 0 $ALIVE "o #333"; call v18b "xl6vbc #int"; r4=$rc
ok 18 "tag stems: gatedr36 -> class 1 picks ahead of class 2 ($r1); gatedr37 held ($r2); l6vbc -> class 2 picks ahead of class 3 ($r3); a stem mid-word does not match ($r4, held)" '[ $r1 = 0 ] && [ $r2 = 4 ] && [ $r3 = 0 ] && [ $r4 = 4 ]'
# 19 tag lines fail closed: release file missing or unreadable -> the release row is class 5
reset; addw o3 3 300 0 $ALIVE "o #333"; mv "$T/class-release.txt" "$T/cr.bak"; call g19 "gatedr36 #int"; r1=$rc
cp "$T/cr.bak" "$T/class-release.txt"; chmod 000 "$T/class-release.txt"; reset; addw o3 3 300 0 $ALIVE "o #333"; call g19b "gatedr36 #int"; r2=$rc; chmod 644 "$T/class-release.txt"
ok 19 "fail closed: release file missing ($r1) or unreadable ($r2) -> class 5, held behind class 3" '[ $r1 = 4 ] && [ $r2 = 4 ]'
echo "RESULT $pass passed, $fail failed:${FAILED:- none} (slotpick=$SP lp=$LPF ref=$REF)"; [ $fail = 0 ]
