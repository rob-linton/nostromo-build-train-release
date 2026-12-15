#!/bin/bash
# LOAD-HOLD 64 window watch (observer 07:13 AEDT + optimiser YES 20:13Z): LH64-TRIP at once if cpu some avg60 > 10 or load5 > 75 (one reading);
# CRALL-END when crall-0fbaadcd-u.log has DETACHED-END (then LOAD-HOLD back to 56). One line per event.
err=0
while true; do
  o=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh worker_b run 'cut -d" " -f2 /proc/loadavg; grep some /proc/pressure/cpu; c=$(grep -c DETACHED-END ~/review_lane/detached/crall-0fbaadcd-u.log 2>/dev/null); echo ${c:-0}' < /dev/null 2>/dev/null | tail -n 3)
  l5=$(sed -n 1p <<< "$o"); a60=$(sed -n 2p <<< "$o" | grep -oE 'avg60=[0-9.]+' | cut -d= -f2); ce=$(sed -n 3p <<< "$o")
  if [ -z "$l5" ] || [ -z "$a60" ]; then err=$((err+1)); [ $err -ge 3 ] && { echo "LH64-WATCH READ-FAIL x3 $(date -u +%TZ)"; err=0; }; sleep 60; continue; fi
  err=0
  awk -v l="$l5" -v a="$a60" 'BEGIN{exit !(l>75 || a>10)}' && { echo "LH64-TRIP $(date -u +%TZ) load5=$l5 avg60=$a60"; exit 0; }
  [ "${ce:-0}" -ge 1 ] 2>/dev/null && { echo "CRALL-END $(date -u +%TZ) load5=$l5 avg60=$a60"; exit 0; }
  sleep 60
done
