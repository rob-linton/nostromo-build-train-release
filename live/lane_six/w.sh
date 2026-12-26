#!/bin/bash
# w.sh <tag> <secs>: wait until the row prints a new "== rc" line or ends (bounded). L6
bash /tmp/lane_six/rlog.sh "f=~/review_lane/detached/$1.log; n=\$(grep -ac '^== rc' \$f); for i in \$(seq 1 $(( ${2:-80}/5 ))); do [ \$(grep -ac '^== rc' \$f) != \$n ] && break; grep -aq '^DETACHED-END' \$f && break; sleep 5; done; grep -aE '^== rc|^DETACHED-END' \$f | tail -2; grep -a '^test ' /tmp/l6o.2227961 2>/dev/null | wc -l"
