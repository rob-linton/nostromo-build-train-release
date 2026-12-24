#!/bin/bash
# L6 24 Dec: arm.sh <v|gen> <PR> <head40> "<stem@sha8 ...>" "<note>": lift watcher + label sweep as a unit. %q quoting (an apostrophe in the note killed five units), and the unit is read back.
[ $# = 5 ] && [[ $1 =~ ^(v|gen)$ && $2 =~ ^[0-9]{5}$ && $3 =~ ^[0-9a-f]{40}$ && $4 == *@${3:0:8}* && ${#5} -ge 20 ]] || { echo "REFUSED arm.sh: <v|gen> <PR> <head40> <stem@sha8 of that head> <note, 20 characters or more>, nothing else"; exit 2; }
s=w-lift-$1.sh; [ $1 = v ] || s=w-lift-gen.sh; u=l6-lift-$2-$(date +%s)
c=$(printf 'bash /tmp/lane_six/%s %q %q %q %q >> /var/tmp/l6rd/lift-%s.log 2>&1; bash /tmp/lane_six/label-sweep.sh %s >> /var/tmp/l6rd/labelsweep.log 2>&1' $s "$2" "$3" "$4" "$5" $2 $2)
systemd-run --user --collect --unit=$u bash -c "$c" >/dev/null 2>&1; sleep 2
systemctl --user is-active -q $u && echo "ARMED #$2 $u" || { tail -1 /var/tmp/l6rd/lift-$2.log 2>/dev/null | grep -q "LIFTED #$2" && echo "LIFTED #$2 at once" || echo "NOT-ARMED #$2 $u"; }
