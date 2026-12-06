#!/bin/bash
# autocover-idle.sh [--wait SECS]: L6 3 Dec (XO install (2)). Prints IDLE (exit 0) when no autocover pass is running, else BUSY
# <pid> (exit 1); --wait polls every 1 s up to SECS for IDLE. A pass is a process whose argv is EXACTLY `bash <autocover.sh>`
# (the child of autocover-loop.sh's `timeout 600 bash ...`), read from /proc/<pid>/cmdline. It never uses pgrep -f: that matched
# the caller's own `bash -c '... rr/autocover.sh ...'` line and the 22:23Z install guard timed out instead of guarding.
# Fixture hook: AUTOCOVER_IDLE_PATH (the script path to look for).
P=${AUTOCOVER_IDLE_PATH:-/var/tmp/example-lane/rr/autocover.sh}
busy() { local f a; for f in /proc/[0-9]*/cmdline; do { mapfile -d '' -t a < "$f"; } 2>/dev/null || continue
    [ ${#a[@]} = 2 ] && [ "${a[1]}" = "$P" ] || continue
    case "${a[0]}" in bash|/bin/bash|/usr/bin/bash) f=${f#/proc/}; echo "${f%/cmdline}"; return 0;; esac; done; return 1; }
w=0; [ "${1:-}" = --wait ] && w=${2:?secs}; end=$(( $(date +%s) + w ))
while :; do p=$(busy) || { echo IDLE; exit 0; }; [ $(date +%s) -ge $end ] && { echo "BUSY $p"; exit 1; }; sleep 1; done
