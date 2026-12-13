#!/bin/bash
# L9 row watcher: exits when a watched head gains a newly ended row
R=/home/reviewer/src/build-train/train/bin/rows.py
end=$(( $(date +%s) + 3500 ))
while [ $(date +%s) -lt $end ]; do
  for h in "$@"; do
    out=$(python3 $R $h 2>/dev/null </dev/null | grep -vE '^cover[0-9a-z]+one-[0-9a-f]{8}-[0-9a-z]+ +worker_b +[0-9a-z]+ +INCOMPLETE 1/2 ')
    n=$(printf '%s\n' "$out" | grep -cE ' (GREEN|RED|STOPPED|FAILED|INCOMPLETE) ')
    f=/var/tmp/lane-nine/.wseen2-$h; o=$(cat $f 2>/dev/null || echo 0)
    if [ "$n" != "$o" ]; then echo "$n" > $f; echo "ROW-END-$h $(date -u +%H:%M:%SZ) ($o->$n)"; printf '%s\n' "$out" | cut -c1-140 | head -25; exit 0; fi
  done
  sleep 120
done; echo WATCH-TIMEOUT
