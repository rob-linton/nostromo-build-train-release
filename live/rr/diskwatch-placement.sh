#!/bin/bash
# diskwatch-placement.sh <tag> <row log on this box, or - for stdin>: run on the FLEET box after a row ends (lane 6's launcher,
# where it already reads the row's log for its NOT-RUN line). If the row's log has the host sidecar's DISK-STOPPED line, append
# ONE line to placements.log: "<utc> DISK-STOPPED <tag> avail <G> line <G> stop=<how>" and print it. Otherwise do nothing.
# PLACEMENTS overrides the placements file (tests).
set -u
T=${1:?tag}; SRC=${2:--}
P=${PLACEMENTS:-/var/tmp/example-lane/rr/placements.log}
txt=$( [ "$SRC" = - ] && cat || cat -- "$SRC" 2>/dev/null )
d=$(grep -m1 "^DISK-STOPPED $T avail " <<< "$txt") || exit 0
st=$(grep -m1 "^NOT-RUN disk-stopped " <<< "$txt" | grep -o 'stop=[A-Z]*')
av=$(awk '{print $4}' <<< "$d"); ln=$(awk '{print $6}' <<< "$d")
out="$(date -u +%FT%TZ) DISK-STOPPED $T avail $av line $ln ${st:-stop=UNKNOWN}"
echo "$out" >> "$P"; echo "$out"
