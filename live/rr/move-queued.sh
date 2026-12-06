#!/bin/bash
# L6 1 Dec (Captain order: hosts busy): move ONE still-queued slot job to another slot. usage: move-queued.sh <newletter> <oldtag> <H40> '<launch cmd using $H, L6_SLOT is overridden>'
# Launch first; cancel the old queued copy only after the new launch printed DETACHED-LAUNCH rc=0 (a started old job is never killed: REFUSE).
set -u; NL=$1 OT=$2 H=$3 C=$4; cd /var/tmp/example-lane/rr
st=$(bash poll-detached.sh "$OT" 3000 2>/dev/null </dev/null | grep -cE 'REMOTE-RUN START|DETACHED-END')
[ "$st" = 0 ] || { echo "MOVE-SKIP $OT already started or ended (not moved)"; exit 0; }
o=$(H=$H L6_SLOT=$NL bash -c "H=$H; $(echo "$C" | sed -E 's/(^| )L6_SLOT=[a-z0-9]+ / /') " 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR' | head -n 3)
nt=$(echo "$o" | grep -m1 'DETACHED-LAUNCH rc=0' | awk '{print $1}')
[ -n "$nt" ] || { echo "MOVE-FAIL $OT -> $NL: $o"; exit 1; }
echo "$nt" >> tags-interim.txt
r=$(L6_CANCEL_REASON="moved-to-$nt" bash ec2-cancel-queued.sh "$OT" 2>&1 | tail -n 1 | cut -c1-80)
case "$r" in *DETACHED-END*|*TERMed*) echo "$OT" >> seen-1730.txt;; esac  # a cancelled old tag is not a result
echo "MOVED $OT -> $nt (old: $r)"
