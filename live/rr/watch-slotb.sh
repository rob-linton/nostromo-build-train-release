#!/bin/bash
# watch-slotb.sh <tag>...: exit with a summary when the first not-yet-reported tag ends (DETACHED-END). Reported tags go in slotb-reported.txt.
R=/var/tmp/example-lane/rr/slotb-reported.txt; touch $R
for i in $(seq 1 700); do
  for t in "$@"; do grep -qxF "$t" $R && continue
    last=$(bash /var/tmp/example-lane/rr/poll-detached.sh "$t" 2 2>/dev/null | tail -n 1)
    case "$last" in DETACHED-END*) echo "$t" >> $R; echo "ENDED $t"; bash /var/tmp/example-lane/rr/poll-detached.sh "$t" 600 2>/dev/null | grep -E '== (STEP|TEST|LIB|RECEIPT|EXTRA|rc=)|os error 28|No space left|could not compile|test result|panicked|-->|^---- |left:|right:|DETACHED-END' | grep -v 'STEP [a-z0-9-]*:' | cut -c1-220 | head -n 60; exit 0;; esac
  done; sleep 30; done
