#!/bin/bash
# L6 25 Dec: red.sh "<tag-glob> ..." : FAIL lines + panic texts, deduped, cut
for t in $1; do echo "=== $t"; bash /tmp/lane_six/rlog.sh "f=\$(ls -t ~/review_lane/detached/$t*.log | head -1); grep -avE 'RAMPG|^grep|^REMOTE-RUN START' \$f | grep -aE 'FAIL \[|\[E\]|^test .*FAILED|panicked at|left:|right:|Expected:|Actual:|Summary|^== rc=[1-9]|error(\[|:)' -A1 | grep -avE '^--|note: run' | sed -E 's#/home/builduser/[^ ]*/backend/#b/#g' | cut -c1-330 | awk '!s[\$0]++' | head -${2:-24}"; done
