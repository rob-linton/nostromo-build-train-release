#!/bin/bash
# gr.sh <tag prefix>...: only results of these rows (step rc, PASSED counts of reds, errors)
bash /tmp/lane_six/rlog.sh "cd ~/review_lane/detached; for s in $*; do for f in \$(ls \$s*.log 2>/dev/null); do echo \"### \$(basename \$f .log) \$(grep -aoE '^DETACHED-END rc=[0-9]+' \$f | head -1)\"; grep -aE '^== rc=[0-9]+ T:' \$f | sed -E 's/^== //' | awk '{if(\$1==\"rc=0\") g=g\" \"substr(\$2,3); else print \"  RED \"\$0} END{print \"  green:\" g}' | cut -c1-900; done; done"
