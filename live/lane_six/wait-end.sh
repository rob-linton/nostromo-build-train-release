#!/bin/bash
# wait-end.sh <stem> : wait until the stem's row is LAUNCHED, then until its host log has DETACHED-END; print host+tag+end lines.
st=$1; P=/var/tmp/example-lane/rr/placements.log
for i in $(seq 1 700); do
  l=$(grep -hE "LAUNCHED $st[- ]" $P | tail -n 1)
  if [ -n "$l" ]; then
    tag=$(echo "$l" | awk '{print $3}'); ip=$(echo "$l" | awk '{print $4}'); sl=$(echo "$l" | awk '{print $5}')
    case $ip in 198.51.100.66) h=worker_a;; 198.51.100.15) h=worker_b;; *) h=?;; esac
    e=$(/var/tmp/lane-fleet/bh.sh $h run "grep -a DETACHED-END ~/review_lane/detached/$tag-$sl.log 2>/dev/null | tail -n 1" 2>/dev/null | grep DETACHED-END)
    [ -n "$e" ] && { echo "ENDED $st host=$h log=$tag-$sl $e"; exit 0; }
  fi
  sleep 60
done
echo "TIMEOUT $st"
