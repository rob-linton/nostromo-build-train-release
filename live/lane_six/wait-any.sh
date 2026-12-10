#!/bin/bash
# wait-any.sh <stem>...: run wait-end.sh for each stem in parallel; print and exit when the FIRST one ends.
for s in "$@"; do bash /tmp/lane_six/wait-end.sh "$s" & done
wait -n; jobs -p | xargs -r kill 2>/dev/null; exit 0
