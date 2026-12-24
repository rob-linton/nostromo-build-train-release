#!/bin/bash
# L6 24 Dec: arm.sh <v|gen> <PR> <head40> "<stem@sha8 ...>" "<note>": lift watcher + label sweep as a unit.
s=w-lift-$1.sh; [ $1 = v ] || s=w-lift-gen.sh
systemd-run --user --collect --unit=l6-lift-$2-$(date +%s) bash -c "bash /tmp/lane_six/$s $2 $3 '$4' '$5' >> /var/tmp/l6rd/lift-$2.log 2>&1; bash /tmp/lane_six/label-sweep.sh $2 >> /var/tmp/l6rd/labelsweep.log 2>&1" 2>&1 | tail -1 | cut -c1-45
