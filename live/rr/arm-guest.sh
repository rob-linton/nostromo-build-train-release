#!/bin/bash
# arm-guest.sh (L6 4 Dec, Program C C-A3): ONE guest arm on one host under that host's own guest lock (never a fleet .a-.d lock),
# so a guest arm never waits in, or takes, a fleet arm's place. usage: arm-guest.sh <worker_a|worker_b> PR HEAD40
# Exit 4 = the host's guest lock is busy (intake tries the next pass). A stop file written by intake (the head moved) skips it.
set -u; AH=$1 P=$2 H=$3; RR=${GUEST_RR:-/var/tmp/example-lane/rr}; HA=${GUEST_HA:-/var/tmp/example-lane/arm_worker}
case $AH in worker_a) LK=/tmp/l6-arm_worker-guest-i1;; worker_b) LK=/tmp/l6-arm_worker-guest-i2;; *) echo BAD-HOST; exit 2;; esac
[[ "$H" =~ ^[0-9a-f]{40}$ ]] || { echo NEED-FULL-SHA; exit 2; }
exec 9>>$LK; flock -n 9 || { echo "GUEST-ARM-BUSY $AH"; exit 4; }
[ -e "$RR/guest-state/stop-$P-${H:0:8}" ] && { echo "ARM-SKIPPED-STOP #$P ${H:0:8}"; exit 0; }
L6_GUEST_ARM=1 bash ${GUEST_CHAIN:-$HA/hostselchain-par.sh} $AH $P:$H > $HA/run-$P-par.log 2>&1 9>&-
grep -E 'SUMMARY|PUSH-FAIL|SHIP-FAIL|ARM-REFUSED' $HA/run-$P-par.log
