#!/bin/bash
# wait-detached.sh <tag> [max_polls]: poll (read-only) every 30 s until DETACHED-END appears; print the last 12 lines.
tag=$1; n=${2:-60}
for i in $(seq 1 $n); do out=$(timeout 60 bash /var/tmp/example-lane/rr/poll-detached-b1.sh $tag 12 2>&1); echo "$out" | grep -q '^DETACHED-END' && { echo "$out"; exit 0; }; sleep 30; done
echo "TIMEOUT after $n polls"; echo "$out"; exit 75
