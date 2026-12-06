#!/bin/bash
# watch-ends.sh <tag-glob>...: every 60 s (cap 115 min) resolve each glob to its newest rr/launch record; exit at the FIRST
# glob whose row has a DETACHED-END or NOT-RUN line that was not there at start, printing it. WATCH_TEST=1: one pass, report state.
RR=/var/tmp/example-lane/rr; declare -A seen
st() { local t; t=$(ls -t $RR/launch/ | grep -E "^$1\.json$" | head -n 1 | sed 's/\.json$//'); [ -n "$t" ] || { echo "NOREC"; return; }
  local o; o=$(timeout 50 bash $RR/poll-detached.sh $t 6000 2>&1); local e; e=$(echo "$o" | grep -a -E '^(DETACHED-END|NOT-RUN)' | tail -n 1 | cut -c1-90)
  echo "$t|${e:-RUNNING}|$(echo "$o" | grep -a '^== rc=' | cut -c1-60 | tr '\n' ';')"; }
for g in "$@"; do seen[$g]=$(st "$g" | cut -d'|' -f1,2); done
[ "${WATCH_TEST:-0}" = 1 ] && { for g in "$@"; do echo "TEST $g -> ${seen[$g]}"; done; exit 0; }
end=$(( $(date +%s) + 6900 ))
while [ $(date +%s) -lt $end ]; do sleep 60
  for g in "$@"; do s=$(st "$g"); k=$(echo "$s" | cut -d'|' -f1,2)
    case "$k" in *"|RUNNING"|NOREC) ;; *) [ "$k" != "${seen[$g]}" ] && { echo "$(date -u +%TZ) ENDED $s"; exit 0; };; esac; done; done
echo "WATCH-CAP $(date -u +%TZ)"
