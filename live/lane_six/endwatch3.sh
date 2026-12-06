#!/bin/bash
# endwatch3.sh (2xx launchers + rawrow int lines) <seen-file>: every 150 s, collect launched tags from postcut-rows-{73..101}*.out, grade them with rowres.sh,
# and exit when a tag ends that is not in <seen-file> (or an arm unit of the chain stops). Read-only on the hosts. Max ~110 min.
set -u; cd /tmp/lane_six; S=$1; touch "$S"
arms() { echo "fsdone=$(cat /tmp/lane_six/arm-*.out 2>/dev/null | grep -c '^FS-DONE')"; }   # any arm that finishes (was a fixed unit list)
M0=$(grep -c AUTOMERGED /var/tmp/example-lane/rr/automerge.log); A0=$(arms); echo "$(date -u +%TZ) ENDWATCH START arms: $A0"
for i in $(seq 1 44); do
  T=$(cat postcut-rows-7[3-9]*.out postcut-rows-8*.out postcut-rows-9*.out postcut-rows-1[0-9][0-9]*.out postcut-rows-2[0-9][0-9]*.out 2>/dev/null | grep -aE '^(#[0-9]+|int) [A-Za-z0-9-]+ :: [^ ]+ DETACHED-LAUNCH rc=0' | awk '{print $2}' | sort -u)
  T=$(for t in $T; do grep -qxF "$t" "$S" || echo "$t"; done)
  if [ -n "$T" ]; then
    r=$(timeout 220 bash rowres.sh $T 2>&1)
    new=$(echo "$r" | grep -E ' DETACHED-END rc=-?[0-9]+ utc=' | while IFS= read -r l; do t=${l%% |*}; grep -qxF "$t" "$S" || echo "$l"; done)
    if [ -n "$new" ]; then echo "$(date -u +%TZ) ENDWATCH NEW-END:"; echo "$new" | cut -c1-400; echo "$new" | sed 's/ |.*//' >> "$S"; exit 0; fi
  fi
  A=$(arms); [ "$A" != "$A0" ] && { echo "$(date -u +%TZ) ENDWATCH ARM-CHANGE: $A0 -> $A"; exit 0; }
  M=$(grep -c AUTOMERGED /var/tmp/example-lane/rr/automerge.log); [ "$M" != "$M0" ] && { echo "$(date -u +%TZ) ENDWATCH MERGE:"; grep -a AUTOMERGED /var/tmp/example-lane/rr/automerge.log | tail -n $((M-M0)) | cut -c1-200; exit 0; }
  sleep 150
done
echo "$(date -u +%TZ) ENDWATCH TIMEOUT (no new end)"
