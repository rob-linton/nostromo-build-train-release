#!/bin/bash
# i2-sizes.sh (L6 9 Dec, XO URGENT disk order 1): runs ON worker_b via stdin, niced by the caller. ONE du at a time, never one per
# entry: the test DB folder, then each slot folder (depth 0), one after another. Marks each slot LIVE if any process has its cwd
# under it, or a row script without DETACHED-END names its remote-wt. Stops at load1 >= 75 (STOP-LOAD). Deletes nothing.
set -u; ld() { l1=$(cut -d" " -f1 /proc/loadavg); [ "${l1%%.*}" -lt 75 ] || { echo "STOP-LOAD load1=$l1 at $1"; exit 3; }; }
echo "START $(date -u +%TZ) free=$(df -BG --output=avail / | tail -n1 | tr -d ' ')"
cw=$(for p in /proc/[0-9]*; do readlink $p/cwd 2>/dev/null; done | grep -o "^$HOME/review_lane-[^/]*" | sort | uniq -c)
ld pg2; echo "SIZE $(du -sxBG $HOME/l6-pg2/data 2>/dev/null | cut -f1) $HOME/l6-pg2/data"
for d in $HOME/review_lane-*; do [ -d "$d" ] || continue; ld "$d"
  n=$(echo "$cw" | awk -v d="$d" '$2==d {print $1}'); tg=$(du -sxBG "$d/remote-target-l6" 2>/dev/null | cut -f1)
  new=$(find "$d/remote-target-l6" -maxdepth 2 -newermt "-3 hours" 2>/dev/null | head -n1)
  echo "SLOT $(du -sxBG "$d" 2>/dev/null | cut -f1) $d target=${tg:-none} cwd-procs=${n:-0} newer3h=$([ -n "$new" ] && echo yes || echo no)"; done
echo "END $(date -u +%TZ) free=$(df -BG --output=avail / | tail -n1 | tr -d ' ')"
