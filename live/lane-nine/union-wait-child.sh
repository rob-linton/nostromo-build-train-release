#!/bin/bash
# union-wait-child.sh <tree40> <mark-id> <merged40> <base40> <head40> <label> (L6 6 Dec, observer 11:25 AEDT, XO; integration only):
# the detached waiter union-check.sh arms when an integration union launch is HELD. It runs in its own systemd user unit
# (l9-uwait-<tree12>), holds no lock, and every UNION_WAIT_EVERY_S (60) s re-runs union-check.sh with UNION_WAIT_CHILD=1, i.e. ONE
# ordinary immediate pick (SLOTPICK_HOLD_WAIT_S=0, no hold fallback). It stops when that pick launches (union-check writes PENDING),
# when $U/<tree> no longer holds its own "WAITING <mark-id>" (superseded: a caller, the chain or a person changed it), on any other
# error (mark cleared), or after UNION_WAIT_MAX_S (3600) s (mark cleared, so the next runner or chain pass asks again).
set -u; exec </dev/null; unset SLOTPICK_HOLD_FALLBACK UNION_HOLD_FALLBACK
U=${UNION_DIR:-/var/tmp/lane-nine/union}; T=$1 ID=$2; shift 2
UC=${UNION_CHECK:-/var/tmp/lane-nine/union-check.sh}; EV=${UNION_WAIT_EVERY_S:-60}; MAX=${UNION_WAIT_MAX_S:-3600}; L=$U/union-wait.log
t0=$(date +%s); n=0
mine() { local s i; { read -r s i _ < "$U/$T"; } 2>/dev/null && [ "$s" = WAITING ] && [ "$i" = "$ID" ]; }
clear_mine() { { flock -w 10 9; mine && rm -f "$U/$T"; } 9>"$U/$T.lock"; }   # same lock as union-check's mark compare-and-swap
echo "$(date -u +%TZ) WAIT-START $T mark $ID label ${4:-?} pid $$ (every ${EV}s, max ${MAX}s)" >> "$L"
while :; do
  sleep "$EV"
  mine || { echo "$(date -u +%TZ) WAIT-END $T mark $ID superseded ($(head -c 40 "$U/$T" 2>/dev/null || echo 'no status')) after $n asks" >> "$L"; exit 0; }
  [ $(( $(date +%s) - t0 )) -ge "$MAX" ] && { clear_mine; echo "$(date -u +%TZ) WAIT-EXPIRED $T mark $ID after $n asks (${MAX}s): mark cleared, the next pass asks again" >> "$L"; exit 0; }
  n=$((n + 1)); o=$(UNION_WAIT_CHILD=1 bash "$UC" "$@" 2>&1 | tail -n 1)
  case "$o" in
    UNION-TREE*) echo "$(date -u +%TZ) WAIT-LAUNCHED $T ask $n: $o" >> "$L"; exit 0;;
    *HELD-NOT-LAUNCHED*) [ $((n % 10)) = 1 ] && echo "$(date -u +%TZ) WAIT-HELD $T ask $n: ${o:0:160}" >> "$L"; continue;;
    *) clear_mine; echo "$(date -u +%TZ) WAIT-ERROR $T ask $n: ${o:0:200} (mark cleared)" >> "$L"; exit 2;;
  esac
done
