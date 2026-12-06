#!/bin/bash
# arm15.sh <ordered suite file> <slotpick file> [phase_ms]: arm 15 (HEAD-FASTPOLL) of rr/test-slotpick-ordered.sh or
# -ordered2.sh ALONE, started on a chosen part of a second (default 0 = right after a second boundary).
# Why this exists: the arm seeds a start 114 s ago, computes topen = that start + 121 s and requires the head to pick
# between 0 and 6 s after topen. The picker's gap opens at start + 120 s (slotpick.sh, PACE: `[ "$t" -gt $((now - hg)) ]`),
# one second before topen. The launcher polls every 5 s, so its second poll comes about 5 s plus two picker calls after the
# seed. A picker that needs about half a second a call (the bash one) is usually past the boundary by then and passes with
# 0; a faster one reads the clock in the second the gap opens, picks, and is failed with "picks -1 s". Started right after
# a second boundary the fast picker's second poll is still inside the gap, it picks at the third poll (4 s) and passes,
# and the slow one can fail instead. The arm tests the wall clock, not a decision.
# The copy is the suite's own lines (its setup, then its arm-15 block) with ONE line added: the wait for the phase.
# It runs in the suite's own temp dir (mktemp under /tmp), nothing live is written.
set -u; SUITE=$1; SP=$2; PH=${3:-0}; W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
awk -v ph="$PH" '/^# 1 class order/ {setup = 0} NR == 1 {setup = 1} /^# 15 HEAD-FASTPOLL/ {arm = 1}
  arm && /^reset; export SLOTPICK_HOST_GAP_S=120; now=/ {print "while f=$(( 10#$(date +%N) / 1000000 )); [ $f -lt " ph " ] || [ $f -gt " ph + 40 " ]; do sleep 0.005; done"}
  setup || arm {print} arm && /^ok 15 / {exit}' "$SUITE" > "$W/arm15.sh"
echo 'echo "RESULT $pass passed, $fail failed"; [ $fail = 0 ]' >> "$W/arm15.sh"
grep -q '^ok 15 ' "$W/arm15.sh" && grep -q '^while f=' "$W/arm15.sh" || { echo "arm15.sh: could not cut arm 15 out of $SUITE"; exit 2; }
bash "$W/arm15.sh" "$SP" 2>&1 | grep -E '^(PASS|FAIL) 15|^RESULT' | cut -c1-200; exit "${PIPESTATUS[0]}"
