#!/bin/bash
# test-slotpick.sh [dir]: (L6 2 Dec: worker_c TERMINATED by Captain order; its 3 preference arms now assert it is never picked) slotpick.sh + slotdefault.sh against a stub build-host reader (no ssh). Exit 0 = PASS.
# Cases (XO 2 Dec 02:56/02:57): a slot with NO lock file is empty and wins; a read that fails once is retried; a host that
# cannot be read gets a loud WARN (stderr AND ledger) instead of a silent drop; nothing readable = no slot, exit 3 (no
# fixed-letter fallback); an unset L6_SLOT in a queue file goes through the picker (heavy rows to the heavy list).
set -u; SRC=${1:-$(cd "$(dirname "$0")" && pwd)}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
cp "$SRC/slotpick.sh" "$SRC/slotdefault.sh" "$T/"
for h in worker_a worker_b worker_c; do mkdir -p "$T/fix/$h/locks"; echo "HOSTLOAD 1.0 96 0" > "$T/fix/$h/.slotpick-hostload"; done  # calm by default: never the test machine's own load
mk() { local h=$1 x=$2 n=$3; mkdir -p "$T/fix/$h/review_lane-$x/remote-target-l6/debug/deps"; [ "$n" = none ] && return
  : > "$T/fix/$h/locks/BUILD-VM-IN-USE-${x^^}.lock"; for _ in $(seq "$n"); do echo 'HOLDER {}' >> "$T/fix/$h/locks/BUILD-VM-IN-USE-${x^^}.lock"; done; }
mk worker_a b 1; mk worker_a c 2; mk worker_b 9 none; mk worker_b 4 1
cat > "$T/bh.sh" <<'EOF'
#!/bin/bash
h=$1; f=$FIX/fail-$h
if [ -e "$f" ]; then n=$(cat "$f"); if [ "$n" -gt 0 ]; then echo $((n - 1)) > "$f"; exit 255; fi; fi
[ -n "${SLOW:-}" ] && sleep "$SLOW"
HOME=$FIX/$h bash -c "$3"
EOF
export SLOTPICK_BH="$T/bh.sh" FIX="$T/fix" SLOTPICK_LEDGER="$T/ledger" SLOTPICK_COLD_MIN=0 SLOTPICK_COLD_MIN_WORKER_B=0
# L9 4 Dec: the cases above the PACE block test slot choice, not pacing: pacing is off for them (gap 0, charge 0) and ON at its
# defaults (120 s, 10 per pick over 300 s) in the PACE block at the end.
export SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0
pick() { rm -f "$T/ledger"; out=$(bash "$T/slotpick.sh" "$@" 2>"$T/err"); rc=$?; }
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out='$out' rc=$rc err=$(tr '\n' ' ' < "$T/err"))"; bad=1; fi; }
pick b c 9 4;                       ok "missing lock file = empty slot (9 beats held b)" '[ "$out" = 9 ] && [ $rc = 0 ]'
ok "pick summary written to the ledger" 'grep -q "^# [0-9]* 9 (score" "$T/ledger"'
echo 1 > "$FIX/fail-worker_b"; pick b c 9 4
ok "a read that fails once is retried (still 9, no WARN)" '[ "$out" = 9 ] && ! grep -q WARN "$T/err"'
echo 99 > "$FIX/fail-worker_b"; pick b c 9 4
ok "unreadable worker_b: loud WARN naming the host" 'grep -q "WARN: could not read worker_b" "$T/err" && grep -q "WARN: could not read worker_b" "$T/ledger"'
ok "unreadable worker_b: worker_a still picked (b)" '[ "$out" = b ]'
echo 99 > "$FIX/fail-worker_a"; pick b c 9 4
ok "nothing readable: no slot, exit 3, no fixed letter" '[ -z "$out" ] && [ $rc = 3 ]'
rm -f "$FIX"/fail-*
printf '#!/bin/bash\n. "%s/slotdefault.sh"\necho "SLOT=$L6_SLOT"\n' "$T" > "$T/queue-X-t.sh"
# L6 1 Dec 20:4xZ (XO): pin the heavy lists here so this case tracks the rule, not the moving production default (d became
# heavy 2 Dec 17:0xZ, so a light pick skipped it). SLOTPICK_HEAVY_OK=" " = none (":-" would treat "" as unset).
out=$(env -u L6_SLOT SLOTPICK_DB=0 SLOTPICK_HEAVY_SLOTS="c 4" SLOTPICK_HEAVY_OK=" " bash "$T/queue-X-t.sh" 2>"$T/err"); rc=$?
ok "unset L6_SLOT goes through the picker (first empty slot d, not a fixed j; a no-DB row so the worker_c DB preference is out of this case)" '[ "$out" = "SLOT=d" ] && grep -q "picker chose d" "$T/err"'
out=$(L6_SLOT=c bash "$T/queue-X-t.sh" 2>"$T/err"); rc=$?
ok "a set L6_SLOT is kept (no pick)" '[ "$out" = "SLOT=c" ]'
out=$(env -u L6_SLOT L6_GATED_MODE=--all SLOTPICK_HEAVY_SLOTS="c 4" SLOTPICK_HEAVY_OK=" " bash "$T/queue-X-t.sh" 2>"$T/err"); rc=$?
ok "gated --all is heavy: only the heavy list (4) when no slot is heavy-capable" '[ "$out" = "SLOT=4" ] && grep -q "heavy=1" "$T/err"'
# L6 1 Dec 18:4xZ rule (XO, observer 05:22): a heavy pick may also take an EMPTY heavy-capable light slot (HEAVY_OK, +1 min on ties)
out=$(env -u L6_SLOT L6_GATED_MODE=--all SLOTPICK_HEAVY_SLOTS="c 4" SLOTPICK_HEAVY_OK="j" bash "$T/queue-X-t.sh" 2>"$T/err"); rc=$?
ok "gated --all with HEAVY_OK=j: the empty heavy-capable j beats the busy heavy 4" '[ "$out" = "SLOT=j" ] && grep -q "heavy=1" "$T/err"'
out=$(env -u L6_SLOT SLOTPICK_HEAVY_SLOTS="c 4 d" SLOTPICK_HEAVY_OK=" " bash "$T/queue-X-t.sh" 2>"$T/err"); rc=$?
ok "light pick skips an empty HEAVY slot (d) while a light slot is empty" '[ "$out" != "SLOT=d" ] && [ "$out" != "SLOT=c" ] && [ "$out" != "SLOT=4" ] && grep -q "light pick" "$T/err"'
echo 99 > "$FIX/fail-worker_a"; echo 99 > "$FIX/fail-worker_b"; echo 99 > "$FIX/fail-worker_c"
out=$(env -u L6_SLOT bash "$T/queue-X-t.sh" 2>"$T/err"); rc=$?
ok "no pick = no launch (exit 3, nothing after)" '[ $rc = 3 ] && [ -z "$out" ]'
mk worker_a e none; mk worker_a f none; mk worker_a g none; rm -f "$FIX"/fail-*; echo 99 > "$FIX/fail-worker_b"; rm -f "$T/ledger"
# review MED: picks that time out on the lock must not all score at once (3 concurrent picks, slow host reads, 1 s lock wait)
( for k in 1 2 3; do SLOW=3 SLOTPICK_LOCK_WAIT=1 bash "$T/slotpick.sh" e f g > "$T/p$k" 2>/dev/null & done; wait )
out="$(cat "$T/p1" "$T/p2" "$T/p3" | tr '\n' ' ')"; rc=0; : > "$T/err"
ok "three concurrent picks with slow host reads take three different slots" '[ "$(cat "$T/p1" "$T/p2" "$T/p3" | sort -u | wc -l)" = 3 ]'
# XO 2 Dec (observer 07:25): a slot whose HOLDER has held it over SLOTPICK_STALE_MIN (45) min is skipped while a fresh slot exists
rm -f "$FIX"/fail-*; old=$(date -u -d '-120 min' +%FT%TZ); new=$(date -u -d '-5 min' +%FT%TZ)
hold() { mkdir -p "$T/fix/$1/review_lane-$2/remote-target-l6/debug/deps"; : > "$T/fix/$1/locks/BUILD-VM-IN-USE-${2^^}.lock"
  for s in "${@:3}"; do echo "HOLDER {\"id\":\"x\",\"since_utc\":\"$s\"}" >> "$T/fix/$1/locks/BUILD-VM-IN-USE-${2^^}.lock"; done; }
