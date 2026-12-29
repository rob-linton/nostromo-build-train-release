#!/bin/bash
# watch6.sh <loops> "<row tags>" : returns when a page to L6 or about 22635/22926 appears, or a named row ends, or after loops x 15 s
cd /tmp/lane_six; touch -a .w6; L=$1; T=$2
st(){ ls /var/tmp/xo-handoff/*.READY 2>/dev/null | grep -E "TO-L6|L6-[A-Z0-9-]*COPY|53137aed04|b66a1b5da1" | sort; }
rows(){ [ -n "$T" ] && bash rlog.sh "for t in $T; do grep -qa '^DETACHED-END' ~/review_lane/detached/\$t*.log 2>/dev/null && echo \$t; done"; }
[ -s .w6 ] || st > .w6; r0=$(rows)
for i in $(seq 1 $L); do n=$(st | comm -13 .w6 - | grep -vE "SUPERSEDED|AFTER-44"); r=$(rows); if [ -n "$n" ] || [ "$r" != "$r0" ]; then break; fi; sleep 14; done
st > .w6; echo "$n" | xargs -r -n1 basename | cut -c1-230; echo "rows ended: $r"; date
