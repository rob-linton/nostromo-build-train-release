#!/bin/bash
# fixture-redfix.sh [slotpick-file] (optimiser 14 Dec; the Captain in the optimiser session ~12:5xZ: "yes, send lane 6 the redfix
# spec with the 3-row cap"). Harness copied from L6's /tmp/lane_six/narrow-stage/test-narrow-crit.sh (temp dirs, stub bh.sh, nothing
# launched). Cases: R1 a crit=redfix PR with a live until= starts ahead of an ordinary waiter, line 'CRIT RFIX'; R2 past until=,
# R3 no until=, R4 crit=window, R4b crit=release: class 5; R5 the 3-row cap (3 RFIX picks in 2 h = class 5; 2 = class 1; 3 older
# than 2 h = class 1; picks of another PR do not count); R6 anti-starvation after an RFIX start; R7 unlisted, #90010, no #PR,
# missing list, no flag: class 5; R8 no flag = the same answers as ac46940b.
set -u
SP=${1:-/var/tmp/bt-narrow-stage/redfix-v1/slotpick.sh}; BASE=${TEST_CRIT_BASE:-/var/tmp/bt-narrow-stage/redfix-v1/slotpick.sh.ac46940b}
TOP=$(mktemp -d /tmp/l6-crit.XXXX); HOLDER=; ALIVE=; DOOMED=
trap '[ -n "$HOLDER" ] && kill $HOLDER 2>/dev/null; [ -n "$ALIVE" ] && kill $ALIVE 2>/dev/null; [ -n "$DOOMED" ] && kill $DOOMED 2>/dev/null; rm -rf "${TOP:?}"' EXIT
pass=0; fail=0; FAILED=
ok() { if eval "$3"; then pass=$((pass + 1)); echo "PASS $1 $2"; else fail=$((fail + 1)); FAILED="$FAILED $1"; echo "FAIL $1 $2 (out='${out:-}' rc=${rc:-} err=$(tail -n 2 "$T/err" 2>/dev/null | tr '\n' ' ' | cut -c1-200))"; fi; }
sleep 900 & ALIVE=$!
cat > "$TOP/bh.sh" <<'EOF'
#!/bin/bash
HOME=$FIX/$1 bash -c "$3"
EOF
# fx <dir> <slotpick file>: a fresh fixture, lists retired (no CLASS-LISTS-ON), ordered picker on, empty waiters
fx() { T=$1; mkdir -p "$T"; cp "$2" "$T/slotpick.sh"
  for h in worker_a worker_b; do mkdir -p "$T/fix/$h/locks"; echo "HOSTLOAD 10.0 96 2 10.0" > "$T/fix/$h/.slotpick-hostload"; done
  touch "$T/PICKER-ORDERED"; printf "2001 # who=XO crit=redfix\n2002 # who=XO crit=window\n2003 # who=XO why=claim\n" > "$T/crit.txt"; printf '# 1 seed line\n' > "$T/ledger"; : > "$T/w.tsv"; echo 90 > "$T/LOAD-HOLD"; }
env1() { export SLOTPICK_BH="$TOP/bh.sh" FIX="$T/fix" SLOTPICK_LEDGER="$T/ledger" SLOTPICK_COLD_MIN=0 SLOTPICK_COLD_MIN_WORKER_B=0 \
  SLOTPICK_ORDERED_FLAG="$T/PICKER-ORDERED" SLOTPICK_WAITERS="$T/w.tsv" SLOTPICK_CLASS_DIR="$T" SLOTPICK_CLASS4_JSON="$T/c4.json" \
  SLOTPICK_ANSWERS_LOG="$T/answers.log" SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0 SLOTPICK_LOCK_WAIT=2 SLOTPICK_CRITLIST="$T/crit.txt"
  unset SLOTPICK_CRIT SLOTPICK_HOST_GAP_LOW_S SLOTPICK_CHARGE_S SLOTPICK_GAP_FLOOR_LOAD; }
# seed <id-prefix> <n> <class> <enq-age-s> [<seen-age-s>] [<first index>]: n alive waiter lines "<p>NN #<k>|ALIVE"
seed() { local n0; n0=$(date +%s); local i k=${6:-1}
  for i in $(seq "$k" $(( k + $2 - 1 ))); do printf '%s%02d #%d|%s\t%s\t%s\t%s\t%s\t0\t%s%02d #%d\n' "$1" "$i" $((1000 + i)) "$ALIVE" "$3" $((n0 - $4 + i)) $((n0 - ${5:-0})) "$ALIVE" "$1" "$i" $((1000 + i)); done >> "$T/w.tsv"; }
# call <hint> [crit 0|1] [pid]: one slotpick call, letters b c (worker_a only)
call() { local p=${3:-$ALIVE}; out=$( if [ "${2:-0}" = 1 ]; then export SLOTPICK_CRIT=1; fi
  SLOTPICK_TAGHINT="$1" SLOTPICK_WAITER_ID="$1|$p" SLOTPICK_WAITER_PID="$p" SLOTPICK_HOLD_OK=1 bash "$T/slotpick.sh" b c 2>"$T/err"); rc=$?; }
cls() { awk -F'\t' -v id="$1" '$1 == id {print $2}' "$T/w.tsv"; }
picks() { grep -E ' [a-z0-9]{1,2}$' "$T/answers.log" 2>/dev/null | grep -vE ' (HOLD|WAIT|WAIT-UNLOCKED|HOLD-FASTPOLL):?$'; }
holdlock() { rm -f "$T/held"; ( exec 9>>"$T/ledger.lock"; flock 9; echo LOCKED > "$T/held"; sleep 60 ) & HOLDER=$!
  for _ in $(seq 50); do [ -e "$T/held" ] && break; sleep 0.1; done; }
