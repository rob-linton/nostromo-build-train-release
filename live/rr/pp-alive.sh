#!/bin/bash
# pp-alive.sh <tag>: L6 2 Dec (XO M1 ruling): on the tag's host, print "AGE <seconds since the detached log last grew> LIVE <0|1>"
# (LIVE 1 when any process holds ~/review_lane/detached/<tag>.log as fd1), or NOLOG. Read-only. Prints nothing when it cannot look.
set -u; t=${1:?tag}; case "$t" in *[!A-Za-z0-9._-]*) exit 2;; esac
L6CMD='f=$HOME/review_lane/detached/'"$t"'.log; [ -f "$f" ] || { echo NOLOG; exit 0; }; f=$(readlink -f "$f"); age=$(( $(date +%s) - $(stat -c %Y "$f") )); live=0; for p in /proc/[0-9]*; do [ "$(readlink -f $p/fd/1 2>/dev/null)" = "$f" ] && { live=1; break; }; done; echo "AGE $age LIVE $live"' bash /var/tmp/example-lane/rr/rcmd-l6.sh "$t" 2>/dev/null | grep -E '^(AGE [0-9]+ LIVE [01]|NOLOG)$' | tail -n 1
