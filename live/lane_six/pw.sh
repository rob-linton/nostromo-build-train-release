#!/bin/bash
# pw.sh <seconds<=200> <stem-sha8>... : waits until one of these rows writes a new "== rc=" or DETACHED-END line, then prints what is new since the last call. L6 27 Dec
S=$1; shift; Q=/tmp/lane_six/pw.last; touch $Q; e=$(( $(date +%s)+S ))
while :; do bash /tmp/lane_six/rlog.sh "for t in $*; do for f in \$t-*.log; do [ -f \$f ] && grep -aE '^== rc=[0-9]+ T:|^DETACHED-END' \$f | sort -u | sed \"s/^/\$f /\"; done; done" 2>/dev/null | grep -E '^l' | sort -u > /tmp/lane_six/pw.now
 n=$(grep -vxFf $Q /tmp/lane_six/pw.now | grep -v '^$'); [ -n "$n" ] && { echo "$n" | cut -c1-180; cat /tmp/lane_six/pw.now $Q | sort -u > $Q.n; mv $Q.n $Q; break; }; [ $(date +%s) -ge $e ] && { echo NOTHING-NEW; break; }; sleep 15; done; date; git -C /home/reviewer/src/sample_project6 fetch -q --no-write-fetch-head origin +refs/heads/main:refs/l6o/mainnow; git -C /home/reviewer/src/sample_project6 log -4 --format='%h %cd %s' --date=format:%H:%M refs/l6o/mainnow | cut -c1-110
