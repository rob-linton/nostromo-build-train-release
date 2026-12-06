#!/bin/bash
# warm.sh (L9): runs ON a clone. Low-priority read of the hot paths so their blocks hydrate first (XO 01:2xZ).
cd /home/builder; P=$(ls -d review_lane-[h-o]/remote-target-l6 review_lane-[h-o]/remote-clone .cargo .rustup 2>/dev/null)
nohup setsid nice -n 19 ionice -c3 bash -c "sudo nice -n 19 ionice -c3 find /var/lib/postgresql -type f -exec cat {} + >/dev/null 2>&1; find $P -type f -exec cat {} + >/dev/null 2>&1; echo done \$(date -u +%T) > /home/builduser/.l9-warm.done" >/dev/null 2>&1 < /dev/null &
echo "warm started $(date -u +%T) pid $!"
