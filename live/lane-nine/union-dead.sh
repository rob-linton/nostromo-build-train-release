#!/bin/bash
# union-dead.sh <tag>: LIVE | ENDED | DEAD | NOLOG | UNKNOWN for a union row (XO ruling on review M2, 2 Dec 08:4x).
# ENDED: its log has DETACHED-END. LIVE: a process on its host has the row's log as fd1 (the queue waiter or the running job),
# or its log grew in the last UNION_DEAD_QUIET_S (600 s). DEAD: positive proof only: the log exists, no process holds it and it
# has not grown for 600 s. NOLOG: no log on that host (NOT proof of death: callers never relaunch on it). UNKNOWN: host unread.
# L9 2 Dec 16:5xZ (XO MAJOR: three live unions stopped): the host comes from slotpick's host_of map; two-letter worker_a slots
# 1b-1e used to fall through to worker_b, read NOLOG there, and were relaunched (#85184 1b, #85300 1c, #85322 1d).
set -u; tag=${1:?tag}
case "${tag##*-}" in h|i|j|k|p|q|r|s|x|y|z|a|b|c|d|e|f|g|1b|1c|1d|1e) H=worker_a;; l|m|n|o|t|u|v|w|[0-9]|2[b-o]) H=worker_b;;
  3[a-x]) echo UNKNOWN; exit 0;; *) echo UNKNOWN; exit 0;; esac
Q=${UNION_DEAD_QUIET_S:-600}
o=$(timeout 60 bash ${UNION_BH:-/var/tmp/lane-fleet/bh.sh} $H run "L=\$HOME/review_lane/detached/$tag.log; [ -f \$L ] || { echo NOLOG; exit 0; }
  grep -q '^DETACHED-END' \$L && { echo ENDED; exit 0; }
  for f in /proc/[0-9]*/fd/1; do [ \"\$(readlink \$f 2>/dev/null)\" = \"\$L\" ] && { echo LIVE; exit 0; }; done
  [ \$(( \$(date +%s) - \$(stat -c %Y \$L) )) -lt $Q ] && { echo LIVE; exit 0; }; echo DEAD" 2>/dev/null </dev/null | grep -m1 -xE 'LIVE|ENDED|DEAD|NOLOG')
echo "${o:-UNKNOWN}"
