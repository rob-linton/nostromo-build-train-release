#!/bin/bash
# NOFULL install (XO GO, narrowed): ONLY queue-X-gated.sh.new d2f5dae5 + queue-X-fe.sh.new 0ae1f4ed (chatfull HELD), then rows-519 same minute.
set -u; RR=/var/tmp/example-lane/rr; T=$(date -u -d "${AT:-12:20:10}" +%s)
while [ $(date +%s) -lt $T ]; do sleep 5; done
for h in worker_a worker_b; do r=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh $h run 'for f in $(find ~/review_lane/detached -maxdepth 1 -name "l9union*.log" -mmin -15); do tail -n 1 $f | grep -q DETACHED-END || echo "RUNNING ${f##*/}"; done' 2>/dev/null | grep RUNNING); [ -n "$r" ] && { echo "ABORT: union running on $h: $r $(date -u +%TZ)"; exit 1; }; done
cd $RR; [ "$(sha256sum queue-X-gated.sh.new | cut -c1-12)" = bf7de4d696fb ] && [ "$(sha256sum queue-X-fe.sh.new | cut -c1-12)" = 2bc113c11daf ] || { echo "ABORT: staged sha mismatch"; exit 1; }
S=$(date -u +%H%M%S); cp -p queue-X-gated.sh queue-X-gated.sh.bak-nofull-$S && cp -p queue-X-fe.sh queue-X-fe.sh.bak-nofull-$S || { echo "ABORT: backup failed"; exit 1; }
cp -p queue-X-gated.sh.new queue-X-gated.sh.tmp-nofull && mv queue-X-gated.sh.tmp-nofull queue-X-gated.sh && cp -p queue-X-fe.sh.new queue-X-fe.sh.tmp-nofull && mv queue-X-fe.sh.tmp-nofull queue-X-fe.sh
g=$(sha256sum queue-X-gated.sh | cut -c1-12); f=$(sha256sum queue-X-fe.sh | cut -c1-12); echo "INSTALLED $(date -u +%TZ) queue-X-gated.sh=$g queue-X-fe.sh=$f (backups .bak-nofull-$S)"
echo "$(date -u +%TZ) L6 LIVE NOFULL (XO GO narrowed): queue-X-gated.sh ce20ff89->$g, queue-X-fe.sh fd1a9955->$f (refuse L6_GATED_MODE --all / fe mode full; exempt L6_CUT_FULL=1); chatfull HELD; backups .bak-nofull-$S; rows-519 started same minute" >> $RR/CHANGES
systemd-run --user --unit l6-postcut-rows-519 -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/postcut-rows-519.sh > /tmp/lane_six/postcut-rows-519.out 2>&1" 2>&1 | tail -n 1; echo "ROWS519-STARTED $(date -u +%TZ)"
