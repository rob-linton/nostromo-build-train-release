#!/bin/bash
# waitblk.sh <PR> <max s>: wait for a NEW signer block of the PR, then print it
n(){ grep -a "^#$1 [0-9a-f]* base=" /var/tmp/lane-nine/autosign-timer.log | grep -vc SKIPPED-UNCHANGED; }
a=$(n $1); e=$((SECONDS+$2)); while [ $SECONDS -lt $e ]; do b=$(n $1); [ "$b" != "$a" ] && { timeout 5 tail -f /dev/null; break; }; timeout 8 tail -f /dev/null; done; date -u +%T; python3 /tmp/lane_six/why.py $1
