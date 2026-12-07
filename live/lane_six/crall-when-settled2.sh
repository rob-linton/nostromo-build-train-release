#!/bin/bash
# crall-when-settled.sh <sim40> (XO 20:0xZ): launch the cut-ready check-tests-lane --all row on a heavy slot on host $HOSTN only when
# slotpick itself returns a letter (no PACE/LOAD hold: the guard is respected, not pinned around) AND $HOSTN load5 < 80. Polls 60 s.
set -u; S=$1; HOSTN=${2:-worker_a}; LET=${3:-g a c b d h i p x}; cd /var/tmp/example-lane/rr; end=$(( $(date +%s) + 6900 ))
while [ $(date +%s) -lt $end ]; do
  l=$(timeout 40 bash /var/tmp/lane-fleet/bh.sh $HOSTN run 'cut -d" " -f2 /proc/loadavg' 2>/dev/null | tail -n 1)
  if awk -v l="$l" 'BEGIN{exit !(l+0>0 && l+0<80)}'; then
    s=$(SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="crall-${S:0:8} $S" bash slotpick.sh $LET </dev/null 2>/dev/null)
    if [ -n "$s" ] && [ "$s" != HOLD ]; then echo "$(date -u +%TZ) PICK $s $HOSTN load5=$l"
      L6_SLOT=$s bash queue-X-gaterow.sh $S crall scripts/check-tests-lane.sh+--all 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|could not|TIMEOUT' | cut -c1-160
      echo "$(date -u +%FT%TZ) L6 launched crall-${S:0:8}-$s (cut-ready --all on t21 end tree, $HOSTN load5 $l, slotpick pick, XO 20:0xZ)" >> CHANGES.md; exit 0; fi
    echo "$(date -u +%TZ) wait: slotpick HOLD ($HOSTN load5 $l)"
  else echo "$(date -u +%TZ) wait: $HOSTN load5 $l"; fi; sleep 60; done; echo "CRALL-WAIT-END no launch"
