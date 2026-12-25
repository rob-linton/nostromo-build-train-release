#!/bin/bash
# L6 25 Dec: watch.sh <seconds>: wait inside the turn; ends early on a new message-worthy event: main moved, a row ended red, or a new verdict line
S=/home/reviewer/src/sample_project6; V=/var/tmp/lane-nine/review-verdicts.tsv; m0=$(git -C $S ls-remote origin refs/heads/main | cut -c1-8); v0=$(wc -l < $V); e=$((SECONDS+$1))
while [ $SECONDS -lt $e ]; do sleep 20; m=$(git -C $S ls-remote origin refs/heads/main | cut -c1-8); v=$(wc -l < $V); [ "$m" != "$m0" ] && { echo "MAIN $m0 -> $m"; break; }; [ $v != $v0 ] && { echo "VERDICTS +$((v-v0))"; tail -n $((v-v0)) $V | cut -c1-140; break; }; done; date -u +%T
