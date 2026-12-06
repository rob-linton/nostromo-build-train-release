#!/bin/bash
# ONE install in (A)'s window (L9 swap read-back + 10; XO + observer GO 23:22): (A) tl-dup [rr/tl-dup.sh NEW 0fddd634, rr/queue-X-gaterow.sh
# 6ae9a3be->d5dd4b9a (A tl-dup + main-fresh), /tmp/lane_six/queue-X-l1-rows-run.sh fc815259->8f70734d] + the autocover new-arm fix [rr/autocover.sh 87735c04->db2032d9].
set -u; RR=/var/tmp/example-lane/rr; X=/tmp/lane_six; T=$(date -u -d "${AT:?AT=HH:MM:SS}" +%s); while [ $(date +%s) -lt $T ]; do sleep 2; done
for h in worker_a worker_b; do r=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh $h run 'for f in $(find ~/review_lane/detached -maxdepth 1 -name "l9union*.log" -mmin -15); do tail -n 1 $f | grep -q DETACHED-END || echo "RUNNING ${f##*/}"; done' 2>/dev/null | grep RUNNING); [ -n "$r" ] && { echo "ABORT: union running on $h: $r $(date -u +%TZ)"; exit 1; }; done
ck() { [ "$(sha256sum "$1" 2>/dev/null | cut -c1-12)" = "$2" ] || { echo "ABORT: $1 is not $2"; exit 1; }; }
ck $RR/queue-X-gaterow.sh b52639e146d5; ck $RR/queue-X-gaterow.sh.new-dup-mf2 3f8243ef7d45; ck $X/queue-X-l1-rows-run.sh 34657023e377; ck $X/queue-X-l1-rows-run.sh.new-dup 940400104abf
ck $RR/tl-dup.sh.new e76a82ec5ae1; ck $RR/autocover.sh a012403c0631; ck $RR/autocover.sh.new-newarm e06a78925f2e; [ -e $RR/tl-dup.sh ] && { echo "ABORT: rr/tl-dup.sh already exists"; exit 1; }
S=$(date -u +%H%M%S); cp -p $RR/queue-X-gaterow.sh $RR/queue-X-gaterow.sh.bak-A-$S && cp -p $X/queue-X-l1-rows-run.sh $X/queue-X-l1-rows-run.sh.bak-A-$S && cp -p $RR/autocover.sh $RR/autocover.sh.bak-newarm-$S || { echo "ABORT: backup"; exit 1; }
cp -p $RR/tl-dup.sh.new $RR/tl-dup.sh.tmpA && mv $RR/tl-dup.sh.tmpA $RR/tl-dup.sh
cp -p $RR/queue-X-gaterow.sh.new-dup-mf2 $RR/queue-X-gaterow.sh.tmpA && mv $RR/queue-X-gaterow.sh.tmpA $RR/queue-X-gaterow.sh
cp -p $X/queue-X-l1-rows-run.sh.new-dup $X/queue-X-l1-rows-run.sh.tmpA && mv $X/queue-X-l1-rows-run.sh.tmpA $X/queue-X-l1-rows-run.sh
cp -p $RR/autocover.sh.new-newarm $RR/autocover.sh.tmpA && mv $RR/autocover.sh.tmpA $RR/autocover.sh
t0=$(date +%s); echo "$t0" > $X/a-install.t0
for f in $RR/tl-dup.sh $RR/queue-X-gaterow.sh $X/queue-X-l1-rows-run.sh $RR/autocover.sh; do echo "INSTALLED $(date -u +%TZ) $(sha256sum $f | cut -c1-12) $f"; done
echo "$(date -u +%TZ) L6 LIVE (A) tl-dup: rr/tl-dup.sh NEW 0fddd634, queue-X-gaterow.sh 6ae9a3be->d5dd4b9a (A + main-fresh, gc.auto=0), /tmp/lane_six/queue-X-l1-rows-run.sh fc815259->8f70734d (backups .bak-A-$S) + autocover new-arm fix autocover.sh 87735c04->db2032d9 (.bak-newarm-$S); one install, XO+observer GO 23:22" >> $RR/CHANGES
cd $RR && . ./tl-dup.sh && echo "LIVE-FN #85926 cover check:" && l6_tl_dup 72c13117130036498883bc01bbdeb8064fe7369d cover15926gtest; echo "  return=$?"
