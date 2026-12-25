#!/bin/bash
# L6 26 Dec: red.sh <log glob in detached> [n]: the red facts of a row, without the step commands
bash /tmp/lane_six/rlog.sh "cd ~/review_lane/detached; for f in $1; do echo \"## \$f\"; grep -avE 'l6o\\.|l6fr=|l6r=' \$f | grep -aE '^== rc=[1-9]|^ *FAIL|panicked at|assertion|^ *left:|^ *right:|\\[E\\]|Expected:|Actual:|Which:|^error|error •|info •|SECURITY|DENY|ALLOW' -A${3:-1} | grep -av '^--' | cut -c1-${4:-520} | awk '!s[\$0]++' | head -n ${2:-24}; done"
