#!/bin/bash
# L9 14 Dec: fire (exit 0) on the first NEW 'TC-VERDICT RED' in tipcheck/logs after start, so TC-*-RED is relayed the same tick.
D=/var/tmp/lane-nine/tipcheck/logs; seen=$(mktemp); grep -aH 'TC-VERDICT' $D/*.log 2>/dev/null | sort > $seen
while sleep 20; do
  new=$(grep -aH 'TC-VERDICT' $D/*.log 2>/dev/null | sort | comm -13 $seen -)
  [ -n "$new" ] && { echo "$new" | cut -c1-260; if echo "$new" | grep -q 'TC-VERDICT RED'; then rm -f $seen; exit 0; fi; grep -aH 'TC-VERDICT' $D/*.log | sort > $seen; }
done
