#!/bin/bash
# pick-pause.sh <worker_a|worker_b> on|off|status  (L9 2 Dec, XO release-proof window, CHANGES #324)
# on : add the host to rr/SLOTPICK-AVOID, so NO new row is picked onto any of its slots (slotpick, slotdefault, the slot mover's
#      moves and prio moves, launch-when-free, tl-waves, arm-when-free all read it). Rows already RUNNING finish naturally.
#      LIMIT: a row already QUEUED on one of its slots still starts when that slot's holder ends (there is no hold-in-place).
# off: remove the host from rr/SLOTPICK-AVOID (picks resume). status: print whether it is paused, its load and its queues.
# Atomic: cp -p to SLOTPICK-AVOID.bak-pause-<utc>, edit a copy, mv. Idempotent. Each on/off appends a CHANGES line.
# PICKPAUSE_RR / PICKPAUSE_CHANGES: test fixtures only.
set -u; H=${1:?host}; A=${2:?on|off|status}; RR=${PICKPAUSE_RR:-/var/tmp/example-lane/rr}; F=$RR/SLOTPICK-AVOID
CH=${PICKPAUSE_CHANGES:-/var/tmp/l8-buildnode_b/CHANGES.md}; now=$(date -u +%FT%TZ)
case "$H" in worker_a|worker_b) ;; *) echo "REFUSE host '$H' (worker_a|worker_b only)"; exit 2;; esac
touch "$F"
case "$A" in
  status) grep -qx "$H" "$F" && echo "PAUSED $H" || echo "PICKING $H"
          [ -z "${PICKPAUSE_RR:-}" ] && bash /var/tmp/lane-fleet/bh.sh $H run 'echo "load $(cut -d" " -f1-3 /proc/loadavg)"; for L in ~/locks/BUILD-VM-IN-USE-*.lock; do h=$(grep -c ^HOLDER $L); w=$(grep -c ^WAITING $L); [ $((h+w)) -gt 0 ] && printf "%s:%s+%s " "$(basename $L .lock | sed s/BUILD-VM-IN-USE-//)" $h $w; done; echo' 2>/dev/null | tail -n 2
          exit 0;;
  on)  grep -qx "$H" "$F" && { echo "ALREADY-PAUSED $H"; exit 0; }
       cp -p "$F" "$F.bak-pause-$now" && { cat "$F"; echo "$H"; } > "$F.pp.new" && mv "$F.pp.new" "$F" || { echo "FAILED"; exit 3; }
       echo "PAUSED $H (new picks stop; running rows finish; queued waiters still start as holders end)"
       echo "- (L9 pick-pause $now) $H PAUSED: added to rr/SLOTPICK-AVOID (release-proof window). Revert: pick-pause.sh $H off" >> "$CH";;
  off) grep -qx "$H" "$F" || { echo "NOT-PAUSED $H"; exit 0; }
       cp -p "$F" "$F.bak-pause-$now" && grep -vx "$H" "$F" > "$F.pp.new"; mv "$F.pp.new" "$F" || { echo "FAILED"; exit 3; }
       echo "RESUMED $H"
       echo "- (L9 pick-pause $now) $H RESUMED: removed from rr/SLOTPICK-AVOID." >> "$CH";;
  *) echo "usage: pick-pause.sh <worker_a|worker_b> on|off|status"; exit 64;;
esac
