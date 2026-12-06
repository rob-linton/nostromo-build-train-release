#!/bin/bash
# rowres.sh <tagglob>...: print "== rc=" + DETACHED-END lines for matching detached logs on both hosts (read-only)
for h in worker_a worker_b; do timeout 90 bash /var/tmp/lane-fleet/bh.sh $h run "cd ~/review_lane/detached 2>/dev/null || exit 0; for g in $*; do for L in \$(ls \$g*.log 2>/dev/null); do e=\$(grep -a DETACHED-END \$L | tail -n1); echo \"\${L%.log} | \$(grep -a '^== rc=' \$L | sort -u | tr '\n' ' ') | \${e:-RUNNING}\"; done; done" 2>/dev/null | grep -a ' | '; done
