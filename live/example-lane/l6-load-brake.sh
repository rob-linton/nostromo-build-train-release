#!/bin/bash
# l6-load-brake.sh (L6 23 Dec; Captain 23:49:05Z "only then back off if there is CPU pressure"; optimiser load brake; observer YES
# with FILL-FREE, XO): reads worker_b's 5-minute load once a minute. Two readings in a row over BRAKE (144 = 3 x 48 cores) fire
# the brake: rr/LOAD-HOLD back to 56 (backup kept) and rr/FILL-FREE set aside (FILL-FREE.braked-<UTC>), one rr/CHANGES line
# and rr/LOAD-BRAKE-FIRED (read by L6, who tells the observer and the XO). A failed read counts as no reading (never fires).
# Nothing else is touched. DRY=1: print what it would do, write nothing. LB_FAKE="<l1> <l2> ...": test loads, no ssh, then exit.
# LB_N=<n>: stop after n readings.
RR=${LB_RR:-/var/tmp/example-lane/rr}; BRAKE=${LB_BRAKE:-144}; HOLD=${LB_HOLD:-56}; IV=${LB_IV:-60}; BH=${LB_BH:-/var/tmp/lane-fleet/bh.sh}
prev=; fake=(${LB_FAKE:-}); i=0; n=0
read_load() { if [ ${#fake[@]} -gt 0 ]; then echo "${fake[$i]}"; return; fi
  timeout 40 bash "$BH" worker_b run 'cut -d" " -f2 /proc/loadavg' </dev/null 2>/dev/null | grep -m1 -E '^[0-9]+(\.[0-9]+)?$'; }
while :; do
  [ ${#fake[@]} -gt 0 ] && [ $i -ge ${#fake[@]} ] && exit 0; [ -n "${LB_N:-}" ] && [ $n -ge "$LB_N" ] && exit 0
  l=$(read_load); i=$((i + 1)); n=$((n + 1))
  if [ -n "$l" ] && awk -v a="$l" -v b="$BRAKE" 'BEGIN {exit !(a > b)}'; then
    if [ -n "$prev" ]; then t=$(date -u +%Y%m%dT%H%M%SZ); msg="L6 LOAD BRAKE: worker_b load5 $prev then $l over $BRAKE on two readings ${IV}s apart: rr/LOAD-HOLD $(cat "$RR/LOAD-HOLD" 2>/dev/null) -> $HOLD, rr/FILL-FREE set aside"
      if [ "${DRY:-0}" = 1 ]; then echo "DRY: would fire: $msg"
      elif [ -e "$RR/FILL-FREE" ] || [ "$(cat "$RR/LOAD-HOLD" 2>/dev/null)" != "$HOLD" ]; then
        cp -p "$RR/LOAD-HOLD" "$RR/LOAD-HOLD.bak-brake-$t" 2>/dev/null; echo "$HOLD" > "$RR/LOAD-HOLD.tmp.$$" && mv "$RR/LOAD-HOLD.tmp.$$" "$RR/LOAD-HOLD"
        [ -e "$RR/FILL-FREE" ] && mv "$RR/FILL-FREE" "$RR/FILL-FREE.braked-$t"
        echo "$(date -u +%FT%TZ) $msg (unit l6-load-brake)" | tee -a "$RR/CHANGES" >> "$RR/LOAD-BRAKE-FIRED"; echo "FIRED $msg"
      else echo "$(date -u +%FT%TZ) over again ($prev, $l); brake already in place"; fi
    else echo "$(date -u +%FT%TZ) load5 $l over $BRAKE (1st reading)"; fi; prev=$l
  else if [ -n "$l" ]; then echo "$(date -u +%FT%TZ) load5 $l under $BRAKE"; else echo "$(date -u +%FT%TZ) NO-READ (counts as no reading)"; fi; prev=; fi
  [ ${#fake[@]} -gt 0 ] || sleep "$IV"
done
