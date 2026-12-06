#!/bin/bash
# i3-drain-watch.sh: wait until no unfinished row is alive on worker_c, or the 03:30Z cap; print the remaining rows.
cap=$(date -u -d '2026-12-02T03:30:00Z' +%s)
while :; do
  r=$(bash /var/tmp/lane-fleet/bh.sh worker_c run 'for f in ~/nostromo-*/detached/*.log; do t=$(basename $f .log); grep -q "DETACHED-END" $f && continue; [ "$(pgrep -fc -- "$t")" -gt 0 ] && echo $t; done' 2>/dev/null)
  n=$(printf '%s\n' "$r" | grep -c .)
  [ "$n" = 0 ] && { echo "DRAINED $(date -u +%TZ)"; exit 0; }
  [ "$(date +%s)" -ge "$cap" ] && { echo "CAP-REACHED $(date -u +%TZ) $n left:"; echo "$r"; exit 3; }
  echo "$(date -u +%TZ) $n running" > /var/tmp/lane-nine/i3-drain.status; sleep 120
done
