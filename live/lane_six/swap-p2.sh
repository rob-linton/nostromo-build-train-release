#!/bin/bash
# L6 step-2 PRIO-PRS swap (XO minute 16:00:00Z). Atomic, backup, readback.
set -u
RR=/var/tmp/example-lane/rr
L=$RR/slotpick.sh
S=/tmp/lane_six/slotpick.sh.p2
OLD=0000000000000000000000000000000000000000000000000000000000000000
NEW=0000000000000000000000000000000000000000000000000000000000000000
[ "$(sha256sum < $L | cut -d' ' -f1)" = "$OLD" ] || { echo "ABORT live not 202c374f"; exit 3; }
[ "$(sha256sum < $S | cut -d' ' -f1)" = "$NEW" ] || { echo "ABORT staged not 20b0ae08"; exit 3; }
bash -n $S || { echo "ABORT staged bash -n"; exit 3; }
TS=$(date -u +%Y%m%dT%H%M%SZ)
cp -p $L $RR/slotpick.sh.bak-l6-prio2-$TS || exit 4
cp $S $RR/.slotpick.sh.p2.tmp && chmod --reference=$L $RR/.slotpick.sh.p2.tmp && mv -f $RR/.slotpick.sh.p2.tmp $L || { echo "ABORT mv"; exit 5; }
SW=$(date -u +%H:%M:%S.%3NZ)
R=$(sha256sum < $L | cut -d' ' -f1); bash -n $L && N=ok || N=FAIL
echo "SWAPPED $SW readback=${R:0:8} bash-n=$N backup=slotpick.sh.bak-l6-prio2-$TS"
echo "$(date -u +%FT%TZ) L6 slotpick.sh step 2 PRIO-PRS swap 202c374f -> ${R:0:8} at $SW (RE-SWAP, XO minute 16:13:00Z, observer: 16:00-16:10 window confounded); backup slotpick.sh.bak-l6-prio2-$TS; put back ONLY on traceback or lock-busy per 10 min above 0" >> $RR/CHANGES
