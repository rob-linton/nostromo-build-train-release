#!/bin/bash
# Restore rr/SLOTPICK-AVOID at 17:27Z, or when i1 load5 < 75, or early when i2 load5 > 85 (XO GO 03:59 AEDT).
set -u; RR=/var/tmp/example-lane/rr; B=$RR/$(cat /tmp/lane_six/i1avoid-bak.txt); dl=$(date -u -d 2026-12-04T17:27:00Z +%s)
ld() { timeout 40 bash /var/tmp/lane-fleet/bh.sh $1 run 'cut -d" " -f2 /proc/loadavg' 2>/dev/null | tail -n 1; }
why=""
while :; do now=$(date +%s); l1=$(ld worker_a); l2=$(ld worker_b)
  [ $now -ge $dl ] && why="time box 17:27Z (i1 load5=$l1 i2 load5=$l2)"
  awk -v l="$l1" 'BEGIN{exit !(l+0>0 && l+0<75)}' && why="i1 load5 $l1 < 75 (i2 $l2)"
  awk -v l="$l2" 'BEGIN{exit !(l+0>85)}' && why="EARLY: i2 load5 $l2 > 85 (i1 $l1)"
  [ -n "$why" ] && break; echo "$(date -u +%TZ) hold i1=$l1 i2=$l2"; sleep 30; done
cur=$(tr '\n' ' ' < $RR/SLOTPICK-AVOID)
if [ "$cur" = "worker_c worker_a " ] && cp -p $B $RR/SLOTPICK-AVOID.new && mv $RR/SLOTPICK-AVOID.new $RR/SLOTPICK-AVOID; then
  L="$(date -u +%FT%TZ) L6 SLOTPICK-AVOID restored to [$(tr '\n' ' ' < $RR/SLOTPICK-AVOID)] from $(basename $B): $why"; echo "$L" >> $RR/CHANGES.md; echo "RESTORED $L"
else echo "NOT-RESTORED: file changed by someone else ($cur); reason would be: $why"; fi
