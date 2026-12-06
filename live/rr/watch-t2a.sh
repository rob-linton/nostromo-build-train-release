#!/bin/bash
# watch-t2a.sh <tag>: poll the train2 shadow run log on ec2-buildnode_a (own root review_lane-t2) every 120 s; exit on DETACHED-END.
T=$1
for i in $(seq 1 100); do
  o=$(bash /var/tmp/example-lane/rr/ec2-ro.sh "grep -E 'DETACHED-END|REMOTE-RUN START|TRAIN2|NO.DATA|ERROR' /home/builduser/review_lane-t2/detached/$T.log 2>/dev/null | tail -n 8" 2>/dev/null)
  if echo "$o" | grep -q 'DETACHED-END'; then echo "$(date -u +%TZ) END"; echo "$o"; exit 0; fi
  [ $((i % 10)) -eq 1 ] && echo "$(date -u +%TZ) running: $(echo "$o" | tail -n 1 | cut -c1-160)"
  sleep 120
done; echo DEADLINE; exit 5
