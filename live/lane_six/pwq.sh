#!/bin/bash
# pwq.sh <seconds>: like pw.sh over pw.set2, waits until a RED or an END or a landing; greens only counted. L6 27 Dec
cd /tmp/lane_six; e=$(( $(date +%s)+$1 )); g=0; m0=$(tail -1 /var/tmp/example-lane/rr/automerge.log)
while :; do o=$(bash pw.sh 20 $(cat pw.set2) 2>/dev/null); g=$((g+$(grep -c "== rc=0 T:" <<<"$o"))); r=$(grep -E "== rc=[1-9]|DETACHED-END" <<<"$o"); a=$(tail -4 /var/tmp/example-lane/rr/automerge.log | grep AUTOMERGED | tail -1)
 [ -n "$r" ] && { echo "$r" | cut -c1-130; break; }; [ "$a" != "$(cat pwq.last 2>/dev/null)" ] && [ -n "$a" ] && { echo "$a" > pwq.last; echo "$a" | cut -c1-100; break; }; [ $(date +%s) -ge $e ] && { echo QUIET; break; }; done; echo "greens=$g $(date +%H:%M:%S)"
