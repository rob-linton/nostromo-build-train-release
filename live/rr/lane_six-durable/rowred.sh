#!/bin/bash
# L6: rowred.sh <log name> [n]: fail/panic/error lines of one row log, script echo lines dropped, 240 chars wide.
bash /tmp/lane_six/rlog.sh "grep -avE 'cmd=bash|l6o\\.\\$\\$|^grep ' $1 | grep -aE -A6 '(FAIL|TIMEOUT) +\\[|panicked at|^error|PLACE|\\[E\\]|^== rc=[1-9]|^ *(left|right):' | cut -c1-240 | awk '!s[\$0]++' | head -${2:-30}"
