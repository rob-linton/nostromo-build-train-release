#!/usr/bin/env bash
# watch-ends.sh <max_s> <tag>...: exits when every tag has DETACHED-END (or max_s); prints the graded block for each as it ends.
max=$1; shift; t0=$(date +%s); declare -A done
while [ $(( $(date +%s) - t0 )) -lt $max ]; do
  left=0
  for t in "$@"; do [ -n "${done[$t]:-}" ] && continue
    o=$(/tmp/lane_six/grade-tags.sh "$t" 2>&1)
    if grep -q 'DETACHED-END' <<< "$o"; then echo "$o"; echo "[ended-seen $(date -u +%TZ)]"; done[$t]=1; else left=$((left+1)); fi
  done
  [ $left -eq 0 ] && { echo ALL-ENDED; exit 0; }
  sleep 150
done; echo "WATCH-TIMEOUT left: $(for t in "$@"; do [ -z "${done[$t]:-}" ] && printf '%s ' $t; done)"
