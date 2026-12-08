#!/bin/bash
# run-parity.sh: the five oracle suites against (1) the bash reference (the union0 picker), (2) the engine behind its
# shim, (3) the bash picker with handover.diff applied and NO flag file (it must be the reference, unchanged), and a
# table of PASS/FAIL counts per suite for each. Exit 0 only when every column passes and the counts agree.
#   REF=<bash picker>   default /var/tmp/lane_six/stage-union0/slotpick.sh.new
#   RR=<suite dir>      default /var/tmp/example-lane/rr (the suites and slotdefault.sh are read from there, never written)
#   PARITY_SERIAL=1     run the three columns one after another (default: side by side, about 6 minutes)
# Everything runs in temp dirs (the suites make their own with mktemp); the suites point every picker path at them.
# Two things a reader must know:
#  - test-slotpick-avoidd.sh is a SOURCE-TEXT test: it cuts the avoid block's bash lines out of the file named by
#    SLOTPICK_FILE (default: the LIVE picker, whatever $1 says) and runs them with a fake host_of. It cannot test a
#    replacement: on the shim it says "block not found". For the engine the same seven cases run through the real
#    interface (avoidd-engine.sh), and that suite is also run on the bash reference so the two can be compared.
#  - arm 15 of the two ordered suites tests the wall clock: it expects the head's start between 0 and 6 s after
#    "topen" = the last start + 121 s, but the gap opens at + 120 s. A picker that reads the clock in the second the gap
#    opens picks then, and is failed with "picks -1 s". The bash picker, about half a second a call, is usually past that
#    second; the engine usually is not (README, "The oracle"; arm15.sh; gap-boundary.sh shows both pickers make the same
#    decision at + 119 s and + 120 s with the clock pinned). So: a suite whose ONLY failure is arm 15 with exactly
#    "picks -1 s" is starred, the arm is run alone at four phases of a second for the record, and gap-boundary.sh must pass.
# Exit: 0 = every cell clean and the counts agree; 3 = clean but for starred arm-15 cells; 1 = any other failure or difference.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); REF=${REF:-/var/tmp/lane_six/stage-union0/slotpick.sh.new}; RR=${RR:-/var/tmp/example-lane/rr}
U0=${U0:-/var/tmp/lane_six/stage-union0/test-slotpick-union0.sh}; W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
mkdir -p "$W/ref" "$W/eng" "$W/pat"; cp "$RR/slotdefault.sh" "$W/ref/"; cp "$RR/slotdefault.sh" "$W/eng/"; cp "$RR/slotdefault.sh" "$W/pat/"
# the engine copy of the shim must run THIS checkout's engine, not the installed one (8 Dec 2026: it never said so)
: "${SCHED_V3_ENGINE:=$HERE/../pick.py}"; export SCHED_V3_ENGINE
cp "$REF" "$W/ref/slotpick.sh"; cp "$HERE/../slotpick.sh" "$W/eng/slotpick.sh"
patch -s -o "$W/pat/slotpick.sh" "$REF" "$HERE/../handover.diff" || { echo "run-parity: handover.diff does not apply to $REF"; exit 2; }
SUITES="test-slotpick ordered ordered2 avoidd union0 avoidd-engine"
one() { local col=$1 s=$2 d=$W/$1 log=$W/$1.$2.log
  case $s in
    test-slotpick) bash "$RR/test-slotpick.sh" "$d";;
    ordered)       bash "$RR/test-slotpick-ordered.sh" "$d/slotpick.sh";;
    ordered2)      bash "$RR/test-slotpick-ordered2.sh" "$d/slotpick.sh";;
    avoidd)        SLOTPICK_FILE="$d/slotpick.sh" bash "$RR/test-slotpick-avoidd.sh";;
    union0)        bash "$U0" "$d/slotpick.sh";;
    avoidd-engine) bash "$HERE/avoidd-engine.sh" "$d";;
  esac > "$log" 2>&1; echo $? > "$W/$col.$s.rc"; }
arm15() { local c=$1 s=$2 f ph r; case $s in ordered) f=$RR/test-slotpick-ordered.sh;; *) f=$RR/test-slotpick-ordered2.sh;; esac
  for ph in 0 300 600 900; do r=$(bash "$HERE/arm15.sh" "$f" "$W/$c/slotpick.sh" $ph 2>&1 | grep -E '^(PASS|FAIL) 15' | sed -E 's/^(PASS|FAIL) 15 .*then picks (-?[0-9]+) s after.*/\1 (\2 s)/')
    printf '%s ms: %s; ' $ph "${r:-no result}"; done > "$W/$c.$s.arm15"; }
col() { local c=$1 s; for s in $SUITES; do one "$c" "$s"
    [ "$(grep -c '^FAIL' "$W/$c.$s.log")" = 1 ] && grep -qE '^FAIL 15 .*picks -1 s after PACE opens' "$W/$c.$s.log" && arm15 "$c" "$s"; done; }
if [ "${PARITY_SERIAL:-0}" = 1 ]; then col ref; col eng; col pat; else col ref & col eng & col pat & wait; fi
bash "$HERE/gap-boundary.sh" "$REF" > "$W/gap.log" 2>&1; gaprc=$?
bad=0; star=0; printf '%-15s | %-22s | %-22s | %-22s\n' "suite" "bash reference" "engine (shim)" "bash + handover, no flag"
for s in $SUITES; do line=$(printf '%-15s' "$s")
  for c in ref eng pat; do p=$(grep -c '^PASS' "$W/$c.$s.log"); f=$(grep -c '^FAIL' "$W/$c.$s.log"); rc=$(cat "$W/$c.$s.rc"); note=
    cell="$p pass, $f fail"
    if [ -e "$W/$c.$s.arm15" ]; then cell="$cell *"; p=$((p + 1)); f=$((f - 1)); rc=0; star=1; NOTES="${NOTES:-}  * $c $s: the one failure is arm 15, \"picks -1 s\": the start came in the second the gap opened. Arm 15 alone, by the part of a second it started on: $(cat "$W/$c.$s.arm15")"$'\n'; fi
    if [ "$c" = eng ] && [ "$s" = avoidd ]; then cell="n/a: source-text test"; else { [ "$f" = 0 ] && [ "$rc" = 0 ] && [ "$p" -gt 0 ]; } || bad=1; fi
    eval "n_$c=\$p"; line="$line | $(printf '%-22s' "$cell")"; done
  echo "$line"; [ "$s" = avoidd ] || { [ "$n_ref" = "$n_eng" ] && [ "$n_ref" = "$n_pat" ]; } || { echo "  ^ the PASS counts differ"; bad=1; }
done
printf '%s' "${NOTES:-}"; echo; for c in ref eng pat; do for s in $SUITES; do printf '%s %-14s %s\n' "$c" "$s" "$(tail -n 1 "$W/$c.$s.log" | cut -c1-110)"; done; done
grep -H '^FAIL' "$W"/*.log 2>/dev/null | grep -v 'FAIL block not found' | sed "s|^$W/||" | cut -c1-400
tail -n 1 "$W/gap.log"; [ $gaprc = 0 ] || bad=1
if [ $bad != 0 ]; then echo "RUN-PARITY FAIL"; exit 1; fi
if [ $star = 1 ]; then echo "RUN-PARITY ARM15-ONLY: every arm agrees except the starred arm-15 cells (the suite's one-second expectation; the decision is shown equal by gap-boundary.sh)"; exit 3; fi
echo "RUN-PARITY PASS"; exit 0
