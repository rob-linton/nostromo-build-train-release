#!/bin/bash
# watch-run.sh <rule file name in rr> <watch script beside this file>: keeps a rule's watch up for as long as the rule file's
# first line says "mode on" (the observer's term, 8 Dec 2026: a watch must never end silently with its rule still on).
# For the floor (SCHED-V3-FLOOR floor-watch.py), the confined head (SCHED-V3-CAPHEAD caphead-watch.py) and the next rows
# (SCHED-V3-NEXT next-watch.py). Start it before the rule goes on: it waits up to WATCH_ARM_S (40 minutes) for "mode on".
# It ends, and so wakes whoever started it, only when the watch pulled or stepped out for good (exit 3: said loudly) or the
# file no longer says on (exit 0). Any other end of the watch with the rule still on: the watch is started again.
# WATCH_RR and WATCH_SCRIPT point it elsewhere (tests); the watch's own *_RR variables pass through.
set -u; H=$(cd "$(dirname "$0")" && pwd); RR=${WATCH_RR:-/var/tmp/example-lane/rr}; FL=$RR/${1:?rule file name}; W=${WATCH_SCRIPT:-$H/${2:?watch script}}
st() { date -u +%FT%TZ; }; on() { [ "$(head -n 1 "$FL" 2>/dev/null)" = "mode on" ]; }
[ -r "$W" ] || { echo "$(st) the watch script $W cannot be read: not started"; exit 2; }
echo "$(st) wrapper up for ${FL##*/}: watch $W ($(sha256sum "$W" | cut -c1-12)); the rule is $(head -n 1 "$FL" 2>/dev/null || echo absent)"
n=0; until on; do sleep 2; n=$((n + 2)); [ $n -gt "${WATCH_ARM_S:-2400}" ] && { echo "$(st) ${FL##*/} did not go on within the arming time: no watch started"; exit 0; }; done
echo "$(st) ${FL##*/} is on: the watch starts"
while :; do
  python3 -B "$W" --hours 11; rc=$?
  [ $rc = 3 ] && { echo "$(st) the watch ended with 3 (it took the rule back, or stepped out: its lines are above): tell the observer and the XO; ${FL##*/} now: $(head -n 1 "$FL" 2>/dev/null || echo absent)"; exit 3; }
  on || { echo "$(st) ${FL##*/} no longer says on: the watch has ended"; exit 0; }
  echo "$(st) WATCH RESTARTED (it ended with $rc) with ${FL##*/} still on"; sleep "${WATCH_RESTART_S:-5}"
done
