#!/bin/bash
# rows-end-watch.sh <tag>...: print each row's "== rc=" lines once its log has DETACHED-END (written last), on worker_a/2; exit when all end.
left="$*"
for i in $(seq 1 115); do
  for t in $left; do
    for h in worker_a worker_b; do
      o=$(bash /var/tmp/lane-fleet/bh.sh $h run "f=~/review_lane/detached/$t.log; [ -f \$f ] || exit 0; grep -q '^DETACHED-END' \$f && grep -E '^== rc=|^DETACHED-END' \$f | sort -u | tr '\n' ' '" 2>/dev/null)
      [ -n "$o" ] && { echo "$(date -u +%TZ) ROW-END $t ($h): $o" | cut -c1-400; left=$(echo " $left " | sed "s/ $t / /"); break; }
    done
  done
  [ -z "${left// /}" ] && exit 0
  sleep 60; done; echo "$(date -u +%TZ) CAP left: $left"
