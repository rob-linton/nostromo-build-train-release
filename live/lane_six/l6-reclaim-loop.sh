#!/usr/bin/env bash
# L6 8 Dec ~10:0xZ (XO, observer direction 21:04:16 AEDT): option 1 kept up on worker_a AND worker_b.
# Every 120 s, per host: ~/l6-reclaim-idle.sh in auto + delete mode (idle by the lock twice AND by /proc; only
# remote-target-l6; targets >= MIN_G GB). Log: /tmp/lane_six/l6-reclaim-loop.log. A free figure under 900 GB writes an ALERT
# line (the XO and the observer are told at once by L6, who reads this log every turn).
set -u
LOG=/tmp/lane_six/l6-reclaim-loop.log
while :; do
  for h in worker_a worker_b; do
    out=$(timeout 620 bash /var/tmp/lane-fleet/bh.sh $h run 'MODE=delete MIN_G=40 timeout 600 bash ~/l6-reclaim-idle.sh' 2>&1 </dev/null | grep -v 'Permission denied')
    echo "$out" | sed "s/^/$(date -u +%TZ) $h: /" | grep -E 'auto:|MOVED|SKIP|deleted|DONE|DRY END|START' >> "$LOG"
    fr=$(echo "$out" | grep -oE 'free/pct:[0-9]+G' | tail -n 1 | grep -oE '[0-9]+')
    echo "$(date -u +%TZ) PASS $h free=${fr:-unread}G" >> "$LOG"
    [ -n "$fr" ] && [ "$fr" -lt 900 ] && echo "$(date -u +%TZ) ALERT $h free=${fr}G under 900G" >> "$LOG"
  done
  sleep 120
done
