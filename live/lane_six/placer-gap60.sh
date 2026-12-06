#!/bin/bash
# placer-gap60.sh v2 (6 Dec 12:0xZ, XO + observer 22:57): the R37 placers' shared spacing 120 s -> 60 s WITHOUT editing the running placers.
# Their pick() starts only when now - $(cat placer-r37.last) >= 120; on each NEW stamp (= a placer start) this unit reads both hosts'
# load (logged at EVERY start) and back-dates the stamp by 60 s. TRIPWIRE: either host's 5-min load >= 80 (or unreadable) at a start ->
# that stamp is NOT back-dated, TRIPPED is written and the unit exits: the placers are back at 120 s by themselves and stay there.
# slotpick (PACE, LOAD-HOLD 90, TL-CAP 5/host, light pref) and the head re-check are untouched. Undo: stop the unit.
F=/tmp/lane_six/placer-r37.last; L=/tmp/lane_six/placer-gap60.log; TRIP=${GAP60_TRIP:-80}; seen=$(cat $F 2>/dev/null)
echo "$(date -u +%TZ) GAP60 v2 START trip=$TRIP (stamp now $seen, already handled)" >> $L
while :; do v=$(cat $F 2>/dev/null); if [[ "$v" =~ ^[0-9]+$ ]] && [ "$v" != "$seen" ]; then
    l1=$(timeout 30 bash /var/tmp/lane-fleet/bh.sh worker_a run 'cut -d" " -f1-3 /proc/loadavg' 2>/dev/null | tail -n 1); l2=$(timeout 30 bash /var/tmp/lane-fleet/bh.sh worker_b run 'cut -d" " -f1-3 /proc/loadavg' 2>/dev/null | tail -n 1)
    p=$(tail -n 1 /tmp/lane_six/placer-r37.placed 2>/dev/null | cut -c1-80); a=$(echo "$l1" | awk '{print $2}'); b=$(echo "$l2" | awk '{print $2}')
    if ! [[ "$a" =~ ^[0-9.]+$ && "$b" =~ ^[0-9.]+$ ]] || awk -v a="$a" -v b="$b" -v t="$TRIP" 'BEGIN{exit !(a>=t || b>=t)}'; then
      echo "$(date -u +%TZ) GAP60 TRIPPED start=[$p] worker_a=[$l1] worker_b=[$l2] load5>=$TRIP or unread: stamp $v kept (120 s), unit exits" >> $L; echo "TRIPPED $(date -u +%TZ)" > /tmp/lane_six/placer-gap60.TRIPPED; exit 0; fi
    n=$((v-60)); echo $n > $F.tmp && mv $F.tmp $F; seen=$n; echo "$(date -u +%TZ) GAP60 start=[$p] worker_a=[$l1] worker_b=[$l2] stamp $v -> $n" >> $L; fi; sleep 1; done
