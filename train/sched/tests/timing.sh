#!/bin/bash
# timing.sh [bash-picker-file] [n]: wall time per call of the bash picker and of the engine (through its shim) on the
# stub fixture (4 slots on 2 stub hosts, a 40-line ledger, pacing off so every call picks). Prints the median of n (50).
# Everything lives in a temp dir; nothing live is read or written.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); REF=${1:-/var/tmp/lane_six/stage-union0/slotpick.sh.new}; N=${2:-50}
. "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
for side in bash v3; do
  D=$T/$side; mkfix "$D"; mk "$D" worker_a b none; mk "$D" worker_a c 1; mk "$D" worker_b 9 none; mk "$D" worker_b 4 1
  [ $side = bash ] && cp "$REF" "$D/slotpick.sh" || cp "$HERE/../slotpick.sh" "$D/slotpick.sh"
  now=$(date +%s); for k in $(seq 1 40); do echo "b $((now - 400 - k))"; done > "$D/ledger"
  export SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0 SLOTPICK_TAGHINT="queue-X-coversplit.sh 15563 cover15563" SCHED_V3_DECISION_LOG=off
  for mode in flat ordered; do
    [ $mode = ordered ] && { touch "$D/PICKER-ORDERED"; printf '15563\n' > "$D/class-release.txt"; }
    ts=(); for i in $(seq 1 "$N"); do t0=$(date +%s%N); out=$(bash "$D/slotpick.sh" b c 9 4 2>/dev/null); rc=$?; t1=$(date +%s%N)
      [ $rc = 0 ] && [ -n "$out" ] || { echo "timing: unexpected answer '$out' rc=$rc ($side $mode)"; exit 1; }; ts+=($(( (t1 - t0) / 1000 ))); done
    med=$(printf '%s\n' "${ts[@]}" | sort -n | sed -n "$(( (N + 1) / 2 ))p")
    printf 'TIMING %-5s %-8s median of %d calls: %d.%03d ms\n' $side $mode "$N" $((med / 1000)) $((med % 1000))
  done
done
