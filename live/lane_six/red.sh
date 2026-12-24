#!/bin/bash
# L6 24 Dec: red.sh <tag prefix> ...: red steps and their first failure lines, never the command text.
for t in "$@"; do bash /tmp/lane_six/rlog.sh "f=\$(ls -t $t*.log | head -1); echo \"## \$f\"; grep -E '^== rc=[1-9]' \$f; grep -avE 'l6o|l6m|REMOTE-RUN' \$f | awk 'length(\$0)<900' | grep -aE -A5 '^ *(FAIL|TIMEOUT|SIGABRT) +\\[|panicked at|^Diff in|assertion' | cut -c1-260 | awk '!s[\$0]++' | head -36"; done
