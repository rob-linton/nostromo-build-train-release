#!/bin/bash
# slotpick.sh (train v3 shim, 6 Dec 2026): the slot picker's name and interface, answered by the decision engine
# train/sched/pick.py. Same arguments, environment, control files, stdout, stderr and exit codes as rr/slotpick.sh
# (0 picked or nothing to pick, 3 no slot or paused, 4 held; 111 = the engine itself failed: nothing on stdout).
# It works when COPIED alone into another directory (the test suites do that): the engine is found by an absolute
# path, and the control files are looked up beside this copy ($(dirname "$0")), exactly as the bash picker does.
SCHED_V3_ENGINE=${SCHED_V3_ENGINE:-/home/reviewer/src/build-train/train/sched/pick.py}
exec </dev/null
SCHED_V3_DIR=$(dirname "$0") SCHED_V3_PPID=$PPID exec python3 -I -S "$SCHED_V3_ENGINE" "$@"
