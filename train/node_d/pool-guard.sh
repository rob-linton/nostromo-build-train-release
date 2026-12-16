#!/bin/bash
# node_d pool guard (optimiser, observer 16 Dec 10:58 AEDT): buildnode_a cannot see the host's pool. On 15 Dec 23:56Z the guest had 80G
# free and the pool 58, so pool is about guest free - 22. Under 55G guest free (pool about 33), stop the loop and any tick.
# Reads every 30 s; ends when ~/fsched/POOL-GUARD-OFF exists. Stopping = the observer's order "stop the loop at once" under 30.
R=$HOME/fsched
while [ ! -e "$R/POOL-GUARD-OFF" ]; do
  f=$(df --output=avail -BG / | tail -n 1 | tr -dc 0-9); echo "$(date -u +%FT%TZ) guest_free=${f}G" | tee "$R/pool-guard.last" >> "$R/pool-guard.log"
  if [ "$f" -lt "${POOL_GUARD_G:-55}" ]; then
    echo "$(date -u +%FT%TZ) POOL-GUARD stopped the loop: guest free ${f}G" >> "$R/loop.log"
    touch "$R/NO-NEW-PASS"
    for p in $(pgrep -f "^bash (.*/)?(sched-loop|api-tick)\.sh"); do
      kids() { local c; for c in $(pgrep -P "$1"); do kids "$c"; done; echo "$1"; }; for q in $(kids "$p"); do kill -TERM "$q" 2>/dev/null; done
    done; exit 0
  fi; sleep 30
done
