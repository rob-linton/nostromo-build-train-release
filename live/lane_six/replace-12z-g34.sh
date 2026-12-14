#!/bin/bash
# replace-12z-g34.sh [GO] (L6 15 Dec, observer ruling (a) for the Captain): re-place the 30 deferred 12Z G34 gate rows
# (/tmp/lane_six/sched-cancel-1414.txt: <gpick-pid> <loop-pid> <stem>-<sha8>) at the SAME stem and sha, through the fire's own
# g34_gpick (gates34-sched.sh), each in its own background item: same pick loop, same ledger word at its end. Gate per stem from
# the ledger's QUEUED line; db flag g34_isdb; tokens g34_tokens at the sha. Without GO: prints what it would place.
cd /var/tmp/example-lane/rr || exit 2
. /var/tmp/example-lane/rr/lintcut/gates34-sched.sh
LED=/var/tmp/example-lane/rr/lintcut/state/g34-gates.log; n=0
declare -A FULL=([e862d793]=64bb626499dfbf83b376a82cac5c86af2681ea4c [6ebdf0ce]=fd82d6ac1030103886638f625ebbeb58b3b276bd)
while read -r _ _ t; do st=${t%-*}; s8=${t##*-}; sha=${FULL[$s8]}; [ -n "$sha" ] || { echo "NO-SHA $t"; continue; }
  w=$(awk -F'\t' -v k="$t" '$3 == k {w = $4; g = $5} END {print w, g}' $LED); g=${w#* }; w=${w%% *}
  [ "$w" = QUEUED ] || { echo "SKIP $t ledger=$w (not QUEUED)"; continue; }
  if g34_isdb "$g"; then db=1; else db=0; fi; tok=$(g34_tokens "$sha" "$g" 2>/dev/null)
  [ -n "$tok" ] || { echo "NOTOK $t $g"; continue; }
  echo "PLACE $st $s8 db=$db gate=$g tok=${tok:0:80}"; n=$((n+1))
  [ "${1:-}" = GO ] && { g34_gpick "$st" "$sha" "$db" "$tok" "12Z re-place after DEFER (observer ruling a); gate $g" > /tmp/lane_six/replace-12z-$st-$s8.out 2>&1 </dev/null & sleep 1; }
done < /tmp/lane_six/sched-cancel-1414.txt
echo "COUNT $n ${1:-DRY}"; [ "${1:-}" = GO ] && { echo "$(date -u +%FT%TZ) L6 12Z DEFER re-place: $n G34 rows re-queued at same stems/shas via g34_gpick (systemd unit l6-replace12z)" >> /var/tmp/example-lane/rr/CHANGES; wait; }
