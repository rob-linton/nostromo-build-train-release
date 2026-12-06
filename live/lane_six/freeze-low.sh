#!/bin/bash
# freeze-low.sh (XO GO 19:4xZ): freeze each listed launcher only while it is asleep in pick (a sleep child under 25 s old,
# no queue-X / ssh / timeout / slotpick process in its cgroup). Retries up to 30 min. Prints one line per unit.
left="$*"
for i in $(seq 1 360); do
  nl=""
  for n in $left; do
    u=l6-postcut-rows-$n; cg=$(systemctl --user show -p ControlGroup --value $u)
    [ "$(systemctl --user is-active $u)" = active ] || { echo "$(date -u +%TZ) $n NOT-ACTIVE (skipped)"; continue; }
    busy=0; slp=0
    for p in $(cat /sys/fs/cgroup$cg/cgroup.procs); do
      a=$(ps -o args= -p $p); case "$a" in *queue-X*|ssh*|timeout*|*slotpick*|*bh.sh*) busy=1;; "sleep "*) e=$(ps -o etimes= -p $p); [ "${e// /}" -lt 25 ] && slp=1;; esac
    done
    if [ $busy = 0 ] && [ $slp = 1 ]; then systemctl --user freeze $u && echo "$(date -u +%TZ) $n FROZEN $(systemctl --user show -p FreezerState --value $u)"; else nl="$nl $n"; fi
  done
  left=$nl; [ -z "$left" ] && break; sleep 5
done
[ -n "$left" ] && echo "NOT-FROZEN:$left"; echo FREEZE-DONE
