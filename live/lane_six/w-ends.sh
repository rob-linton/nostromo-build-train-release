#!/bin/bash
# w-ends.sh <seenfile> <tag>...: exit 0 on the first tag whose host log has DETACHED-END and is not in seenfile; also exits on new placements in $OUTS.
S=$1; shift; touch $S; I1=" 1c 1d d b e z g p x r 1e j a i c k f s q h 1b y "
OUTS="/tmp/lane_six/placer-r37-15914t.out /tmp/lane_six/placer-r37-15918f.out /tmp/lane_six/postcut-rows-555.out /tmp/lane_six/postcut-rows-556.out"
c() { cat $OUTS 2>/dev/null | grep -c -E '^#|SKIP|END'; }; n0=$(c)
for i in $(seq 1 200); do
  for t in "$@"; do grep -qx "$t" $S && continue; sl=$(python3 -c "import json;print(json.load(open('/var/tmp/example-lane/rr/launch/$t.json'))['slot'])" 2>/dev/null) || continue
    case "$I1" in *" $sl "*) h=worker_a;; *) h=worker_b;; esac
    o=$(timeout 40 bash /var/tmp/lane-fleet/bh.sh $h run "grep -E '^== rc=|DETACHED-END|SAMPLECI-CONSOLE-ARTIFACT' ~/review_lane/detached/$t.log 2>/dev/null | cut -c1-220" </dev/null 2>/dev/null)
    echo "$o" | grep -q DETACHED-END && { echo "$t" >> $S; echo "END $t host=$h $(date -u +%TZ)"; echo "$o"; exit 0; }
  done
  n=$(c); [ "$n" -gt "$n0" ] && { echo "PLACED $(date -u +%TZ)"; for f in $OUTS; do grep -H -E '^#|SKIP|END' $f | tail -n 3 | cut -c1-200; done; exit 0; }
  sleep 30
done; echo QUIET
