#!/bin/bash
. /var/tmp/example-lane/rr/one-copy.sh autocover "$@"   # Program D D-3: one copy (a second start is refused, rc 75)
# autocover-loop.sh: run autocover.sh once a minute (XO 3 Dec: covers launch automatically when an arm lands; the per-host
# DB cap is l6cap.sh's (3), enforced inside each row, so the loop needs no cap of its own). Stop: systemctl --user stop l6-autocover
while :; do timeout 600 bash /var/tmp/example-lane/rr/autocover.sh; sleep 60; done
