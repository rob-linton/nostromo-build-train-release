#!/bin/bash
# mk-w2deb.sh <main sha40> <N>: window-2 deb row at that main (from s-l6rn-2309.txt), launch + read back
set -e; M=$1; N=$2; h8=${M:0:8}; cd /tmp/lane_six
sed -e "s/23098586/$h8/g" -e 's/l6rn-/l6wd-/g' s-l6rn-2309.txt > s-l6wd-$h8.txt
[ "$(grep -c 23098586 s-l6wd-$h8.txt)" = 0 ] || { echo STALE-SHA; exit 1; }
bash live-dup-check.sh $M l6wd | tail -n1 | grep -qx DUP-NONE || { echo DUP-HIT; exit 1; }
L=postcut-rows-$N.sh
{ head -n 44 postcut-rows-5860.sh; cat pick-no-ol.snip; echo "# $N WINDOW-2 deb at main $h8 (deb #3 after #88133 CP5 merge, XO; no LTO): l6wd"; echo "( export SLOTPICK_CRIT=1; mapfile -t S < /tmp/lane_six/s-l6wd-$h8.txt; test \${#S[@]} = 3 || exit 1; lr $M l6wd 1 \"window 2 package at main $h8 (no LTO)\" \"\${S[@]}\" </dev/null ) &"; echo wait; } > $L
cmp <(head -n 44 $L) <(head -n 44 postcut-rows-5860.sh); [ "$(grep -c '^pick()' $L)" = 2 ]; bash -n $L
systemd-run --user --unit=l6-launch-$N --collect -p WorkingDirectory=/var/tmp/example-lane/rr bash $PWD/$L 2>&1 | tail -n1
cp -p mon.conf mon.conf.bak-$N; echo "TAGS=\"\$TAGS|l6wd-$h8\"" >> mon.conf; bash -n mon.conf
echo "$(date -u +%FT%TZ) L6 launch $N: l6wd-$h8 WINDOW-2 deb at main (deb #3 after CP5 #88133)" >> /var/tmp/example-lane/rr/CHANGES
echo LAUNCHED-$N
