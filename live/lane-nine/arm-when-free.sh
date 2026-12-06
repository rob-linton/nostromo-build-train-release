#!/bin/bash
# arm-when-free.sh <PR> <head40>: launch arm-l9.sh on the lower-load interim only once its 5-min load is under rr/LOAD-HOLD
# (L9 2 Dec: the XO load hold says no row starts on a host over the hold; arm-l9.sh itself does not check). 60 s re-check, 4 h cap.
P=${1:?pr}; H=${2:?head40}; RR=/var/tmp/example-lane/rr
# L9 2 Dec 15:0xZ (my stampede: 6 waiters launched in 10 s on one load read): ONE launcher at a time (flock), and after a launch
# the next waits ARM_GAP_S (300 s) and reads the load again, so each arm's load shows before the next starts.
exec 8>/var/tmp/lane-nine/.arm-when-free.lock; flock 8
for i in $(seq 1 240); do
  LH=$(awk 'NF && $1 !~ /^#/ {print $1; exit}' "$RR/LOAD-HOLD" 2>/dev/null); [[ "${LH:-}" =~ ^[0-9]+(\.[0-9]+)?$ ]] || LH=90
  # L9 2 Dec (XO release-proof window): a host in rr/SLOTPICK-AVOID (pick-pause.sh on) is never picked for an arm.
  best=$(for h in worker_a worker_b; do grep -qx "$h" "$RR/SLOTPICK-AVOID" 2>/dev/null && continue; l=$(bash /var/tmp/lane-fleet/bh.sh $h run 'cut -d" " -f2 /proc/loadavg' 2>/dev/null); [[ "$l" =~ ^[0-9.]+$ ]] && echo "$h $l"; done | sort -k2 -n | head -n 1)
  h=${best%% *}; l=${best##* }
  if [ -n "$h" ] && awk -v l="$l" -v m="$LH" 'BEGIN {exit !(l < m)}'; then
    echo "$(date -u +%TZ) arm #$P ${H:0:8} on $h load5 $l < hold $LH after $((i - 1)) min"; bash /var/tmp/lane-nine/arm-l9.sh "$h" "$P" "$H" 2>&1 | tail -n 1; sleep "${ARM_GAP_S:-300}"; exit 0; fi
  sleep 60
done
echo "$(date -u +%TZ) arm #$P ${H:0:8} HELD-NOT-LAUNCHED after 4 h"; exit 4
