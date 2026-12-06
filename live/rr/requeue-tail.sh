#!/bin/bash
# requeue-tail.sh "<tag> <script>" ...: cancel each queued tag (in order), then launch each script (in order).
# A script's tag must already be fresh (edit before calling). Marks cancelled tags seen for the slot watcher.
cd /var/tmp/example-lane/rr
for pair in "$@"; do t=${pair%% *}; [ "$t" = "-" ] && continue; echo "$t" >> /dev/shm/l6-slot-seen.txt; bash ec2-cancel-queued.sh "$t" 2>&1 | grep -E 'DETACHED-END|ERROR' | tail -n 1 | sed "s/^/cancel $t: /"; done
for pair in "$@"; do s=${pair#* }; bash "$s"; done
