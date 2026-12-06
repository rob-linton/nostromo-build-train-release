#!/bin/bash
# load-sampler.sh <host> <tag> <out>: L9 (XO 2 Dec: record the machine's load beside a proof run). Every 60 s append
# "<utc> <host> <loadavg 1/5/15> <runq> <row state>" until the row's log has DETACHED-END (cap 4 h).
H=$1 T=$2 O=$3
for i in $(seq 1 240); do
  l=$(bash /var/tmp/lane-fleet/bh.sh $H run "echo \$(cut -d' ' -f1-4 /proc/loadavg) \$(grep -c '^== rc=' ~/review_lane/detached/$T.log 2>/dev/null) \$(grep -c '^DETACHED-END' ~/review_lane/detached/$T.log 2>/dev/null)" 2>/dev/null)
  echo "$(date -u +%TZ) $H $l" >> $O
  set -- $l; [ "${6:-0}" -ge 1 ] 2>/dev/null && break
  sleep 60
done
