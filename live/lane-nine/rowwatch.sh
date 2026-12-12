#!/bin/bash
# usage: rowwatch.sh <log stem>...   exits when any not-yet-seen row log has DETACHED-END; prints END lines. Seen list in rowwatch.seen
cd /var/tmp/lane-nine; touch rowwatch.seen
for i in $(seq 1 110); do
  out=$(printf 'for t in %s; do f=$(ls -t ~/review_lane/detached/${t}*.log 2>/dev/null|head -1); [ -n "$f" ] || continue; e=$(grep -a -m1 -o "DETACHED-END.*" "$f"); [ -n "$e" ] && echo "$(basename $f) $e"; done\n' "$*" | timeout 90 /var/tmp/lane-fleet/bh.sh worker_b run 'bash -s' 2>/dev/null | grep "DETACHED-END")
  new=$(echo "$out" | grep -v -x -F -f rowwatch.seen | grep .)
  if [ -n "$new" ]; then echo "$new" >> rowwatch.seen; echo "$new"; date -u +%H:%M:%SZ; exit 0; fi
  sleep 15
done; echo TIMEOUT
