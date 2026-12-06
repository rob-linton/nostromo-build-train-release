#!/bin/bash
# endwatch.sh <seen-file>: every 150 s, collect launched tags from postcut-rows-{73..101}*.out, grade them with rowres.sh,
# and exit when a tag ends that is not in <seen-file> (or an arm unit of the chain stops). Read-only on the hosts. Max ~110 min.
set -u; cd /tmp/lane_six; S=$1; touch "$S"
arms() { for a in 15782 15758b 15791 15403c; do echo "$a=$(systemctl --user is-active l6-arm-$a)"; done | tr '\n' ' '; }
A0=$(arms); echo "$(date -u +%TZ) ENDWATCH START arms: $A0"
for i in $(seq 1 44); do
  T=$(cat postcut-rows-7[3-9]*.out postcut-rows-8*.out postcut-rows-9*.out postcut-rows-10[01].out 2>/dev/null | grep -aE '^#[0-9]+ [A-Za-z0-9-]+ :: [^ ]+ DETACHED-LAUNCH rc=0' | awk '{print $2}' | sort -u)
  T=$(for t in $T; do grep -qxF "$t" "$S" || echo "$t"; done)
  if [ -n "$T" ]; then
    r=$(timeout 220 bash rowres.sh $T 2>&1)
    new=$(echo "$r" | grep 'DETACHED-END' | while IFS= read -r l; do t=${l%% |*}; grep -qxF "$t" "$S" || echo "$l"; done)
    if [ -n "$new" ]; then echo "$(date -u +%TZ) ENDWATCH NEW-END:"; echo "$new" | cut -c1-400; echo "$new" | sed 's/ |.*//' >> "$S"; exit 0; fi
  fi
  A=$(arms); [ "$A" != "$A0" ] && { echo "$(date -u +%TZ) ENDWATCH ARM-CHANGE: $A0 -> $A"; exit 0; }
  sleep 150
done
echo "$(date -u +%TZ) ENDWATCH TIMEOUT (no new end)"
