#!/bin/bash
. /var/tmp/example-lane/rr/one-copy.sh rampg-avoid-sync "$@"   # Program D D-3: one copy (a second start is refused, rc 75)
# rampg-avoid-sync.sh: L6 2 Dec (XO GO F3). Every 30 s, read each interim's RAM PG guard AVOID flag (~/review_lane/raw/rampg/AVOID)
# and mirror it into rr/SLOTPICK-AVOID-DB.d/rampg-<host> (read by slotpick.sh only for SLOTPICK_DB=1 DB pickers; XO 22:5xZ).
# Could not look (ssh fails) = leave the mirror as it is: never cleared on a failed read. Log: rr/rampg-avoid-sync.log.
set -u; RR=/var/tmp/example-lane/rr; D=$RR/SLOTPICK-AVOID-DB.d; LG=$RR/rampg-avoid-sync.log; mkdir -p $D
look() { case $1 in worker_c) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: no row is queued, moved, started or read there; no third build machine unless the Captain directs it" >&2; return 3;; *) bash $RR/ssh-interim.sh $1;; esac <<< 'if [ -e ~/review_lane/raw/rampg/AVOID ]; then echo "FLAG $(head -c 80 ~/review_lane/raw/rampg/AVOID)"; else echo NOFLAG; fi' 2>/dev/null | grep -E '^(FLAG|NOFLAG)' | tail -n 1; }
while :; do
  for h in ${RAMPG_SYNC_HOSTS:-worker_a worker_b}; do
    r=$(timeout 60 bash -c "$(declare -f look); RR=$RR; look $h")
    case "$r" in
      FLAG*) [ -e $D/rampg-$h ] || { echo $h > $D/rampg-$h.new && mv $D/rampg-$h.new $D/rampg-$h; echo "$(date -u +%FT%TZ) AVOID-SET $h ($r)" >> $LG; } ;;
      NOFLAG) [ -e $D/rampg-$h ] && { rm -f $D/rampg-$h; echo "$(date -u +%FT%TZ) AVOID-CLEARED $h" >> $LG; } ;;
      *) echo "$(date -u +%FT%TZ) COULD-NOT-LOOK $h (mirror kept)" >> $LG ;;
    esac
  done
  [ "${RAMPG_SYNC_ONCE:-0}" = 1 ] && exit 0; sleep 30
done
