#!/bin/bash
# redwatch.sh: every 10 min, list rows launched since 11:00Z today (placements.log) whose host log has ended with a non-zero step rc; print each NEW red once (read-only).
seen=/tmp/lane_six/redwatch.seen; touch $seen
for i in $(seq 1 11); do
  tags=$(awk '$1>="2026-12-10T11:00" && $2=="LAUNCHED"{print $3"-"$5}' /var/tmp/example-lane/rr/placements.log | sort -u | tr '\n' ' ')
  for h in worker_a worker_b; do
    timeout 120 bash /var/tmp/lane-fleet/bh.sh $h run "for t in $tags; do l=\$HOME/review_lane/detached/\$t.log; [ -f \$l ] && grep -q DETACHED-END \$l || continue; r=\$(grep -E '^== rc=[1-9]' \$l | sort -u | tr '\n' ' '); [ -n \"\$r\" ] && echo \"RED \$t \$r\"; done" 2>/dev/null
  done | while read -r line; do grep -qxF "$line" $seen || { echo "$line" >> $seen; echo "$(date -u +%TZ) $line"; }; done
  sleep 600
done
