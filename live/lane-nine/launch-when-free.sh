#!/bin/bash
# launch-when-free.sh <tagstem> <sha40> "T:label|cmd"...: queue-T-l9 row that waits out a slotpick LOAD-HOLD (L9 2 Dec, XO
# load hold: a row never STARTS on a host over the hold). Re-picks every 60 s up to 4 h, then gives up (HELD-NOT-LAUNCHED).
# Run detached: nohup bash launch-when-free.sh ... >> /var/tmp/lane-nine/lwf.log 2>&1 &
TS=${1:?tagstem}; H=${2:?sha40}; shift 2; RR=/var/tmp/example-lane/rr
for i in $(seq 1 240); do
  S=$(cd "$RR" && SLOTPICK_HOLD_OK=1 bash slotpick.sh 2>/dev/null | tail -n 1)
  if [[ "$S" =~ ^[0-9a-z]{1,2}$ ]]; then
    echo "$(date -u +%TZ) $TS ${H:0:8} slot=$S after $((i - 1)) hold minute(s)"
    (cd "$RR" && bash queue-T-l9.sh "$TS" "$H" "$S" "$@" 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR')
    exit 0
  fi
  sleep 60
done
echo "$(date -u +%TZ) $TS ${H:0:8} HELD-NOT-LAUNCHED after 4 h"; exit 4