freelock() { [ -n "$HOLDER" ] && { kill $HOLDER 2>/dev/null; wait $HOLDER 2>/dev/null; }; HOLDER=; }

FUT=$(( $(date +%s) + 3600 )); PAST=$(( $(date +%s) - 60 ))
lst() { printf "2001 # who=XO crit=redfix until=$FUT\n2002 # who=XO crit=window until=$FUT\n2003 # crit=redfix until=$PAST\n2004 # crit=redfix\n2005 # crit=release until=$FUT\n" > "$T/crit.txt"; }
# ---- R1
fx "$TOP/r1" "$SP"; env1; lst; seed o 1 5 60
call "n01 #2001" 1
ok R1 "redfix with a live until= picks ahead of an earlier ordinary waiter, line '<hint> CRIT RFIX <slot>'" '[ "$rc" = 0 ] && grep -qE "^[0-9]+ n01 #2001 CRIT RFIX [bc]$" "$T/answers.log"'
ok R1b "the last-crit file records 1" '[ "$(awk "{print \$2}" "$T/slotpick-last-crit" 2>/dev/null)" = 1 ]'
# ---- R6 anti-starvation (same fixture): the next redfix caller does not pick inside 180 s; the ordinary head goes next
call "n02 #2001" 1
ok R6 "after an RFIX start the next RFIX caller does not pick (exit 4)" '[ "$rc" = 4 ] && ! grep -qE " n02 #2001 .*[bc]$" "$T/answers.log"'
call "o01 #1001"
ok R6b "the ordinary head picks next, line without CRIT" '[ "$rc" = 0 ] && grep -qE "^[0-9]+ o01 #1001 [bc]$" "$T/answers.log"'
# ---- R2-R4: no class 1
for c in "R2 2003 past-until" "R3 2004 no-until" "R4 2002 crit=window" "R4b 2005 crit=release"; do set -- $c
  fx "$TOP/$1" "$SP"; env1; lst; seed o 1 5 60; call "m01 #$2" 1
  ok $1 "$3: WAITs behind the ordinary waiter, class 5" '[ "$rc" = 4 ] && [ "$(cls "m01 #'$2'|$ALIVE")" = 5 ]'
done
# ---- R5: the cap (seed RFIX pick lines in the answers log)
cap() { fx "$TOP/$1" "$SP"; env1; lst; seed o 1 5 60; local n0; n0=$(date +%s); local i
  for i in $(seq "$2"); do echo "$(( n0 - $3 - i )) prev$i #${4:-2001} CRIT RFIX b" >> "$T/answers.log"; done; call "n09 #2001" 1; }
cap R5 3 100; ok R5 "3 RFIX picks for #2001 in 2 h: class 5 (WAIT)" '[ "$rc" = 4 ] && [ "$(cls "n09 #2001|$ALIVE")" = 5 ]'
cap R5b 2 100; ok R5b "2 RFIX picks: still class 1 (picks, CRIT RFIX)" '[ "$rc" = 0 ] && grep -qE "^[0-9]+ n09 #2001 CRIT RFIX [bc]$" "$T/answers.log"'
cap R5c 3 7300; ok R5c "3 RFIX picks older than 2 h: class 1" '[ "$rc" = 0 ] && grep -qE " n09 #2001 CRIT RFIX [bc]$" "$T/answers.log"'
cap R5d 5 100 2999; ok R5d "5 RFIX picks of another PR do not count: class 1" '[ "$rc" = 0 ] && grep -qE " n09 #2001 CRIT RFIX [bc]$" "$T/answers.log"'
SLOTPICK_RFIX_CAP=1; export SLOTPICK_RFIX_CAP; cap R5e 1 100; ok R5e "SLOTPICK_RFIX_CAP=1 with 1 pick: class 5" '[ "$rc" = 4 ]'; unset SLOTPICK_RFIX_CAP
# ---- R7: class 5 cases
fx "$TOP/r7" "$SP"; env1; lst; seed o 1 5 60
call "q01 #90010" 1; a=$(cls "q01 #90010|$ALIVE"); call "l1x2001nohash" 1; b=$(cls "l1x2001nohash|$ALIVE"); call "q02 #2009" 1; c=$(cls "q02 #2009|$ALIVE"); call "q03 #2001"; d=$(cls "q03 #2001|$ALIVE")
ok R7 "#90010, a hint without #PR, an unlisted PR, and #2001 without the flag: class 5" '[ "$a" = 5 ] && [ "$b" = 5 ] && [ "$c" = 5 ] && [ "$d" = 5 ]'
fx "$TOP/r7b" "$SP"; env1; lst; rm -f "$T/crit.txt"; seed o 1 5 60; call "n01 #2001" 1
ok R7b "missing list: class 5" '[ "$rc" = 4 ] && [ "$(cls "n01 #2001|$ALIVE")" = 5 ]'
# ---- R8 parity
for f in "$SP" "$BASE"; do fx "$TOP/r8$(basename $f)" "$f"; env1; lst; seed o 1 5 600; call "z01 #3001"; a=$rc; call "o01 #1001"; echo "$a $rc $out"; done > "$TOP/r8.out"
ok R8 "no flag: the same exits and slot as ac46940b" '[ "$(sed -n 1p "$TOP/r8.out")" = "$(sed -n 2p "$TOP/r8.out")" ]'
echo "RESULT pass=$pass fail=$fail failed=[$FAILED] file=$SP sha=$(sha256sum "$SP" | cut -c1-16)"; [ "$fail" = 0 ]
