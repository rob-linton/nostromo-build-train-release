#!/bin/bash
# exit 0 when between signer rounds: last round line is "done" and no live signer python runs
L=/var/tmp/lane-nine/autosign-timer.log
last=$(grep -aE '^== .*round [0-9]+ (ready|done)' $L | tail -1)
[[ "$last" == *" done"* ]] || exit 1
pgrep -f '^python3 /var/tmp/lane-nine/autosign-l9\.py' >/dev/null && exit 1
exit 0
