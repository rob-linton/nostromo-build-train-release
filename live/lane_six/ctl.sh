#!/bin/bash
# ctl.sh <loops of 15 s> "<rows>" "<regex that ends the wait>"
cd /tmp/lane_six; for i in $(seq 1 $1); do o=$(bash rowst.sh "$2" | grep -E "^#|rc=|Summary|passed;" | cut -c1-150); echo "$o" | grep -qE "$3" && break; sleep 12; done; date +%H:%M; echo "$o"; bash w6.sh 1 | grep READY
