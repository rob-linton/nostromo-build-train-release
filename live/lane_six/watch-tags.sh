#!/bin/bash
# watch-tags.sh <tag-prefix>...: for each "LAUNCHED <prefix>-<sha8> <host> <slot>" in placements.log, poll the host's detached log until
# DETACHED-END or NOT-RUN, then print its per-step "== rc=" lines. Exits when every prefix has ended (or after 6 h).
export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; P=/var/tmp/example-lane/rr/placements.log
declare -A done; t0=$(date +%s)
while [ $(( $(date +%s) - t0 )) -lt 21600 ]; do
  left=0
  for pf in "$@"; do [ -n "${done[$pf]:-}" ] && continue; left=1
    pl=$(grep -E "LAUNCHED $pf-[0-9a-f]{8} " $P | tail -1); [ -n "$pl" ] || continue
    tag=$(echo "$pl" | awk '{print $3}'); ho=$(echo "$pl" | awk '{print $4}'); sl=$(echo "$pl" | awk '{print $5}')
    r=$(timeout 60 ssh -o BatchMode=yes -o UserKnownHostsFile=/var/tmp/build-train/ec2/known_hosts-interim -o StrictHostKeyChecking=yes builder@$ho "L=~/review_lane/detached/$tag-$sl.log; grep -qE '^DETACHED-END|^NOT-RUN' \$L && grep -E '^== rc=|^DETACHED-END|^NOT-RUN|^test result:' \$L | tail -n 15" 2>/dev/null)
    [ -n "$r" ] && { echo "== END $tag-$sl host=$ho $(date -u +%TZ)"; echo "$r"; done[$pf]=1; }
  done
  [ $left = 0 ] && exit 0; sleep 60
done; echo "TIMEOUT $(date -u +%TZ)"