hold worker_a b "$old"; hold worker_b 4 "$new" "$new"
pick b 4;  ok "a 120-min holder's slot (b, 1 job) is skipped for a fresh slot (4, 2 jobs)" '[ "$out" = 4 ] && grep -q "skipping slots held over 45 min: b(1[12][0-9]m)" "$T/err"'
SLOTPICK_STALE_MIN=200 pick b 4; ok "with the limit at 200 min the same b wins on queue length (rule is the only cause)" '[ "$out" = b ]'
hold worker_b 4 "$old" "$old"; pick b 4; ok "every slot stale: all still count (b, the shorter queue), never no slot" '[ "$out" = b ] && [ $rc = 0 ]'
hold worker_b 4 "$new"; hold worker_a b "$new"; pick b 4; ok "fresh holders: no slot skipped, no skip line" '! grep -q skipping "$T/err" && [ -n "$out" ]'
# L9 2 Dec 23:1xZ (XO): a lane row (no flag set) is a DB row: it never lands on a host in SLOTPICK-AVOID-DB; the union queue still can
cp "$T/queue-X-t.sh" "$T/queue-X-l9union.sh"; echo worker_a > "$T/SLOTPICK-AVOID-DB"; i1() { [[ "$1" =~ ^SLOT=[a-kp-sx-z]$ ]]; }
out=$(env -u L6_SLOT -u SLOTPICK_DB bash "$T/queue-X-t.sh" 2>"$T/err"); rc=$?
ok "DB-AVOID: a lane row without SLOTPICK_DB never lands on the DB-avoided host" '[ $rc = 0 ] && [[ "$out" =~ ^SLOT= ]] && ! i1 "$out"'
out=$(env -u L6_SLOT -u SLOTPICK_DB bash "$T/queue-X-l9union.sh" 2>"$T/err"); rc=$?
ok "DB-AVOID: the union queue (no DB step) still lands on it" '[ $rc = 0 ] && i1 "$out"'
rm -f "$T/SLOTPICK-AVOID-DB"; pick b 4
ok "DB-AVOID control: with no avoid, b (worker_a) and 4 (worker_b) tie at one holder and b wins on list order" '[ "$out" = b ]'
echo worker_a > "$T/SLOTPICK-AVOID-DB"; pick b 4
ok "DB-AVOID (review HIGH 1): a DIRECT slotpick call with no flag (pp-loop2, slot-mover) avoids the DB host" '[ "$out" = 4 ]'
out=$(SLOTPICK_DB=0 bash "$T/slotpick.sh" b c 2>"$T/err"); rc=$?
ok "DB-AVOID: SLOTPICK_DB=0 (union) may still take the DB-avoided host" '[ "$out" = b ] || [ "$out" = c ]'
rm -f "$T/SLOTPICK-AVOID-DB"
# L9 2 Dec 23:3xZ (XO): an exclusive slot is never offered (even when passed), and a launch pinned to it is refused, except its owner
pick b 4; ok "EXCL control: b is picked when nothing is exclusive" '[ "$out" = b ]'
echo "b gatefsc-x-b owner alone" > "$T/SLOT-EXCLUSIVE"; pick b 4
ok "EXCL: an exclusive slot is never offered, even passed explicitly" '[ "$out" = 4 ]'
out=$(L6_SLOT=b bash "$T/queue-X-t.sh" 2>"$T/err"); rc=$?
ok "EXCL: a row pinned to the exclusive slot is refused (exit 3), not queued behind it" '[ $rc = 3 ] && grep -q "is exclusive" "$T/err"'
out=$(L6_SLOT=b SLOT_EXCLUSIVE_OWNER=b bash "$T/queue-X-t.sh" 2>"$T/err"); rc=$?
ok "EXCL: its owner may still launch on it" '[ $rc = 0 ] && [ "$out" = SLOT=b ]'
rm -f "$T/SLOT-EXCLUSIVE"
# L9 2 Dec 23:5xZ (XO): a DB row prefers worker_c on a tie until its cap of busy worker_c slots; never over a less-loaded slot
mkdir -p "$T/fix/worker_c/locks"; mk worker_a d none; mk worker_c 3b none; mk worker_c 3c 1
rm -f "$T/ledger"; out=$(SLOTPICK_DB=0 bash "$T/slotpick.sh" d 3b 2>"$T/err"); rc=$?
ok "I3PREF control: a no-DB row takes the first empty slot in list order (d, worker_a)" '[ "$out" = d ]'
pick d 3b; ok "TERMINATED worker_c (Captain 2 Dec): offered 3b beside d, the pick is d and 3b is refused" '[ "$out" = d ] && grep -q TERMINATED "$T/err"'
rm -f "$T/ledger"; out=$(SLOTPICK_I3_DBCAP=2 bash "$T/slotpick.sh" d 3b 3c 2>"$T/err"); rc=$?
ok "TERMINATED worker_c: an empty 3b never wins, whatever the cap" '[ -n "$out" ] && ! [[ "$out" =~ ^3[a-x]$ ]]'
rm -f "$T/ledger"; out=$(SLOTPICK_I3_DBCAP=1 bash "$T/slotpick.sh" d 3b 3c 2>"$T/err"); rc=$?
ok "I3PREF: AT the cap (1 worker_c slot busy of cap 1) the preference is off, list order wins (d)" '[ "$out" = d ]'
pick 3c d; ok "I3PREF: never over a less-loaded slot (busy 3c loses to empty d)" '[ "$out" = d ]'
# L9 2 Dec 00:4xZ (XO MAJOR): a HOT host (load > 1.3 x cores, or iowait >= 20%) costs a DB row +600 min; unions are unaffected
mk worker_b 9 none; mk worker_a e none; mk worker_a f 1; echo "HOSTLOAD 20.0 96 2" > "$T/fix/worker_a/.slotpick-hostload"; echo "HOSTLOAD 20.0 96 2" > "$T/fix/worker_b/.slotpick-hostload"
pick 9 e; ok "HOT control: two calm hosts, both slots empty -> list order (9, worker_b)" '[ "$out" = 9 ]'
echo "HOSTLOAD 247.0 96 63" > "$T/fix/worker_b/.slotpick-hostload"; pick 9 e
ok "HOT: worker_b at load 247 / iowait 63% -> a DB row takes e (worker_a)" '[ "$out" = e ] && grep -q "HOT host worker_b" "$T/err"'
echo "HOSTLOAD 40.0 96 25" > "$T/fix/worker_b/.slotpick-hostload"; pick 9 e
ok "HOT: iowait alone (25%, load calm) makes the host hot" '[ "$out" = e ]'
echo "HOSTLOAD 40.0 96 2" > "$T/fix/worker_a/.slotpick-hostload"; echo "HOSTLOAD 40.0 96 63" > "$T/fix/worker_b/.slotpick-hostload"; rm -f "$T/ledger"; out=$(SLOTPICK_DB=0 bash "$T/slotpick.sh" 9 e 2>"$T/err"); rc=$?
ok "HOT: a union (SLOTPICK_DB=0) is not penalised for HOT (iowait 63% at load 40, under LOAD-HOLD) (9)" '[ "$out" = 9 ]'
echo "HOSTLOAD 247.0 96 63" > "$T/fix/worker_b/.slotpick-hostload"; echo "HOSTLOAD 20.0 96 2" > "$T/fix/worker_a/.slotpick-hostload"; pick 9 f; ok "HOT: a busy calm slot (f, one holder: 15) beats an empty slot on a hot host (9: 600)" '[ "$out" = f ]'
# XO GO (review MED 2): an empty LIGHT slot on a hot host must not knock out an empty cool HEAVY slot for a DB row
mk worker_c 3a none; echo "HOSTLOAD 20.0 96 2" > "$T/fix/worker_a/.slotpick-hostload"; echo "HOSTLOAD 20.0 96 2" > "$T/fix/worker_c/.slotpick-hostload"
echo "HOSTLOAD 247.0 96 63" > "$T/fix/worker_b/.slotpick-hostload"; pick 9 f 3a
ok "TERMINATED worker_c: a cool empty heavy 3a is never picked (the pick is an worker_a/2 slot)" '[ -n "$out" ] && ! [[ "$out" =~ ^3[a-x]$ ]]'
echo "HOSTLOAD 20.0 96 2" > "$T/fix/worker_b/.slotpick-hostload"; pick 9 f 3a
ok "LIGHTHOT control: worker_b calm -> its empty light slot wins as before (9)" '[ "$out" = 9 ]'
echo "HOSTLOAD 1.0 96 0" > "$T/fix/worker_c/.slotpick-hostload"
# L9 2 Dec (XO/Captain: an overloaded host is a test-env fault): LOAD-HOLD on the 5-min load (HOSTLOAD field 5), default 90
hl() { echo "HOSTLOAD $2 96 2 $2" > "$T/fix/$1/.slotpick-hostload"; }
mk worker_a e none; mk worker_b 9 none
hl worker_a 50.0; hl worker_b 95.0; pick 9 e
ok "LOAD-HOLD: worker_b at load5 95 > 90 -> e (worker_a), logged" '[ "$out" = e ] && grep -q "LOAD-HOLD 90: load5 worker_a=50.0 worker_b=95.0; over: worker_b" "$T/err"'
hl worker_a 95.0; hl worker_b 50.0; pick 9 e
ok "LOAD-HOLD: worker_a over -> 9 (worker_b)" '[ "$out" = 9 ]'
hl worker_a 50.0; hl worker_b 60.0; pick 9 e
ok "LOAD-PREF: both under, both empty -> the lower-load host wins the tie (e), load5 in the pick line" '[ "$out" = e ] && grep -q "\[load5 worker_a=50.0 worker_b=60.0 hold 90\]" "$T/err"'
hl worker_a 120.0; hl worker_b 100.0; pick 9 e
ok "LOAD-HOLD (review HIGH): every host over, a DIRECT caller -> EMPTY stdout, exit 4 (never a slot named HOLD)" '[ -z "$out" ] && [ $rc = 4 ]'
export SLOTPICK_HOLD_OK=1; pick 9 e
ok "LOAD-HOLD: every host over, SLOTPICK_HOLD_OK=1 -> HOLD, exit 4, no slot, logged" '[ "$out" = HOLD ] && [ $rc = 4 ] && grep -q "HOLD: LOAD-HOLD 90: load5 worker_a=120.0 worker_b=100.0; every read host is over" "$T/err" && ! grep -qE "^[0-9a-z]{1,2} [0-9]+$" "$T/ledger"'
rm -f "$T/ledger"; out=$(SLOTPICK_HOLD_FALLBACK=1 bash "$T/slotpick.sh" 9 e 2>"$T/err"); rc=$?
ok "HOLD-FALLBACK: every host over + SLOTPICK_HOLD_FALLBACK=1 -> a pick (lower host worker_b: 9), rc 0, logged" '[ "$out" = 9 ] && [ $rc = 0 ] && grep -q "HOLD-FALLBACK: LOAD-HOLD 90: load5 worker_a=120.0 worker_b=100.0" "$T/err"'
hl worker_a 100.0; hl worker_b 120.0; rm -f "$T/ledger"; out=$(SLOTPICK_HOLD_FALLBACK=1 bash "$T/slotpick.sh" 9 e 2>"$T/err"); rc=$?
ok "HOLD-FALLBACK: the lower host wins the tie the other way (worker_a: e)" '[ "$out" = e ] && [ $rc = 0 ]'
hl worker_a 120.0; hl worker_b 85.0; pick 9 e
ok "LOAD-HOLD: then worker_b drops under the hold -> a pick at once (9)" '[ "$out" = 9 ] && [ $rc = 0 ]'
echo 99 > "$FIX/fail-worker_b"; hl worker_a 120.0; pick 9 e
ok "LOAD-HOLD: the only READABLE host is over -> HOLD (an unreadable host is never a candidate)" '[ "$out" = HOLD ] && [ $rc = 4 ]'
rm -f "$FIX/fail-worker_b"; unset SLOTPICK_HOLD_OK
printf '# hold at 80\n90.5\n' > "$T/LOAD-HOLD"; hl worker_a 90.4; hl worker_b 95.0; pick 9 e
ok "LOAD-HOLD file (review M2): a comment line + 90.5 -> 90.5 (90.4 under, 95 over -> e)" '[ "$out" = e ] && grep -q "LOAD-HOLD 90.5:" "$T/err"'
echo junk > "$T/LOAD-HOLD"; hl worker_a 50.0; hl worker_b 95.0; pick 9 e
ok "LOAD-HOLD file (review M2): garbage -> the default 90 (95 over -> e)" '[ "$out" = e ] && grep -q "LOAD-HOLD 90:" "$T/err"'
echo 40 > "$T/LOAD-HOLD"; hl worker_a 50.0; hl worker_b 30.0; pick 9 e
ok "LOAD-HOLD file (40): worker_a at 50 is over -> 9" '[ "$out" = 9 ] && grep -q "LOAD-HOLD 40" "$T/err"'
rm -f "$T/LOAD-HOLD"; echo "HOSTLOAD 1.0 96 0" > "$T/fix/worker_a/.slotpick-hostload"; echo "HOSTLOAD 95.0 96 0" > "$T/fix/worker_b/.slotpick-hostload"; pick 9 e
ok "4-field HOSTLOAD: field 1 stands in for load5 (95 -> e)" '[ "$out" = e ]'
for h in worker_a worker_b; do echo "HOSTLOAD 1.0 96 0" > "$T/fix/$h/.slotpick-hostload"; done
# L9 4 Dec (XO order; L6: worker_b admitted 4 rows in 58 s, worker_a 10 in 65 s, each on a 5-min-load dip just under 90).
# PACE at its defaults, under the ledger lock: one new start per host per 120 s; each pick in the last 300 s adds 10 to the load
# the hold compares. Both ways.
unset SLOTPICK_HOST_GAP_S SLOTPICK_PICK_CHARGE; rm -f "$T/LOAD-HOLD"
pl() { out=$(bash "$T/slotpick.sh" "$@" 2>"$T/err"); rc=$?; }   # keeps the ledger between picks (a burst)
hl worker_a 50.0; hl worker_b 50.0; rm -f "$T/ledger"; pl 9 e; p1=$out; pl 9 e; p2=$out; pl 9 e
ok "PACE: three picks in a row on two calm hosts: one start per host (two different hosts), the third is HOLD exit 4, logged" '[ -n "$p1" ] && [ -n "$p2" ] && [ "$p1" != "$p2" ] && [ -z "$out" ] && [ $rc = 4 ] && grep -q "HOLD: PACE: worker_a(1 start(s) in the last 120s" "$T/err"'
hl worker_b 85.0; rm -f "$T/ledger" "$T"/pc.* "$T"/pr.*
for i in 1 2 3 4 5 6 7 8 9 10; do ( bash "$T/slotpick.sh" 9 4 > "$T/pc.$i" 2>/dev/null; echo $? > "$T/pr.$i" ) & done; wait
np=$(cat "$T"/pc.* | grep -c .); nh=$(cat "$T"/pr.* | grep -cx 4)
ok "PACE (the 23:16Z burst): 10 CONCURRENT picks on one host at load5 85 (a dip under 90) admit exactly one; nine get exit 4" '[ "$np" = 1 ] && [ "$nh" = 9 ]'
hl worker_a 50.0; hl worker_b 85.0; echo "9 $(( $(date +%s) - 200 ))" > "$T/ledger"; pl 9 4 e
ok "PACE charge: worker_b at load5 85 + 1 pick 200 s ago x 10 = 95 > 90 -> not a candidate (e), logged" '[ "$out" = e ] && grep -q "worker_b(load5 85.0 + 1 pick(s) x 10 = 95.00 over hold 90)" "$T/err"'
hl worker_b 75.0; echo "9 $(( $(date +%s) - 200 ))" > "$T/ledger"; pl 9 4
ok "PACE charge (other way): load5 75 + 10 = 85 is under 90 and the pick is past the 120 s gap -> worker_b starts a row" '{ [ "$out" = 9 ] || [ "$out" = 4 ]; } && [ $rc = 0 ]'
hl worker_a 1.0; hl worker_b 1.0; echo "e $(( $(date +%s) - 130 ))" > "$T/ledger"; pl e
ok "PACE: a quiet host whose last start was 130 s ago starts the next row" '[ "$out" = e ] && [ $rc = 0 ]'
hl worker_a 60.0; echo "e $(( $(date +%s) - 60 ))" > "$T/ledger"; pl e
ok "PACE (other way): the same host at load5 60 (over the 48 floor) 60 s after a start -> no start (exit 4)" '[ -z "$out" ] && [ $rc = 4 ]'
echo "e $(( $(date +%s) - 60 ))" > "$T/ledger"; out=$(SLOTPICK_HOLD_OK=1 bash "$T/slotpick.sh" e 2>"$T/err"); rc=$?
ok "PACE: a HOLD_OK caller (slotdefault) gets HOLD exit 4 (it waits 60 s and re-picks: the row never vanishes)" '[ "$out" = HOLD ] && [ $rc = 4 ]'
echo "e $(( $(date +%s) - 60 ))" > "$T/ledger"; out=$(SLOTPICK_HOLD_FALLBACK=1 bash "$T/slotpick.sh" e 2>"$T/err"); rc=$?
ok "PACE-FALLBACK: every host paced + SLOTPICK_HOLD_FALLBACK=1 -> picks anyway, logged (as the load hold)" '[ "$out" = e ] && [ $rc = 0 ] && grep -q "PACE-FALLBACK: worker_a(1 start(s) in the last 120s" "$T/err"'
printf '# 1 comment\n' > "$T/ledger"; t0=$(date +%s); pl e; tl=$(awk '$1 == "e" {print $2}' "$T/ledger" | tail -n 1)
ok "PACE: the ledger records the pick at the time it was made (read under the lock), and a comment line never counts" '[ "$out" = e ] && [ "${tl:-0}" -ge "$t0" ]'
hl worker_a 1.0; hl worker_b 1.0
# XO 3 Dec 23:3xZ (L6 MED): LOAD FLOOR. Below load5 48 the gap is 20 s; the per-pick charge still applies. Both ways.
now=$(date +%s); hl worker_a 10.0; hl worker_b 10.0; echo "e $((now - 30))" > "$T/ledger"; pl e
ok "FLOOR: an idle host (load5 10) whose last start was 30 s ago starts the next row (gap 20 s below load5 48)" '[ "$out" = e ] && [ $rc = 0 ]'
now=$(date +%s); echo "e $((now - 10))" > "$T/ledger"; pl e
ok "FLOOR (other way): the same idle host 10 s after a start -> paced (exit 4, 20 s gap logged)" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "worker_a(1 start(s) in the last 20s" "$T/err"'
hl worker_a 85.0; now=$(date +%s); echo "e $((now - 30))" > "$T/ledger"; pl e
ok "FLOOR (other way): a host near the hold (load5 85) 30 s after a start keeps the 120 s gap -> paced" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "worker_a(1 start(s) in the last 120s" "$T/err"'
hl worker_a 85.0; rm -f "$T/ledger" "$T"/pc.* "$T"/pr.*
for i in 1 2 3 4 5 6 7 8 9 10; do ( bash "$T/slotpick.sh" e b > "$T/pc.$i" 2>/dev/null; echo $? > "$T/pr.$i" ) & done; wait
ok "FLOOR: 10 concurrent picks on a host near 90 (load5 85) still admit exactly one" '[ "$(cat "$T"/pc.* | grep -c .)" = 1 ]'
hl worker_a 1.0; now=$(date +%s); : > "$T/ledger"; for k in 290 250 210 170 130 90 60 25; do echo "e $((now - k))" >> "$T/ledger"; done; pl e
ok "FLOOR: an idle host after 8 starts in 300 s (load5 1 + 8 x 10 = 81 under 90, last 25 s ago) still starts a row: it refills fast" '[ "$out" = e ] && [ $rc = 0 ]'
now=$(date +%s); : > "$T/ledger"; for k in 290 260 230 200 170 130 90 60 25; do echo "e $((now - k))" >> "$T/ledger"; done; pl e
ok "FLOOR (other way): after 9 starts in 300 s the charge still holds it (1 + 9 x 10 = 91 over 90)" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "load5 1.0 + 9 pick(s) x 10 = 91.00 over hold 90" "$T/err"'
hl worker_a 1.0; hl worker_b 1.0
# L9 4 Dec (XO, release 34: #85563 rows paced ~12 min): a launch whose tag hint names a PRIO-PRS PR skips PACE; LOAD-HOLD stays. Both ways.
printf '# PRIO-PRS.txt\n15563 XO release 34 gate\n' > "$T/PRIO-PRS.txt"; S40=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
hl worker_a 60.0; hl worker_b 60.0; now=$(date +%s); printf 'e %s\n9 %s\n' $((now - 10)) $((now - 10)) > "$T/ledger"
out=$(SLOTPICK_TAGHINT="queue-X-coversplit.sh 15563 $S40 scripts/check-tests-lane.sh cover15563" bash "$T/slotpick.sh" e 9 2>"$T/err"); rc=$?
ok "PRIO (bypass removed 5 Dec): both hosts paced (a start 10 s ago), a PRIO-PRS #85563 launch is paced like any (exit 4), logged PACE-PRIO" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "PACE-PRIO: the launch names PRIO-PRS #85563: gap and charge apply" "$T/err" && grep -q "HOLD: PACE" "$T/err"'
hl worker_a 60.0; hl worker_b 60.0; now=$(date +%s); printf 'e %s\ne %s\ne %s\n' $((now - 280)) $((now - 260)) $((now - 240)) > "$T/ledger"
out=$(SLOTPICK_TAGHINT="q.sh cover15563" bash "$T/slotpick.sh" e 2>"$T/err"); rc=$?
ok "PRIO pays the charge: load5 60 + 3 picks x 10 = 90.00 is not over 90, a 4th would be: a PRIO launch with 4 picks is held" '[ "$out" = e ] && [ $rc = 0 ]'
out=$(SLOTPICK_TAGHINT="q.sh cover15564" bash "$T/slotpick.sh" e 2>"$T/err"); rc=$?
ok "PRIO pays the charge (next caller): the PRIO pick is in the ledger, so a plain launch now sees load5 60 + 4 x 10 = 100.00 over 90 -> held" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "load5 60.0 + 4 pick(s) x 10 = 100.00 over hold 90" "$T/err"'
now=$(date +%s); printf 'e %s\n9 %s\n' $((now - 10)) $((now - 10)) > "$T/ledger"
out=$(SLOTPICK_TAGHINT="queue-X-coversplit.sh 15564 $S40 scripts/check-tests-lane.sh cover15564" bash "$T/slotpick.sh" e 9 2>"$T/err"); rc=$?
ok "PRIO (other way): the same state for a plain PR (#85564) is still paced (exit 4)" '[ -z "$out" ] && [ $rc = 4 ] && ! grep -q PACE-PRIO "$T/err"'
now=$(date +%s); printf 'e %s\n' $((now - 10)) > "$T/ledger"
out=$(SLOTPICK_TAGHINT="q.sh cover155631 60112da8fa0d918cba63e4f03892e1aa116d89da" bash "$T/slotpick.sh" e 2>"$T/err"); rc=$?
ok "PRIO (other way): a longer number (155631) or a 40-hex sha containing 15563 is not the PR -> paced" '[ -z "$out" ] && [ $rc = 4 ]'
hl worker_a 95.0; now=$(date +%s); : > "$T/ledger"
out=$(SLOTPICK_TAGHINT="q.sh cover15563" bash "$T/slotpick.sh" e 2>"$T/err"); rc=$?
ok "PRIO (other way): LOAD-HOLD still applies to a PRIO-PRS launch (load5 95 > 90 -> no start)" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "HOLD: LOAD-HOLD" "$T/err"'
hl worker_a 60.0; hl worker_b 60.0; now=$(date +%s); printf 'e %s\n9 %s\n' $((now - 10)) $((now - 10)) > "$T/ledger"
out=$(env -u L6_SLOT SLOTPICK_DB=0 SLOTPICK_HOLD_WAIT_S=0 SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " bash "$T/queue-X-t.sh" "$S40" cover15563 2>"$T/err"); rc=$?
ok "PRIO via slotdefault (bypass removed): a queue file for cover15563 passes its args as the hint (PACE-PRIO logged) but is held while paced" '[ $rc = 4 ] && grep -q "HELD-NOT-LAUNCHED" "$T/err" && grep -q "PACE-PRIO" "$T/ledger"'
now=$(date +%s); printf 'e %s\n9 %s\n' $((now - 10)) $((now - 10)) > "$T/ledger"
out=$(env -u L6_SLOT SLOTPICK_DB=0 SLOTPICK_HOLD_WAIT_S=0 SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " bash "$T/queue-X-t.sh" "$S40" cover15564 2>"$T/err"); rc=$?
ok "PRIO via slotdefault (other way): the same queue file for cover15564 is held (HELD-NOT-LAUNCHED, exit 4)" '[ $rc = 4 ] && grep -q "HELD-NOT-LAUNCHED" "$T/err"'
rm -f "$T/PRIO-PRS.txt"; hl worker_a 1.0; hl worker_b 1.0
# v3 6 Dec: rr/PICK-CHARGE-BY-KIND (charge by row kind). Both ways: absent = the flat charge exactly as above; present = the sum of
# the recorded charges; a pick with no CHARGE line counts flat; the revert sets the file aside and falls back in the same pick.
unset SLOTPICK_HOST_GAP_S SLOTPICK_PICK_CHARGE; export SLOTPICK_HOST_GAP_S=0; rm -f "$T/LOAD-HOLD" "$T/PICK-CHARGE-BY-KIND"
cbk() { printf '%s\n' "# test table" "revert-over 96" "10 check-tests-lane" "4 cover|gaterow   # script gates" "8 gated" > "$T/PICK-CHARGE-BY-KIND"; }
now=$(date +%s); hl worker_a 50.0; hl worker_b 60.0
printf '9 %s\n9 %s\n9 %s\n9 %s\n' $((now - 200)) $((now - 190)) $((now - 180)) $((now - 170)) > "$T/ledger"; pl 9 4
ok "CHARGE (file absent): worker_b at load5 60 + 4 picks x 10 = 100 > 90 -> held, flat text as before" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "worker_b(load5 60.0 + 4 pick(s) x 10 = 100.00 over hold 90)" "$T/err"'
cbk; { for d in 200 190 180 170; do echo "# $((now - d)) CHARGE 9 4"; echo "9 $((now - d))"; done; } > "$T/ledger"; SLOTPICK_TAGHINT="queue-X-gaterow.sh abc cover15000g1a2b scripts/check-x.sh" pl 9 4
ok "CHARGE (file present): the same four picks recorded at 4 each: 60 + 16 = 76 under 90 -> worker_b starts a row" '{ [ "$out" = 9 ] || [ "$out" = 4 ]; } && [ $rc = 0 ]'
ok "CHARGE: the pick writes its own charge line before its ledger line (cover hint -> 4)" 'grep -qE "^# [0-9]+ CHARGE $out 4$" "$T/ledger" && [ "$(grep -A1 -E "^# [0-9]+ CHARGE $out 4$" "$T/ledger" | tail -n 1 | cut -d" " -f1)" = "$out" ]'
cbk; printf '9 %s\n9 %s\n9 %s\n9 %s\n' $((now - 200)) $((now - 190)) $((now - 180)) $((now - 170)) > "$T/ledger"; pl 9 4
ok "CHARGE (other way): picks with NO charge line count at the flat 10: 60 + 40 = 100 -> held, text says charged by kind" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "worker_b(load5 60.0 + 4 pick(s) charged 40.00 by kind = 100.00 over hold 90)" "$T/err"'
cbk; rm -f "$T/ledger"; SLOTPICK_TAGHINT="queue-X-gaterow.sh abc cover15000gf384 scripts/check-tests-lane.sh" pl 9 4
ok "CHARGE: first match wins: a tests-lane cover is charged 10, not the cover line's 4" 'grep -qE "^# [0-9]+ CHARGE $out 10$" "$T/ledger"'
printf '%s\n' "10 check-tests-lane|kind:tests-lane" "4 l4g62x|cover" > "$T/PICK-CHARGE-BY-KIND"; rm -f "$T/ledger"; SLOTPICK_KIND=tests-lane SLOTPICK_TAGHINT="l4g62x15000 #85000" pl 9 4
ok "CHARGE: a launcher's SLOTPICK_KIND=tests-lane is matched as kind:tests-lane (10), ahead of a later line its hint also matches" 'grep -qE "^# [0-9]+ CHARGE $out 10$" "$T/ledger"'
printf '%s\n' "6 #85810([[:space:]]|\$)   # the sync's rows" "4 cover" > "$T/PICK-CHARGE-BY-KIND"; rm -f "$T/ledger"; SLOTPICK_TAGHINT="l5tl15810 #85810" pl 9 4
ok "CHARGE: a rule regex may name #<PR>; only whitespace + # starts a comment (L6 review M1)" 'grep -qE "^# [0-9]+ CHARGE $out 6$" "$T/ledger"'
cbk; rm -f "$T/ledger"; SLOTPICK_TAGHINT="l5xx15000 #85000" pl 9 4
ok "CHARGE: a hint no line matches is charged the flat 10" 'grep -qE "^# [0-9]+ CHARGE $out 10$" "$T/ledger"'
cbk; rm -f "$T/ledger"; SLOTPICK_TAGHINT="queue-X-gated-nx.sh a b gated" pl 9 4
ok "CHARGE: a gated row is charged 8" 'grep -qE "^# [0-9]+ CHARGE $out 8$" "$T/ledger"'
cbk; hl worker_a 97.0; hl worker_b 60.0; { for d in 200 190 180 170; do echo "# $((now - d)) CHARGE 9 4"; echo "9 $((now - d))"; done; } > "$T/ledger"; SLOTPICK_TAGHINT="x cover15000g1a2b" pl 9 4 e
ok "CHARGE-REVERT: a host over revert-over 96 sets the file aside, logs it, and THIS pick already uses the flat charge (60 + 40 -> held)" '[ ! -e "$T/PICK-CHARGE-BY-KIND" ] && ls "$T"/PICK-CHARGE-BY-KIND.reverted-* >/dev/null 2>&1 && grep -q "CHARGE-REVERT: worker_a load5 97.0" "$T/err" && [ $rc = 4 ] && grep -q "4 pick(s) x 10 = 100.00" "$T/err"'
rm -f "$T"/PICK-CHARGE-BY-KIND.reverted-*; printf 'not a table\n4\nx y z\n4 ([bad\n' > "$T/PICK-CHARGE-BY-KIND"; hl worker_a 50.0; hl worker_b 60.0; rm -f "$T/ledger"; SLOTPICK_TAGHINT="x cover15000g1a2b" pl 9 4
ok "CHARGE: a malformed table (bad lines, a bad regex) charges the flat 10 and still picks" '[ $rc = 0 ] && grep -qE "^# [0-9]+ CHARGE $out 10$" "$T/ledger"'
rm -f "$T/PICK-CHARGE-BY-KIND"; hl worker_a 1.0; hl worker_b 1.0
# v3 6 Dec: rr/PICK-GAP (the start gap above the floor). Both ways: absent = 120 s as before; present = the file's gap; the
# revert sets the file aside and the same pick uses 120 s again; a value outside [low gap, default) is ignored.
unset SLOTPICK_HOST_GAP_S SLOTPICK_PICK_CHARGE; rm -f "$T/LOAD-HOLD" "$T/PICK-CHARGE-BY-KIND" "$T/PICK-GAP"
hl worker_a 60.0; hl worker_b 60.0; echo "e $(( $(date +%s) - 60 ))" > "$T/ledger"; pl e
ok "GAP (file absent): a host at load5 60, 60 s after a start -> no start, as before (120 s)" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "1 start(s) in the last 120s" "$T/err"'
printf '%s\n' "# test" "gap 45" "revert-over 96" > "$T/PICK-GAP"; echo "e $(( $(date +%s) - 60 ))" > "$T/ledger"; pl e
ok "GAP (file present, 45): the same host 60 s after a start -> starts a row" '[ "$out" = e ] && [ $rc = 0 ]'
echo "e $(( $(date +%s) - 30 ))" > "$T/ledger"; pl e
ok "GAP (other way): 30 s after a start is inside the 45 s gap -> no start, and the text names 45s" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "1 start(s) in the last 45s" "$T/err"'
hl worker_a 30.0; echo "e $(( $(date +%s) - 25 ))" > "$T/ledger"; pl e
ok "GAP: under the 48 floor the low-load gap (20 s) still applies with the file present" '[ "$out" = e ] && [ $rc = 0 ]'
hl worker_a 60.0; hl worker_b 97.0; echo "e $(( $(date +%s) - 60 ))" > "$T/ledger"; pl e 9
ok "GAP-REVERT: a read host over revert-over 96 sets the file aside, logs it, and THIS pick uses 120 s again (held)" '[ ! -e "$T/PICK-GAP" ] && ls "$T"/PICK-GAP.reverted-* >/dev/null 2>&1 && grep -q "GAP-REVERT: worker_b load5 97.0" "$T/err" && [ $rc = 4 ] && grep -q "1 start(s) in the last 120s" "$T/err"'
rm -f "$T"/PICK-GAP.reverted-*; hl worker_b 60.0
printf '%s\n' "gap 45" "above 80" "revert-over 90" > "$T/PICK-GAP"; hl worker_a 85.0; hl worker_b 60.0; echo "e $(( $(date +%s) - 60 ))" > "$T/ledger"; pl e
ok "GAP above: a host at load5 85, over the 'above 80' line, keeps the 120 s gap (held), and the file stays" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "1 start(s) in the last 120s" "$T/err" && [ -e "$T/PICK-GAP" ]'
hl worker_a 79.0; echo "e $(( $(date +%s) - 60 ))" > "$T/ledger"; pl e
ok "GAP above (other way): the same host at load5 79 uses the 45 s gap -> starts a row" '[ "$out" = e ] && [ $rc = 0 ]'
hl worker_a unread; echo "e $(( $(date +%s) - 60 ))" > "$T/ledger"; pl e
ok "GAP: a host whose load could not be read keeps the 120 s gap (held), file present" '[ -z "$out" ] && [ $rc = 4 ] && grep -q "1 start(s) in the last 120s" "$T/err"'
hl worker_a 79.0
hl worker_a 60.0
gapbad=; for gv in "gap 5" "gap 500" "gap abc" "nonsense" "gap"; do printf '%s\n' "$gv" > "$T/PICK-GAP"; echo "e $(( $(date +%s) - 60 ))" > "$T/ledger"; pl e; [ -z "$out" ] && [ $rc = 4 ] && grep -q "in the last 120s" "$T/err" || { gapbad="$gv"; break; }; done
ok "GAP: a value under the low-load gap, over the default, or malformed is ignored (120 s stays)" '[ -z "${gapbad:-}" ]'
rm -f "$T/PICK-GAP"; hl worker_a 1.0; hl worker_b 1.0
# v3 6 Dec: rr/PICK-LOAD-WEIGHT (a heavy pick avoids the busier host). b = worker_a with one holder, 9 = worker_b empty.
export SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0; rm -f "$T/ledger" "$T/PICK-LOAD-WEIGHT"; hl worker_a 54.0; hl worker_b 68.0
SLOTPICK_KIND=tests-lane pl b 9
ok "LOAD-WEIGHT (file absent): a full test-suite pick takes the shorter queue on the busier host (9), as before" '[ "$out" = 9 ] && [ $rc = 0 ]'
echo 10 > "$T/PICK-LOAD-WEIGHT"; rm -f "$T/ledger"; SLOTPICK_KIND=tests-lane pl b 9
ok "LOAD-WEIGHT (file present, 10): hosts at 54 and 68 -> the full test-suite pick goes to the quieter host (b), logged" '[ "$out" = b ] && [ $rc = 0 ] && grep -q "LOAD-WEIGHT: heavy pick: worker_b is more than 10 over" "$T/err"'
rm -f "$T/ledger"; pl b 9
ok "LOAD-WEIGHT (other way): a light pick is untouched (9)" '[ "$out" = 9 ] && [ $rc = 0 ] && ! grep -q LOAD-WEIGHT "$T/err"'
hl worker_b 60.0; rm -f "$T/ledger"; SLOTPICK_KIND=tests-lane pl b 9
ok "LOAD-WEIGHT (other way): a difference of 6 is inside the 10 points -> shorter queue wins (9)" '[ "$out" = 9 ] && [ $rc = 0 ]'
hl worker_b 68.0; rm -f "$T/ledger"; SLOTPICK_KIND=tests-lane pl 9 4
ok "LOAD-WEIGHT: when only the busier host has candidate slots the pick still lands there (never refused)" '{ [ "$out" = 9 ] || [ "$out" = 4 ]; } && [ $rc = 0 ]'
echo "10 gs13lab" > "$T/PICK-LOAD-WEIGHT"; rm -f "$T/ledger"; SLOTPICK_TAGHINT="l5gs13lab #int" pl b 9
ok "LOAD-WEIGHT regex: a row whose hint matches the file's regex (a lab build) counts as heavy -> quieter host (b)" '[ "$out" = b ] && [ $rc = 0 ]'
rm -f "$T/ledger"; SLOTPICK_TAGHINT="l2c15000 #85000" pl b 9
ok "LOAD-WEIGHT regex (other way): a hint that does not match stays a light pick (9)" '[ "$out" = 9 ] && [ $rc = 0 ]'
echo junk > "$T/PICK-LOAD-WEIGHT"; rm -f "$T/ledger"; SLOTPICK_KIND=tests-lane pl b 9
ok "LOAD-WEIGHT: a malformed file is off (9)" '[ "$out" = 9 ] && [ $rc = 0 ]'
rm -f "$T/PICK-LOAD-WEIGHT" "$T/ledger"; hl worker_a 1.0; hl worker_b 1.0
[ $bad = 0 ] && echo "TEST-SLOTPICK PASS" || echo "TEST-SLOTPICK FAIL"; exit $bad
