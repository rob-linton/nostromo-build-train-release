#!/bin/bash
# tlcap-guard.sh (L6 9 Dec, XO 17:16Z): while rr/TL-CAP is 8, read load5 on worker_a and worker_b every 60 s; at the first
# reading >= 80 on either host, set TL-CAP back to 6 (no minute needed) and exit. Exits when TL-CAP is no longer 8. Log: /tmp/lane_six/tlcap-guard.log
set -u; RR=/var/tmp/example-lane/rr; LOG=/tmp/lane_six/tlcap-guard.log
cap() { awk 'NF && $1 !~ /^#/ {print $1; exit}' "$RR/TL-CAP" 2>/dev/null; }
while :; do
  c=$(cap); [ "$c" = 8 ] || { echo "$(date -u +%TZ) TL-CAP is ${c:-?}, not 8: guard exits" >> "$LOG"; exit 0; }
  for h in worker_a worker_b; do
    l=$(timeout 40 bash /var/tmp/lane-fleet/bh.sh $h run 'cut -d" " -f2 /proc/loadavg' 2>/dev/null | tail -n 1 | tr -dc '0-9.')
    echo "$(date -u +%TZ) $h load5=${l:-unread}" >> "$LOG"
    if [ -n "$l" ] && awk -v x="$l" 'BEGIN{exit !(x >= 80)}'; then
      echo "$(date -u +%TZ) BACK-OFF $h load5=$l >= 80" >> "$LOG"
      bash /tmp/lane_six/tlcap-set.sh 6 "back-off: $h load5=$l >= 80 (XO 17:16Z terms, no minute)" >> "$LOG" 2>&1; exit 0
    fi
  done
  sleep 60
done
