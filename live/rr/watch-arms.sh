#!/bin/bash
# L6 2 Dec: watch-arms.sh <seen-file> <PR:head40>...: exit as soon as ANY listed arm has finished AT THAT HEAD (run-<PR>-par.log has
# "ARM <PR> head=<h8>" and ARM-DONE, and its res json exists) and is not yet in <seen-file>; print its grade and append it. 
# An arm that died at push ("<PR> ARM-NOT-RUN push-fail head=<h12>") fires as ARM-NOT-RUN. Re-arm after each fire. 20 s polls, 115-min cap (exit 5).
SEEN=$1; shift; HA=/var/tmp/example-lane/arm_worker; touch $SEEN; end=$(( $(date +%s) + 6900 ))
while [ $(date +%s) -lt $end ]; do
  for x in "$@"; do p=${x%%:*}; h=${x#*:}; k="$p:${h:0:8}"; grep -qx "$k" $SEEN && continue
    L=$HA/run-$p-par.log; [ -f $L ] || continue
    # L6 3 Dec (XO GO, L9 #158): an arm that died at push is NOT-RUN: fire at once (relaunch), never wait for a result.
    nr=$(grep -m1 -E "^$p ARM-NOT-RUN push-fail head=${h:0:12}" $L)
    if [ -n "$nr" ]; then echo "$k" >> $SEEN; echo "== ARM-NOT-RUN #$p ${h:0:8} (push-fail): relaunch"; echo "$nr" | cut -c1-300; echo "LEFT=$(( $# - $(grep -c . $SEEN) ))"; exit 0; fi
    grep -q "ARM $p head=${h:0:8}" $L || continue; grep -q 'ARM-DONE' $L || continue
    host=$(grep -m1 -oE "ARM $p head=[0-9a-f]{8} base=[0-9a-f]+ host=worker-[12]" $L | grep -oE '[12]$')
    J=$HA/l6-$p-res-interim$host-par.json; [ -s $J ] || continue
    echo "$k" >> $SEEN; echo "== ARM-FINISHED #$p ${h:0:8} interim$host"; grep -E "SUMMARY" $L | tail -n 1
    python3 /var/tmp/example-lane/rr/grade-arm.py $HA/l6-15029-res-worker_b.json $J 2>&1 | grep -vE '^\s*$' | tail -n 12
    echo "LEFT=$(( $# - $(grep -c . $SEEN) ))"; exit 0
  done; sleep 20; done; echo WATCH-ARMS-CAP; exit 5
