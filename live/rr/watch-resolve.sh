#!/bin/bash
# watch-resolve.sh <key>...: L6 2 Dec. Like watch-next2.sh but each key is a tag minus its slot suffix; it watches the newest
# launch record per key, and when the row that fired was only MOVED by the slot mover (NOT-RUN cancelled-while-queued
# reason=moved-by-slot-mover), it re-resolves and keeps waiting. Exits on the first real result (prints FIRED <tag>).
cd /var/tmp/example-lane/rr || exit 2
while :; do
  W=$(python3 /var/tmp/example-lane/rr/l6-latest.py "$@"); [ -n "$W" ] || { echo "NOTHING-LEFT"; exit 0; }
  bash watch-next2.sh seen-tlfix $W >/dev/null 2>&1
  t=$(tail -n 1 seen-tlfix)
  if timeout 60 bash poll-detached.sh "$t" 40 2>/dev/null | grep -q 'reason=moved-by-slot-mover'; then echo "MOVED $t (following)"; continue; fi
  echo "FIRED $t"; exit 0
done
