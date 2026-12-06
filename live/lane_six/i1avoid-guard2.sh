#!/bin/bash
# i1avoid-guard2.sh (XO 19:22Z, until the cut): every 30 s read i1 and i2 load5.
#  APPLY  worker_a to rr/SLOTPICK-AVOID when i1 load5 > 85 AND i2 load5 < 90 (never leave the picker no eligible machine)
#         AND the file is exactly "worker_c" (anyone else's edit is left alone).
#  LIFT   (restore to "worker_c") when i1 load5 < 85 on two reads in a row, OR at once when i2 load5 >= 90.
# Each apply/lift: dated .bak + one CHANGES line with both loads. A 35 member's row at its turn is launched by hand with an
# L6_SLOT pin (or the avoid lifted by hand), never left waiting on this avoid. Bounded run: re-arm when it ends.
set -u; RR=/var/tmp/example-lane/rr; end=$(( $(date +%s) + ${GUARD_SECS:-7000} )); low=0
ld() { timeout 40 bash /var/tmp/lane-fleet/bh.sh $1 run 'cut -d" " -f2 /proc/loadavg' 2>/dev/null | tail -n 1; }
cur() { tr '\n' ' ' < $RR/SLOTPICK-AVOID; }
log() { echo "$(date -u +%FT%TZ) L6 $1" >> $RR/CHANGES.md; echo "$(date -u +%TZ) $1"; }
while [ $(date +%s) -lt $end ]; do l1=$(ld worker_a); l2=$(ld worker_b)
  ok1=$(awk -v l="$l1" 'BEGIN{print (l+0>0)?1:0}'); ok2=$(awk -v l="$l2" 'BEGIN{print (l+0>0)?1:0}')
  if [ "$ok1" = 1 ] && [ "$ok2" = 1 ]; then
    if [ "$(cur)" = "worker_c " ]; then
      if awk -v a="$l1" -v b="$l2" 'BEGIN{exit !(a+0>85 && b+0<90)}'; then
        b=SLOTPICK-AVOID.bak-$(date -u +%Y%m%dT%H%M%SZ)-i1guard2
        cp -p $RR/SLOTPICK-AVOID $RR/$b && printf 'worker_c\nworker_a\n' > $RR/SLOTPICK-AVOID.new && mv $RR/SLOTPICK-AVOID.new $RR/SLOTPICK-AVOID \
          && log "SLOTPICK-AVOID +worker_a APPLIED (XO 19:22Z guard): i1 load5 $l1 > 85, i2 load5 $l2 < 90; .bak $b" || echo "APPLY-FAILED"
        low=0; fi
    elif [ "$(cur)" = "worker_c worker_a " ]; then
      if awk -v b="$l2" 'BEGIN{exit !(b+0>=90)}'; then why="EARLY i2 load5 $l2 >= 90 (i1 $l1)"; low=2
      elif awk -v a="$l1" 'BEGIN{exit !(a+0<85)}'; then low=$((low+1)); why="i1 load5 $l1 < 85 twice (i2 $l2)"; else low=0; fi
      if [ $low -ge 2 ]; then b=SLOTPICK-AVOID.bak-$(date -u +%Y%m%dT%H%M%SZ)-i1lift2
        cp -p $RR/SLOTPICK-AVOID $RR/$b && printf 'worker_c\n' > $RR/SLOTPICK-AVOID.new && mv $RR/SLOTPICK-AVOID.new $RR/SLOTPICK-AVOID \
          && log "SLOTPICK-AVOID worker_a LIFTED (XO 19:22Z guard): $why; .bak $b" || echo "LIFT-FAILED"; low=0; fi
    else echo "$(date -u +%TZ) FOREIGN avoid content [$(cur)]: no action"; fi
  fi; sleep 30; done
echo "GUARD2-END $(date -u +%TZ) avoid=[$(cur)]"
