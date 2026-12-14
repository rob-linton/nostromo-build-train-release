#!/bin/bash
# m1-f5-launch.sh <stem> <sha40> <stepsfile> (L6 15 Dec, XO node_d M1): one scheduled row on slot f5 (node_d-buildnode_a), same queue
# script and q() as the fire (queue-X-l1-rows.sh with L6_SLOT=f5 -> rr/slotf5-q.sh). Tag <stem>-<sha8>-f5.
cd /var/tmp/example-lane/rr || exit 2; mapfile -t S < "$3"
L6_SLOT=f5 bash queue-X-l1-rows.sh "$1" "$2" "${S[@]}" </dev/null
