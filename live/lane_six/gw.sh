#!/bin/bash
# gw.sh (L6 7 Dec): end-watcher for rows-704..734 launched tags; prints newly ended (not in gw-graded.txt) with rc lines; exits on first batch.
cd /tmp/lane_six; touch gw-graded.txt
for i in $(seq 1 60); do
  ls postcut-rows-7[0-9][0-9]*.out 2>/dev/null | awk -F'[-.]' '{n=$3+0; if (n>=704 && n<=799) print}' | xargs grep -h "DETACHED-LAUNCH" 2>/dev/null | awk '{print $2}' | sort -u > gw-tags.txt
  comm -23 gw-tags.txt <(sort -u gw-graded.txt) > gw-open.txt
  [ -s gw-open.txt ] || { sleep 120; continue; }
  L=$(tr '\n' ' ' < gw-open.txt)
  out=""
  for h in worker_a worker_b; do
    o=$(timeout 90 bash /var/tmp/lane-fleet/bh.sh $h run "for t in $L; do for f in \$(ls ~/nostromo-l*/detached/\$t*.log 2>/dev/null); do grep -aq '^DETACHED-END' \"\$f\" && { echo \"END \$t\"; grep -a '^== rc=\|^DETACHED-END' \"\$f\" | cut -c1-200; echo \"tests-nonzero-lines=\$(grep -ac '^test result: .* [1-9][0-9]* passed' \"\$f\") fail-lines=\$(grep -ac '^test result: FAILED' \"\$f\")\"; grep -a ' Summary .* tests run' \"\$f\" | cut -c1-120; }; done; done" </dev/null 2>/dev/null)
    out="$out$o"$'\n'
  done
  if grep -q "^END " <<< "$out"; then echo "GW-ENDED $(date -u +%TZ)"; echo "$out" | grep -v '^$'; grep "^END " <<< "$out" | awk '{print $2}' >> gw-graded.txt; exit 0; fi
  sleep 120
done
echo "GW-QUIET $(date -u +%TZ)"
