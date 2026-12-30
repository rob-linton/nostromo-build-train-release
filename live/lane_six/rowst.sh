#!/bin/bash
# rowst.sh "<tag globs>" : per row: step codes, summaries, red lines (short)
bash /tmp/lane_six/rlog.sh "cd ~/review_lane/detached; for f in $(for t in $1; do printf '%s*.log ' $t; done); do echo \"# \$f\"; cut -c1-150 \$f | grep -avE 'RAMPG|l6o' | grep -aE '^== rc=|^STEPS-RED|^ +Summary|tests passed|^test result: .* [1-9][0-9]* passed|^ +FAIL|^DETACHED-END|^error' | sort | uniq -c | cut -c1-140; done"
