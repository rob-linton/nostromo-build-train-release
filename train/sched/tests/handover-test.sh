#!/bin/bash
# handover-test.sh [reference picker without hand-over lines]: the hand-over lines (../handover.diff applied to the live
# picker it is cut against, slotpick.sh.base-<hash>; the reference is that picker with the first hand-over lines taken out) and the
# shadow mode, on the stub fixture. Temp dirs only: the patched picker is built in a temp dir with `patch -o`, and every
# path variable of the picker points into the temp dir. Exit 0 = every arm PASS.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); REF=${1:-$HERE/../slotpick.sh.ref-agetrim}; ENG=${SCHED_V3_ENGINE:-$HERE/../pick.py}
BASEP=${HANDOVER_BASE:-$HERE/../slotpick.sh.base-000000000000}     # the picker handover.diff is cut against (lane 6's file with the age cut)
. "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
ok() { if eval "$2"; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (out='${out:-}' rc=${rc:-} exp='${exp:-}' err=$(tail -n 3 "$D/err" 2>/dev/null | tr '\n' ' ' | cut -c1-300))"; fi; }
patch -s -o "$T/patched.sh" "$BASEP" "$HERE/../handover.diff" || { echo "FAIL handover.diff does not apply to $BASEP"; exit 1; }
export SCHED_V3_ENGINE=$ENG
# fresh <name>: a new state dir D with the patched picker, and its twin R with the unpatched reference (the expected answer)
fresh() { D=$T/$1; R=$T/$1.ref; for d in "$D" "$R"; do mkfix "$d"; mk "$d" worker_a b 1; mk "$d" worker_a c none; mk "$d" worker_b 9 1; mk "$d" worker_b 4 2; hl "$d" worker_a 30.0; hl "$d" worker_b 40.0; done
  cp "$T/patched.sh" "$D/slotpick.sh"; cp "$REF" "$R/slotpick.sh"; : > "$D/SCHED-V3-TESTMODE"; usefix "$D"; export SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0; unset SLOTPICK_HOLD_OK SLOTPICK_TAGHINT; }
# on [engine file]: switch the engine on the way install-engine.sh --switch-on does: the flag's first word is the engine's sha256
on() { sha256sum "${1:-${SCHED_V3_ENGINE:-$ENG}}" 2>/dev/null | cut -d' ' -f1 > "$D/SCHED-V3-ON"; }
# both <file> <content>: the same control file in D and R
both() { printf '%s' "$2" > "$D/$1"; printf '%s' "$2" > "$R/$1"; }
refpick() { exp=$( (usefix "$R"; bash "$R/slotpick.sh" "$@" 2>"$R/err") ); exprc=$?; }
call() { out=$(bash "$D/slotpick.sh" "$@" 2>"$D/err"); rc=$?; }
nlines() { [ -e "$1" ] && wc -l < "$1" || echo 0; }

# A. no flag file: the patched picker is the bash picker (the five suites prove this at length; here one identical call)
fresh a; refpick b c 9 4; call b c 9 4
ok "A  no flag: same answer as the unpatched picker, no engine, no extra file" '[ "$out" = "$exp" ] && [ $rc = "$exprc" ] && [ ! -e "$D/decisions.jsonl" ] && [ ! -e "$D/sched-v3-fallback.log" ] && [ "$(sed -E "s/[0-9]{10}/E/" "$D/ledger")" = "$(sed -E "s/[0-9]{10}/E/" "$R/ledger")" ]'
# B. flag present, healthy engine: the engine answers (its decision log gets the line), the flag stays
fresh b; on; refpick b c 9 4; call b c 9 4
ok "B1 flag present, healthy engine: the engine answered ($out; decision-log line written), same slot as bash, flag stays" '[ "$out" = "$exp" ] && [ $rc = 0 ] && [ "$(nlines "$D/decisions.jsonl")" = 1 ] && grep -q "\"slot\": \"$out\"" "$D/decisions.jsonl" && [ -e "$D/SCHED-V3-ON" ] && [ ! -e "$D/sched-v3-fallback.log" ] && grep -q "^$out [0-9]*$" "$D/ledger"'
hl "$D" worker_a 120.0; hl "$D" worker_b 120.0; export SLOTPICK_HOLD_OK=1; call b c 9 4
ok "B2 the engine's HOLD passes through: stdout HOLD, exit 4, flag stays" '[ "$out" = HOLD ] && [ $rc = 4 ] && [ "$(nlines "$D/decisions.jsonl")" = 2 ] && [ -e "$D/SCHED-V3-ON" ]'
unset SLOTPICK_HOLD_OK; call b c 9 4
ok "B3 a direct caller's hold: empty stdout, exit 4" '[ -z "$out" ] && [ $rc = 4 ] && [ -e "$D/SCHED-V3-ON" ]'
echo "disk 91%" > "$D/SLOTPICK-PAUSE"; call b c 9 4; rm -f "$D/SLOTPICK-PAUSE"
ok "B4 the engine's PAUSED passes through: stdout PAUSED, exit 3, flag stays" '[ "$out" = PAUSED ] && [ $rc = 3 ] && [ -e "$D/SCHED-V3-ON" ] && grep -q "PAUSED: disk (disk 91%)" "$D/err"'
# C. engine fault (exit 111): the bash picker answers this very call, the flag is set aside, both logs get their line
fresh c; on; refpick b c 9 4; export SLOTPICK_TAGHINT="q.sh cover15563"; SCHED_V3_FAULT=1 call b c 9 4
ok "C1 engine exits 111: bash answers with the right slot ($out), flag set aside, fallback line (exit=111, reason, hint), ledger TRIP line" '[ "$out" = "$exp" ] && [ $rc = 0 ] && [ ! -e "$D/SCHED-V3-ON" ] && ls "$D"/SCHED-V3-ON.tripped-* >/dev/null 2>&1 && [ "$(nlines "$D/sched-v3-fallback.log")" = 1 ] && grep -q "exit=111 reason=SCHED-V3 engine fault: .* hint=q.sh cover15563" "$D/sched-v3-fallback.log" && grep -q "^# [0-9]* SCHED-V3-TRIP: the engine exited 111" "$D/ledger" && [ ! -e "$D/decisions.jsonl" ]'
SCHED_V3_FAULT=1 call b c 9 4
ok "C2 the next call does not invoke the engine (no new fallback line, no decision line) and is answered" '[ -n "$out" ] && [ $rc = 0 ] && [ "$(nlines "$D/sched-v3-fallback.log")" = 1 ] && [ ! -e "$D/decisions.jsonl" ] && [ "$(grep -c SCHED-V3-TRIP "$D/ledger")" = 1 ]'
# D. engine hangs past the timeout
fresh d; on; refpick b c 9 4; t0=$(date +%s); SCHED_V3_FAULT=hang SCHED_V3_TIMEOUT_S=2 call b c 9 4; t1=$(date +%s)
ok "D1 engine hangs: killed at the timeout (2 s here; took $((t1 - t0)) s), bash answers ($out), flag set aside, fallback line exit=124" '[ "$out" = "$exp" ] && [ $rc = 0 ] && [ ! -e "$D/SCHED-V3-ON" ] && grep -q "exit=124 " "$D/sched-v3-fallback.log" && [ $((t1 - t0)) -le 8 ]'
SCHED_V3_FAULT=hang SCHED_V3_TIMEOUT_S=2 call b c 9 4
ok "D2 the next call does not invoke the engine" '[ -n "$out" ] && [ "$(nlines "$D/sched-v3-fallback.log")" = 1 ]'
# E. engine path missing
fresh e; on; refpick b c 9 4; SCHED_V3_ENGINE=/nonexistent/pick.py call b c 9 4
ok "E1 engine file missing: bash answers ($out), flag set aside, fallback line (exit=$(sed -E 's/.*exit=([0-9]+).*/\1/' "$D/sched-v3-fallback.log" 2>/dev/null))" '[ "$out" = "$exp" ] && [ $rc = 0 ] && [ ! -e "$D/SCHED-V3-ON" ] && [ "$(nlines "$D/sched-v3-fallback.log")" = 1 ]'
SCHED_V3_ENGINE=/nonexistent/pick.py call b c 9 4
ok "E2 the next call does not invoke the engine" '[ -n "$out" ] && [ "$(nlines "$D/sched-v3-fallback.log")" = 1 ]'
# E3. an engine that exits 0 with an answer outside the picker's contract is not believed
fresh e3; on; refpick b c 9 4; printf 'print("slot-nine")\n' > "$D/fake.py"; on "$D/fake.py"; SCHED_V3_ENGINE="$D/fake.py" call b c 9 4
ok "E3 engine exits 0 but prints 'slot-nine': bash answers ($out), flag set aside, the fallback line says why" '[ "$out" = "$exp" ] && [ $rc = 0 ] && [ ! -e "$D/SCHED-V3-ON" ] && grep -q "exit=0 reason=its answer .slot-nine. is not one this picker gives" "$D/sched-v3-fallback.log"'
# F. a host over a revert-over bar. Engine called as the hand-over calls it (SCHED_V3_HANDOVER=1): exit 111, nothing written
for f in PICK-GAP PICK-CHARGE-BY-KIND; do
  fresh f-$f; hl "$D" worker_a 30.0; hl "$D" worker_b 88.0; hl "$R" worker_b 88.0
  [ $f = PICK-GAP ] && both PICK-GAP $'gap 60\nrevert-over 85\n' || both PICK-CHARGE-BY-KIND $'3 cover\nrevert-over 85\n'
  export SLOTPICK_HOST_GAP_S=120 SLOTPICK_PICK_CHARGE=10; echo "b $(( $(date +%s) - 500 ))" > "$D/ledger"; cp "$D/ledger" "$R/ledger"; cp "$D/ledger" "$D/ledger.before"
  out=$(SCHED_V3_HANDOVER=1 SCHED_V3_DIR="$D" SCHED_V3_PPID=$$ python3 -I -S "$ENG" b c 9 4 2>"$D/err" 3>"$D/fd3"); rc=$?
  ok "F1 $f: engine with SCHED_V3_HANDOVER=1 and worker_b over revert-over: exit 111, nothing on stdout, data file still there, ledger unchanged, reason on stderr" '[ -z "$out" ] && [ $rc = 111 ] && [ -e "$D/$f" ] && ! ls "$D"/$f.reverted-* >/dev/null 2>&1 && cmp -s "$D/ledger" "$D/ledger.before" && grep -qx "SCHED-V3 overload: worker_b load5 88.0 over rr/$f'"'"'s revert-over 85" "$D/err"'
  # the other way: without SCHED_V3_HANDOVER (the shim) the engine performs the self-revert itself, as the bash picker does
  mkdir -p "$D/shim"; cp -r "$D/fix" "$D/bh.sh" "$D/$f" "$D/ledger" "$D/shim/"; cp "$HERE/../slotpick.sh" "$D/shim/slotpick.sh"
  out=$( (usefix "$D/shim"; bash "$D/shim/slotpick.sh" b c 9 4 2>"$D/err") ); rc=$?; refpick b c 9 4
  ok "F2 $f: engine without SCHED_V3_HANDOVER sets the file aside itself and answers as bash does ($out)" '[ "$out" = "$exp" ] && [ $rc = "$exprc" ] && [ ! -e "$D/shim/$f" ] && ls "$D"/shim/$f.reverted-* >/dev/null 2>&1 && ls "$R"/$f.reverted-* >/dev/null 2>&1 && grep -q "REVERT: worker_b load5 88.0 is over revert-over 85" "$D/shim/ledger"'
  # through the patched picker with the flag present: engine flag set aside FIRST, then bash answers and sets the data file aside
  on; call b c 9 4
  ok "F3 $f: through the hand-over: SCHED-V3-ON set aside, bash answers ($out), then bash sets $f aside; fallback line names the overload" '[ "$out" = "$exp" ] && [ $rc = "$exprc" ] && [ ! -e "$D/SCHED-V3-ON" ] && ls "$D"/SCHED-V3-ON.tripped-* >/dev/null 2>&1 && [ ! -e "$D/$f" ] && ls "$D"/$f.reverted-* >/dev/null 2>&1 && grep -q "exit=111 reason=SCHED-V3 overload: worker_b load5 88.0 over rr/$f.s revert-over 85 hint=" "$D/sched-v3-fallback.log" && [ "$(grep -n "SCHED-V3-TRIP" "$D/ledger" | cut -d: -f1)" -lt "$(grep -n "REVERT:" "$D/ledger" | cut -d: -f1)" ]'
done
# G. shadow mode: the bash picker answers exactly as without it; the engine's would-be answer lands in the shadow log
fresh g; echo 1 > "$D/SCHED-V3-SHADOW"; refpick b c 9 4; call b c 9 4; for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$D/shadow.jsonl" ] && break; sleep 0.3; done
ok "G1 shadow (1 in 1): bash's answer and exit code unchanged ($out), ledger as without the shadow, one shadow line with same=true" '[ "$out" = "$exp" ] && [ $rc = "$exprc" ] && [ "$(sed -E "s/[0-9]{10}/E/" "$D/ledger")" = "$(sed -E "s/[0-9]{10}/E/" "$R/ledger")" ] && [ "$(nlines "$D/shadow.jsonl")" = 1 ] && grep -q "\"bash\": {\"out\": \"$out\", \"rc\": 0, " "$D/shadow.jsonl" && grep -q "\"v3\": {\"out\": \"$out\", \"rc\": 0, " "$D/shadow.jsonl" && grep -q "\"same\": true" "$D/shadow.jsonl" && [ ! -e "$D/decisions.jsonl" ] && [ ! -e "$D/w.tsv" ]'
hl "$D" worker_a 60.0; hl "$D" worker_b 60.0; now=$(date +%s); printf 'c %s\n9 %s\n' $((now - 5)) $((now - 5)) >> "$D/ledger"
cp "$D/ledger" "$D/ledger.before"; export SLOTPICK_HOLD_OK=1 SLOTPICK_HOST_GAP_S=120; call b c 9 4; sleep 1.5
ok "G2 shadow of a HOLD (both hosts started a row 5 s ago): bash says HOLD exit 4, the engine agrees (same=true), the shadow wrote nothing but its log line" '[ "$out" = HOLD ] && [ $rc = 4 ] && [ "$(nlines "$D/shadow.jsonl")" = 2 ] && tail -n 1 "$D/shadow.jsonl" | grep -q "\"bash\": {\"out\": \"HOLD\", \"rc\": 4, \"reason\": \"HOLD: PACE:" && tail -n 1 "$D/shadow.jsonl" | grep -q "\"v3\": {\"out\": \"HOLD\", \"rc\": 4, \"reason\": \"HOLD: PACE:.*\"same\": true" && [ "$(( $(nlines "$D/ledger") - $(nlines "$D/ledger.before") ))" = 1 ]'
unset SLOTPICK_HOLD_OK; export SLOTPICK_HOST_GAP_S=0
# G3 ordered picker: a head that picks, and a waiter held behind a head
fresh g3; echo 1 > "$D/SCHED-V3-SHADOW"; touch "$D/PICKER-ORDERED"; printf '111\n' > "$D/class-release.txt"; sleep 300 & SL=$!
now=$(date +%s); printf 'old1\t1\t%s\t%s\t%s\t0\tx #111\n' $((now - 50)) "$now" "$SL" > "$D/w.tsv"
out=$(SLOTPICK_WAITER_ID=late5 SLOTPICK_TAGHINT="y #555" SLOTPICK_HOLD_OK=1 bash "$D/slotpick.sh" b c 9 4 2>"$D/err"); rc=$?; sleep 1.5
ok "G3 shadow, ordered: a class-5 caller held behind a class-1 waiter: bash HOLD exit 4, engine the same (class 5 in the line)" '[ "$out" = HOLD ] && [ $rc = 4 ] && tail -n 1 "$D/shadow.jsonl" | grep -q "\"v3\": {\"out\": \"HOLD\", \"rc\": 4, \"reason\": \"WAIT: head is old1.*\"same\": true.*\"class\": 5"'
cp "$D/w.tsv" "$D/w.before"
out=$(SLOTPICK_WAITER_ID=old1 SLOTPICK_WAITER_PID=$SL SLOTPICK_TAGHINT="x #111" SLOTPICK_HOLD_OK=1 bash "$D/slotpick.sh" b c 9 4 2>"$D/err"); rc=$?; sleep 1.5; kill $SL 2>/dev/null
ok "G4 shadow, ordered: the head picks ($out) and is dropped from the waiter file; the engine, given the state before the pick, picks the same; the waiter file is as bash left it" '[ $rc = 0 ] && [ -n "$out" ] && ! grep -q "^old1	" "$D/w.tsv" && grep -q "^late5	" "$D/w.tsv" && tail -n 1 "$D/shadow.jsonl" | grep -q "\"v3\": {\"out\": \"$out\", \"rc\": 0,.*\"same\": true.*\"class\": 1"'
# H. the shadow can never break a pick: a missing engine, a faulting engine, a hanging engine
for mode in missing fault hang; do fresh h-$mode; echo 1 > "$D/SCHED-V3-SHADOW"; refpick b c 9 4; t0=$(date +%s%N)
  case $mode in missing) SCHED_V3_ENGINE=/nonexistent/pick.py call b c 9 4;; fault) SCHED_V3_FAULT=1 call b c 9 4;; hang) SCHED_V3_FAULT=hang call b c 9 4;; esac; t1=$(date +%s%N)
  ok "H  shadow with a $mode engine: bash's answer and exit code unchanged ($out), the caller not delayed ($(( (t1 - t0) / 1000000 )) ms), flag stays, nothing tripped" '[ "$out" = "$exp" ] && [ $rc = "$exprc" ] && [ $(( (t1 - t0) / 1000000 )) -lt 3000 ] && [ -e "$D/SCHED-V3-SHADOW" ] && [ ! -e "$D/sched-v3-fallback.log" ] && [ "$(sed -E "s/[0-9]{10}/E/" "$D/ledger")" = "$(sed -E "s/[0-9]{10}/E/" "$R/ledger")" ]'
