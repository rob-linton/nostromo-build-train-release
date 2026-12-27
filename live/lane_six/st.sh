#!/bin/bash
# st.sh <tag prefix>...: steps with rc and counts, from .log only
bash /tmp/lane_six/rlog.sh "cd ~/review_lane/detached; for s in $*; do for f in \$(ls \$s*.log 2>/dev/null); do echo \"### \$(basename \$f .log) \$(grep -aoE '^DETACHED-END rc=[0-9]+ utc=.*' \$f | head -1)\"; grep -aE '^ +Summary \[|^test result:|^== rc=[0-9]+ T:' \$f | awk '/Summary|test result/{l=\$0;next}{sub(/^ +/,\"\",l); print \"  \" \$2, \$3, \"|\", substr(l,1,110); n++; if(\$2!=\"rc=0\") b++; l=\"\"} END{print \"  STEPS=\" n+0 \" NONZERO=\" b+0}'; done; done" | grep -v REMOTE-RUN | cut -c1-230
