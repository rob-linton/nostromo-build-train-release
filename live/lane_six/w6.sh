#!/bin/bash
# w6.sh <loops of 10 s ≤22> <extra regex>: returns on a new page that concerns L6 (name holds L6, NDA or FOR-44-), prints it
for i in $(seq 1 $1); do find /var/tmp/xo-handoff -maxdepth 1 -name "*.READY" -newer .t1406 -printf '%f\n' | grep -qE "TO-([A-Z0-9]+-)*L6|L6-|NDA|^FOR-44${2:+|$2}" && break; sleep 10; done
touch .tnew; find /var/tmp/xo-handoff -maxdepth 1 -name "*.READY" -newer .t1406 -printf '%TH:%TM %f\n' | sort | grep -E "L6|NDA|FOR-44${2:+|$2}" | cut -c1-240 | tail -10; mv .tnew .t1406; date +%H:%M