done
# I. sampling: the file's first line sets the share (0 = no call is sampled); SCHED_V3_SHADOW_N overrides the file
fresh i; echo 0 > "$D/SCHED-V3-SHADOW"; for _ in 1 2 3 4 5 6; do rm -f "$D/ledger"; call b c 9 4; done; sleep 1
ok "I1 first line of the flag file sets the share (0: no shadow line in 6 calls)" '[ ! -e "$D/shadow.jsonl" ]'
rm -f "$D/ledger"; SCHED_V3_SHADOW_N=1 call b c 9 4; sleep 1.5
ok "I2 the share comes from the flag file only: SCHED_V3_SHADOW_N in a caller's environment changes nothing (still no line; review M1)" '[ ! -e "$D/shadow.jsonl" ]'
echo 5 > "$D/SCHED-V3-SHADOW"; n0=$(nlines "$D/shadow.jsonl"); for _ in $(seq 1 32); do rm -f "$D/ledger"; call b c 9 4; done; sleep 2; n1=$(( $(nlines "$D/shadow.jsonl") - n0 ))
ok "I3 a share of 1 in 5: 32 calls gave $n1 shadow lines (some, not all)" '[ "$n1" -ge 1 ] && [ "$n1" -le 20 ]'
# J. SCHED-V3-ON wins over SCHED-V3-SHADOW
fresh j; on; echo 1 > "$D/SCHED-V3-SHADOW"; call b c 9 4; sleep 1
ok "J  both flags: the engine answers (decision line), no shadow line" '[ $rc = 0 ] && [ "$(nlines "$D/decisions.jsonl")" = 1 ] && [ ! -e "$D/shadow.jsonl" ]'
# K. side by side on ONE ledger: the same flock on the same lock file. 12 concurrent picks, 6 by the bash picker and 6 by the
# engine (its shim), one host at load5 85 (10 per pick over 300 s: one start fits under the hold of 90) -> exactly one start
fresh k; hl "$D" worker_a 85.0; cp "$HERE/../slotpick.sh" "$D/shim.sh"; cp "$REF" "$D/bash.sh"; unset SLOTPICK_HOST_GAP_S SLOTPICK_PICK_CHARGE
for i in 1 2 3 4 5 6; do ( bash "$D/bash.sh" b c > "$D/kb.$i" 2>/dev/null; echo $? > "$D/kbr.$i" ) & ( bash "$D/shim.sh" b c > "$D/kv.$i" 2>/dev/null; echo $? > "$D/kvr.$i" ) & done; wait
np=$(cat "$D"/kb.[0-9] "$D"/kv.[0-9] | grep -c .); nh=$(cat "$D"/kbr.* "$D"/kvr.* | grep -cx 4); nl=$(grep -cE '^[a-z0-9]{1,2} [0-9]+$' "$D/ledger"); out=$np; rc=$nh
ok "K  bash and engine side by side, 12 concurrent picks on one ledger: exactly one start ($np), eleven held ($nh), one pick line ($nl)" '[ "$np" = 1 ] && [ "$nh" = 11 ] && [ "$nl" = 1 ]'
# L. the host-read command the engine hands to the helper is byte-identical to the bash picker's
fresh l; printf '#!/bin/bash\nprintf "%%s\\n" "$@" >> "$REC"\nHOME=$FIX/$1 bash -c "$3"\n' > "$D/bh.sh"; cp "$D/bh.sh" "$R/bh.sh"
( usefix "$R"; REC="$R/rec" bash "$R/slotpick.sh" b c 9 4 2g >/dev/null 2>&1 ); cp "$HERE/../slotpick.sh" "$D/slotpick.sh"; rm -f "$D/ledger"; REC="$D/rec" bash "$D/slotpick.sh" b c 9 4 2g >/dev/null 2>&1
ok "L  the helper gets the same arguments from both (host, run, the read command: $(wc -c < "$D/rec") bytes)" '[ -s "$D/rec" ] && cmp -s "$D/rec" "$R/rec"'
# M. the ledger lock is busy past SLOTPICK_LOCK_WAIT: both warn and pick without it, and write the same ledger
# (6 Dec: the holders slept 3 s; on a loaded box the bash call took longer than that, the engine then found the lock free,
# printed no warning and the case failed 3 runs in 10 (reproduced on purpose with holders of 1 s). Each holder now keeps its lock until both callers have answered.)
fresh m; cp "$HERE/../slotpick.sh" "$D/slotpick.sh"; MLK=; for d in "$D" "$R"; do : > "$d/ledger.lock"; flock "$d/ledger.lock" sleep 120 & MLK="$MLK $!"; done; sleep 0.3
exp=$( (usefix "$R"; SLOTPICK_LOCK_WAIT=1 bash "$R/slotpick.sh" b c 9 4 2>"$R/err") ); exprc=$?; SLOTPICK_LOCK_WAIT=1 call b c 9 4; for p in $MLK; do pkill -P "$p" 2>/dev/null; kill "$p" 2>/dev/null; done; wait 2>/dev/null
ok "M  lock busy: the engine waits the same second, warns and picks as bash does ($out), same stderr and ledger text" '[ "$out" = "$exp" ] && [ $rc = "$exprc" ] && grep -q "WARN: ledger lock busy 1 s; picking without it" "$D/err" && [ "$(sed -E "s/[0-9]{10}/E/" "$D/ledger")" = "$(sed -E "s/[0-9]{10}/E/" "$R/ledger")" ] && cmp -s "$D/err" "$R/err"'
# N. lane 6's review of 6 Dec (H1, M1, M2, L2, L5)
# H1: the caller gives up while the engine is deciding: the engine must write NOTHING. Both ways.
fresh n1; on; export SCHED_V3_FAULT_AT=before-effects SCHED_V3_FAULT_SLEEP=4
python3 - "$D" <<'PY'
import subprocess, sys, os
d = sys.argv[1]
try: subprocess.run(["bash", d + "/slotpick.sh", "b", "c", "9", "4"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2)
except subprocess.TimeoutExpired: pass
PY
sleep 7; unset SCHED_V3_FAULT_AT SCHED_V3_FAULT_SLEEP; out=$(nlines "$D/ledger"); rc=0
ok "N1 H1: the caller's bash is killed (subprocess timeout, as slot-mover does) while the engine decides: no pick line, no ledger line at all, no decision line, the flag stays" '! grep -qE "^[a-z0-9]{1,2} [0-9]+$" "$D/ledger" 2>/dev/null && [ "$(nlines "$D/ledger")" = 0 ] && [ "$(nlines "$D/decisions.jsonl")" = 0 ] && [ -e "$D/SCHED-V3-ON" ]'
fresh n1b; on; export SCHED_V3_FAULT_AT=before-effects SCHED_V3_FAULT_SLEEP=1; refpick b c 9 4; call b c 9 4; unset SCHED_V3_FAULT_AT SCHED_V3_FAULT_SLEEP
ok "N1 control: the same pause with a caller that waits: the engine answers ($out) and writes its pick line" '[ "$out" = "$exp" ] && [ $rc = 0 ] && grep -qE "^$exp [0-9]+$" "$D/ledger" && [ -e "$D/SCHED-V3-ON" ]'
fresh n1c; on; export SCHED_V3_FAULT_AT=before-effects SCHED_V3_FAULT_SLEEP=4; x=$(timeout 2 bash "$D/slotpick.sh" b c 9 4 2>/dev/null); sleep 7; unset SCHED_V3_FAULT_AT SCHED_V3_FAULT_SLEEP; out=$x; rc=0
ok "N1 H1 (TERM form): timeout 2 around the picker in a command substitution: nothing written after the caller left" '[ "$(nlines "$D/ledger")" = 0 ] && [ "$(nlines "$D/decisions.jsonl")" = 0 ]'
# M1: without the TESTMODE file (as in the live folder) the caller's environment cannot redirect or fault the engine
fresh n2; rm -f "$D/SCHED-V3-TESTMODE"; sed -i "s|_v3e=/home/reviewer/train-v3/sched/pick.py; _v3t=300|_v3e=$ENG; _v3t=300|" "$D/slotpick.sh"; on "$ENG"; refpick b c 9 4
SCHED_V3_ENGINE=/nonexistent/pick.py SCHED_V3_FAULT=1 SCHED_V3_TIMEOUT_S=0 SCHED_V3_TEST_NOW=5 call b c 9 4
ok "N2 M1: no TESTMODE file: SCHED_V3_ENGINE, _FAULT, _TIMEOUT_S and _TEST_NOW in the caller's environment are ignored: the fixed engine answers ($out), real time in the ledger, flag stays" '[ "$out" = "$exp" ] && [ $rc = 0 ] && [ -e "$D/SCHED-V3-ON" ] && [ ! -e "$D/sched-v3-fallback.log" ] && ! grep -q "^$exp 5$" "$D/ledger" && grep -qE "^$exp [0-9]{10}$" "$D/ledger"'
fresh n2b; on; refpick b c 9 4; SCHED_V3_FAULT=1 call b c 9 4
ok "N2 control: with the TESTMODE file the same fault switch does reach the engine (flag set aside, bash answers)" '[ "$out" = "$exp" ] && [ ! -e "$D/SCHED-V3-ON" ]'
# L5: the flag must name the installed engine
fresh n3; echo 0000000000000000000000000000000000000000000000000000000000000000 > "$D/SCHED-V3-ON"; refpick b c 9 4; call b c 9 4
ok "N3 L5: a flag naming another engine: the engine is NOT run (no decision line), flag set aside (exit=112), bash answers ($out)" '[ "$out" = "$exp" ] && [ $rc = 0 ] && [ ! -e "$D/SCHED-V3-ON" ] && [ "$(nlines "$D/decisions.jsonl")" = 0 ] && grep -q "exit=112 reason=rr/SCHED-V3-ON names engine" "$D/sched-v3-fallback.log"'
fresh n3b; : > "$D/SCHED-V3-ON"; refpick b c 9 4; call b c 9 4
ok "N3 an empty flag (a bare touch) is refused the same way" '[ "$out" = "$exp" ] && [ ! -e "$D/SCHED-V3-ON" ] && grep -q "exit=112" "$D/sched-v3-fallback.log"'
# L2: only answers this call could get
fresh n4; printf 'print("x")\n' > "$D/fake.py"; on "$D/fake.py"; refpick b c 9 4; SCHED_V3_ENGINE="$D/fake.py" call b c 9 4
ok "N4 L2: the engine names slot x, which this call did not offer: refused, flag set aside, bash answers ($out)" '[ "$out" = "$exp" ] && [ ! -e "$D/SCHED-V3-ON" ] && grep -q "not one this picker gives to this call" "$D/sched-v3-fallback.log"'
fresh n4b; printf 'import sys\nprint("HOLD")\nsys.exit(4)\n' > "$D/fake.py"; on "$D/fake.py"; refpick b c 9 4; SCHED_V3_ENGINE="$D/fake.py" call b c 9 4
ok "N4 L2: HOLD to a caller that did not set SLOTPICK_HOLD_OK: refused, bash answers" '[ "$out" = "$exp" ] && [ ! -e "$D/SCHED-V3-ON" ]'
fresh n4c; printf 'import sys\nprint("HOLD")\nsys.exit(4)\n' > "$D/fake.py"; on "$D/fake.py"; SLOTPICK_HOLD_OK=1 SCHED_V3_ENGINE="$D/fake.py" call b c 9 4
ok "N4 control: the same HOLD to a caller that asked for it is passed on (exit 4, flag stays)" '[ "$out" = HOLD ] && [ $rc = 4 ] && [ -e "$D/SCHED-V3-ON" ]'
# M2: the shadow makes no host read of its own
fresh n5; printf '#!/bin/bash\necho "$1" >> "$BHREC"\nHOME=$FIX/$1 bash -c "$3"\n' > "$D/bh.sh"; export BHREC="$D/bhrec"; echo 1 > "$D/SCHED-V3-SHADOW"; refpick b c 9 4; call b c 9 4
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$D/shadow.jsonl" ] && break; sleep 0.3; done; sleep 0.5
ok "N5 M2: a shadowed call reads each host once (the bash picker's own read; $(nlines "$D/bhrec") reads), and the shadow line is written with same=true and both load readings equal" '[ "$(nlines "$D/bhrec")" = 2 ] && [ "$(nlines "$D/shadow.jsonl")" = 1 ] && grep -q "\"same\": true" "$D/shadow.jsonl" && python3 -c "import json,sys; r=json.loads(open(sys.argv[1]).readline()); sys.exit(0 if r[\"loads\"][\"bash\"]==r[\"loads\"][\"v3\"] and r[\"loads\"][\"v3\"] else 1)" "$D/shadow.jsonl"'
unset BHREC

# O. the callers that give NO slot letters (6 Dec: every live launcher calls `bash slotpick.sh` bare, and the first version
# of the hand-over lines accepted the engine's slot only when it was among the arguments: 12 of the 17 live call forms would
# have set the engine aside at their first pick; tests/callers-test.sh runs all 17). Both ways here.
fresh o1; on; refpick; call
ok "O1 a bare call (no letters): the engine's slot ($out) is accepted, it is the bash picker's answer ($exp), the flag stays, one pick line" '[ $rc = 0 ] && [ -n "$out" ] && [ "$out" = "$exp" ] && [ -e "$D/SCHED-V3-ON" ] && [ ! -e "$D/sched-v3-fallback.log" ] && [ "$(grep -cE "^[a-z0-9]{1,2} [0-9]{10}$" "$D/ledger")" = 1 ]'
fresh o2; printf 'print("zz")\n' > "$D/fake.py"; on "$D/fake.py"; refpick; SCHED_V3_ENGINE="$D/fake.py" call
ok "O2 a bare call and an engine that answers a word that is no slot (zz): refused, the flag is set aside, the bash picker answers ($out)" '[ $rc = 0 ] && [ "$out" = "$exp" ] && [ ! -e "$D/SCHED-V3-ON" ] && grep -q "is not one this picker gives" "$D/sched-v3-fallback.log"'
fresh o3; printf 'print("3a")\n' > "$D/fake.py"; on "$D/fake.py"; refpick; SCHED_V3_ENGINE="$D/fake.py" call
ok "O3 a bare call and an engine that answers a slot of the terminated third host (3a): refused, the bash picker answers ($out)" '[ $rc = 0 ] && [ "$out" = "$exp" ] && [ ! -e "$D/SCHED-V3-ON" ]'
fresh o4; printf 'print("9")\n' > "$D/fake.py"; on "$D/fake.py"; refpick b c; SCHED_V3_ENGINE="$D/fake.py" call b c
ok "O4 letters given (b c), not heavy, and an engine that answers a real slot outside them (9): still refused (the control: the fix did not widen this)" '[ $rc = 0 ] && [ "$out" = "$exp" ] && [ ! -e "$D/SCHED-V3-ON" ]'
fresh o5; on; exp=$( (usefix "$R"; SLOTPICK_HEAVY=1 bash "$R/slotpick.sh" 9 4 2>"$R/err") ); exprc=$?; SLOTPICK_HEAVY=1 call 9 4
ok "O5 SLOTPICK_HEAVY=1 with letters (the picker ignores them): the engine's slot ($out) is accepted though it is not among the letters, and it is the bash picker's answer ($exp)" '[ $rc = "$exprc" ] && [ "$out" = "$exp" ] && [ -e "$D/SCHED-V3-ON" ] && [ ! -e "$D/sched-v3-fallback.log" ]'
ok "O6 the hand-over lines keep no slot list of their own: they ask the picker's own candidate list for the call (SLOTPICK_V3_LIST), read whole into a variable, with no pipe into grep -q" 'grep -q "_v3L=\$(SLOTPICK_V3_LIST=1 bash \"\$0\" \"\$@\"" "$T/patched.sh" && ! grep -qE "_v3L=\" [a-z0-9]" "$T/patched.sh" && ! grep -q "grep -qx -- \"\$_v3a\"" "$T/patched.sh"'
fresh o7; printf 'c retired test\n' > "$D/SLOT-EXCLUSIVE"; printf 'c retired test\n' > "$R/SLOT-EXCLUSIVE"; printf 'print("c")\n' > "$D/fake.py"; on "$D/fake.py"; refpick; SCHED_V3_ENGINE="$D/fake.py" call
ok "O7 a bare call and an engine that answers a slot named in SLOT-EXCLUSIVE (c): refused, the bash picker answers ($out, not c)" '[ $rc = 0 ] && [ "$out" = "$exp" ] && [ "$out" != c ] && [ ! -e "$D/SCHED-V3-ON" ]'
fresh o7b; printf 'c retired test\n' > "$D/SLOT-EXCLUSIVE"; printf 'c retired test\n' > "$R/SLOT-EXCLUSIVE"; on; refpick; call
ok "O7 control: the real engine on the same call never answers the reserved slot and is accepted ($out, the bash picker's $exp)" '[ $rc = 0 ] && [ "$out" = "$exp" ] && [ "$out" != c ] && [ -e "$D/SCHED-V3-ON" ] && [ ! -e "$D/sched-v3-fallback.log" ]'
# the caller restricts the slots through the environment, not through letters (lane 6: per-host proofs, the heavy split)
fresh o8; on; exp=$( (usefix "$R"; SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="9 4" SLOTPICK_HEAVY_OK="9 4" bash "$R/slotpick.sh" 2>"$R/err") ); exprc=$?; SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="9 4" SLOTPICK_HEAVY_OK="9 4" call
ok "O8 SLOTPICK_HEAVY=1 with the caller's own lists (9 4, one host): the real engine's slot ($out) is inside them, is the bash picker's ($exp), accepted" '[ $rc = "$exprc" ] && [ "$out" = "$exp" ] && { [ "$out" = 9 ] || [ "$out" = 4 ]; } && [ -e "$D/SCHED-V3-ON" ] && [ ! -e "$D/sched-v3-fallback.log" ]'
fresh o8b; printf 'print("c")\n' > "$D/fake.py"; on "$D/fake.py"; exp=$( (usefix "$R"; SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="9 4" SLOTPICK_HEAVY_OK="9 4" bash "$R/slotpick.sh" 2>"$R/err") ); SLOTPICK_HEAVY=1 SLOTPICK_HEAVY_SLOTS="9 4" SLOTPICK_HEAVY_OK="9 4" SCHED_V3_ENGINE="$D/fake.py" call
ok "O8 the same call and an engine that answers a slot on the OTHER host (c): refused, the bash picker answers ($out)" '[ $rc = 0 ] && [ "$out" = "$exp" ] && [ ! -e "$D/SCHED-V3-ON" ] && grep -q "is not one this picker gives" "$D/sched-v3-fallback.log"'
fresh o9; printf 'import os\nopen(os.environ["MARK"], "w").write("ran")\nprint("b")\n' > "$D/fake.py"; on "$D/fake.py"; echo 1 > "$D/SCHED-V3-SHADOW"
lst=$(cd "$D" && MARK="$D/engine-ran" SLOTPICK_V3_LIST=1 SCHED_V3_ENGINE="$D/fake.py" bash "$D/slotpick.sh" b c 9 4 2>/dev/null | tr '\n' ' '); sleep 0.5
ok "O9 the list-only run prints the candidate slots ($lst) and runs neither the engine nor the shadow, reads no host, writes no ledger" '[ "$lst" = "b c 9 4 " ] && [ ! -e "$D/engine-ran" ] && [ ! -e "$D/shadow.jsonl" ] && [ ! -e "$D/ledger" ] && [ -e "$D/SCHED-V3-ON" ]'

# O10 (the observer, 7 Dec): the acceptance check must hold EVERY time for a slot that is in the list, the FIRST candidate
# above all: the version before this matched through a pipe into `grep -q` and, under the picker's pipefail, refused a valid
# early slot about 1 time in 10. An engine that always answers the first candidate (b), a bare call, HANDOVER_REPEAT times.
fresh o10; printf 'print("b")\n' > "$D/fake.py"; acc=0; rep=${HANDOVER_REPEAT:-300}
for _ in $(seq 1 "$rep"); do on "$D/fake.py"; o=$(SCHED_V3_ENGINE="$D/fake.py" bash "$D/slotpick.sh" 2>/dev/null); [ "$o" = b ] && [ -e "$D/SCHED-V3-ON" ] && acc=$((acc + 1)); done
ok "O10 an accepted pick of the FIRST candidate, repeated: $acc of $rep accepted, the flag never set aside" '[ "$acc" = "$rep" ] && [ ! -e "$D/sched-v3-fallback.log" ]'

# P. the waiter list is handed to the shadow as the picker saw it (the one install, 7 Dec): on a shadowed call with the
# ordered list on, the picker copies the list before and after its own update; the shadow engine decides on those copies,
# says so in its line, its own list update gives the picker's result, and no copy is left behind. With no shadow flag the
# picker makes no copy at all.
fresh p1; : > "$D/PICKER-ORDERED"; : > "$R/PICKER-ORDERED"; echo 1 > "$D/SCHED-V3-SHADOW"
printf 'other #2|%s\t5\t%s\t%s\t%s\t0\tother #2\n' $$ $(( $(date +%s) - 50 )) $(( $(date +%s) - 2 )) $$ > "$D/w.tsv"; cp "$D/w.tsv" "$R/w.tsv"
exp=$( (usefix "$R"; SLOTPICK_WAITER_ID="me #1|$$" SLOTPICK_WAITER_PID=$$ SLOTPICK_TAGHINT="me #1" SLOTPICK_HOLD_OK=1 bash "$R/slotpick.sh" b c 9 4 2>"$R/err") ); exprc=$?
SLOTPICK_WAITER_ID="me #1|$$" SLOTPICK_WAITER_PID=$$ SLOTPICK_TAGHINT="me #1" SLOTPICK_HOLD_OK=1 call b c 9 4
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$D/shadow.jsonl" ] && break; sleep 0.3; done; sleep 0.5
ok "P1 a shadowed ordered call: bash answers as without the shadow ($out, exit $rc); the shadow line says the list was handed over, same=true, and the engine's own list update gave the picker's result" '[ "$out" = "$exp" ] && [ $rc = "$exprc" ] && tail -n 1 "$D/shadow.jsonl" | grep -q "\"enq_handed\": true" && tail -n 1 "$D/shadow.jsonl" | grep -q "\"same\": true" && tail -n 1 "$D/shadow.jsonl" | grep -q "\"upsert_same\": true"'
ok "P1 no copy of the waiter list is left behind ($(ls "$D" | grep -c "v3p") files)" '! ls "$D" | grep -q "v3p"'
fresh p2; : > "$D/PICKER-ORDERED"; SLOTPICK_WAITER_ID="me #1|$$" SLOTPICK_WAITER_PID=$$ SLOTPICK_HOLD_OK=1 call b c 9 4
ok "P2 no shadow flag: the picker copies nothing (no v3pre or v3post file is ever written)" '! ls "$D" | grep -q "v3p" && [ ! -e "$D/shadow.jsonl" ]'
fresh p3; : > "$D/PICKER-ORDERED"; echo 0 > "$D/SCHED-V3-SHADOW"; SLOTPICK_WAITER_ID="me #1|$$" SLOTPICK_WAITER_PID=$$ SLOTPICK_HOLD_OK=1 call b c 9 4
ok "P3 a shadow flag with share 0 (no call is sampled): the picker copies nothing" '! ls "$D" | grep -q "v3p"'

echo "HANDOVER-TEST pass=$pass fail=$fail"; [ $fail = 0 ]
