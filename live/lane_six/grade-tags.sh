#!/usr/bin/env bash
# grade-tags.sh <full-tag>...: for each LAUNCHED tag, print END state, step verdict lines (before any "-- tail" repeats are deduped), FAILED count.
P=/var/tmp/example-lane/rr/placements.log
for t in "$@"; do
  l=$(grep -a " LAUNCHED $t " $P | tail -n 1); [ -n "$l" ] || { echo "=== $t NOT-LAUNCHED"; continue; }
  ip=$(awk '{print $4}' <<< "$l"); sl=$(awk '{print $5}' <<< "$l"); h=
  for d in /var/tmp/lane-fleet/*/; do [ "$(cat $d/ip 2>/dev/null)" = "$ip" ] && h=$(basename $d); done
  echo "=== $t ($h slot $sl, $(awk '{print $1}' <<< "$l"))"
  timeout 90 bash /var/tmp/lane-fleet/bh.sh $h run "f=\$HOME/review_lane/detached/$t-$sl.log; [ -f \$f ] || { echo NO-LOG; exit; }; grep -aE '^== rc=' \$f | awk '!s[\$0]++'; echo \"FAILED-lines=\$(grep -acE '^test result: FAILED|^FAIL|NO DATA' \$f) passed-sum=\$(grep -aE '^test result: ok' \$f | awk '!s[\$0]++' | awk '{s+=\$4} END{print s+0}')\"; grep -aE 'DETACHED-END' \$f | tail -n 1 || true; grep -q DETACHED-END \$f || echo RUNNING-since-\$(stat -c %y \$f | cut -c12-19)" 2>&1 | grep -vE '^\s*$' | tail -n 25
done
