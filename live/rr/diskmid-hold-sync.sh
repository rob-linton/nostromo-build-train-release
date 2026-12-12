#!/bin/bash
# diskmid-hold-sync.sh (L6 12 Dec, XO minute 12:2xZ; STAGED, observer YES before install). The mid-row disk hold. The slot start guard
# checks the target cap only at row START, so nothing saw worker_b fall 1,680 -> 1,159 GB in 13 min at 12:00Z. Every DISKMID_POLL_S
# (60) this loop reads each host's free space (one df over ssh; no du) and, under DISKMID_FLOOR_G (500: about 15 min at 35 GB/min),
# writes rr/SLOTPICK-AVOID-DB.d/diskmid-<host>, which slotpick.sh already honours for every DB pick (SLOTPICK_DB=1, the default:
# whole-suite, gate, variant and PR rows; unions pass 0 and are not held), with one DISKMID-HOLD-SET line to rr/CHANGES. It lifts
# the hold at DISKMID_LIFT_G (700, the int leg's own bar) or more, with one DISKMID-HOLD-LIFTED line. It never stops, moves or
# cancels a row (that is the Captain's call). Could not read = the hold is left as it is. Each whole-suite row prints its own
# DISK-MIDROW line to its log (rr/l6-diskmid.snip). In plain English: when a build machine runs low on disk mid-build, no new
# build starts there until space comes back, and the running builds are left alone.
set -u; RR=${DISKMID_RR:-/var/tmp/example-lane/rr}; D=$RR/SLOTPICK-AVOID-DB.d; LG=$RR/diskmid-hold-sync.log; mkdir -p $D
while :; do
  for h in ${DISKMID_HOSTS:-worker_b}; do
    f=$(timeout 90 bash "${DISKMID_BH:-/var/tmp/lane-fleet/bh.sh}" $h run "df -BG --output=avail /home/builduser | tail -1 | tr -dc 0-9" 2>/dev/null </dev/null | tail -n 1 | tr -dc 0-9)
    if [ -z "$f" ]; then echo "$(date -u +%FT%TZ) COULD-NOT-LOOK $h (hold left as it is)" >> $LG
    elif [ "$f" -lt "${DISKMID_FLOOR_G:-500}" ]; then [ -e $D/diskmid-$h ] || { echo $h > $D/.diskmid-$h.new && mv $D/.diskmid-$h.new $D/diskmid-$h
      m="DISKMID-HOLD-SET $h free=${f}G < floor ${DISKMID_FLOOR_G:-500}G: no new DB row starts there; running rows untouched"; echo "$(date -u +%FT%TZ) $m" >> $LG; echo "$(date -u +%FT%TZ) L6 $m" >> $RR/CHANGES; }
    elif [ "$f" -ge "${DISKMID_LIFT_G:-700}" ] && [ -e $D/diskmid-$h ]; then rm -f $D/diskmid-$h
      m="DISKMID-HOLD-LIFTED $h free=${f}G >= ${DISKMID_LIFT_G:-700}G"; echo "$(date -u +%FT%TZ) $m" >> $LG; echo "$(date -u +%FT%TZ) L6 $m" >> $RR/CHANGES; fi
  done
  [ "${DISKMID_ONCE:-0}" = 1 ] && exit 0; sleep "${DISKMID_POLL_S:-60}"
done
