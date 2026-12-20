#!/bin/bash
# front-on-sign-chain: args PR:head8 in merge order (XO). When any signs (SIGNED QUEUED at its head8), re-place every
# signed chain member present in the queue at the head in chain order; LIVE crit PRs in the queue are fronted after that.
LOG=/var/tmp/lane-nine/autosign-timer.log; Q=/var/tmp/example-lane/rr/automerge-queue.txt; QE="python3 /var/tmp/lane-nine/qedit.py $Q"
ORDER=(); declare -A want=() done_=(); for a in "$@"; do ORDER+=(${a%%:*}); want[${a%%:*}]=${a#*:}; done
end=$(( $(date +%s) + 3000 ))
inq(){ $QE show 2>/dev/null | awk '{print $1}' | grep -qx "$1"; }
reorder(){ local prev="" p; for p in "${ORDER[@]}"; do [ -n "${done_[$p]}" ] || continue; inq $p || continue
    if [ -z "$prev" ]; then $QE front $p >/dev/null 2>&1; else $QE after $prev $p >/dev/null 2>&1; fi; prev=$p; done
  now=$(date +%s); while read -r c rest; do [[ "$c" =~ ^[0-9]+$ ]] || continue; u=$(grep -oE 'until=[0-9]+' <<<"$rest" | cut -d= -f2); [ "${u:-0}" -gt "$now" ] 2>/dev/null || continue; inq $c && { $QE front $c >/dev/null 2>&1; echo "CRIT-KEPT-FIRST #$c"; }; done < /var/tmp/example-lane/rr/crit-prs.txt
  $QE show 2>&1 | awk '{print $1, substr($2,1,8)}' | head -n 8 | tr '\n' ' '; echo; }
while [ ${#want[@]} -gt 0 ] && [ $(date +%s) -lt $end ]; do
  hit=0; for p in "${!want[@]}"; do h=${want[$p]}
    if tail -n 400 $LOG | grep -aqE "^#$p $h base=main SIGN SIGNED QUEUED"; then echo "$(date -u +%TZ) SIGNED-QUEUED #$p $h"; done_[$p]=1; unset "want[$p]"; hit=1
    elif tail -n 400 $LOG | grep -aqE "^#$p $h base=main SIGN SIGNED NOT-QUEUED"; then echo "$(date -u +%TZ) SIGNED-NOT-QUEUED #$p $h"; unset "want[$p]"; fi
  done; [ $hit = 1 ] && reorder; sleep 20
done; echo "front-on-sign-chain done left=${!want[*]}"
