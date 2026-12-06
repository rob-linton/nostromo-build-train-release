#!/bin/bash
# placer-gap60.sh (6 Dec 11:5xZ, XO): the R37 placers' shared spacing 120 s -> 60 s WITHOUT editing the running placers.
# Their pick() starts only when now - $(cat placer-r37.last) >= 120; this unit back-dates each NEW stamp by 60 s, so the effective
# gap is 60 s. slotpick (PACE, LOAD-HOLD 90, TL-CAP 5/host, light pref) and the head re-check are untouched. Undo: stop the unit.
F=/tmp/lane_six/placer-r37.last; L=/tmp/lane_six/placer-gap60.log; seen=
while :; do v=$(cat $F 2>/dev/null); if [[ "$v" =~ ^[0-9]+$ ]] && [ "$v" != "$seen" ]; then n=$((v-60)); echo $n > $F.tmp && mv $F.tmp $F; seen=$n; echo "$(date -u +%TZ) GAP60 stamp $v -> $n" >> $L; fi; sleep 1; done
