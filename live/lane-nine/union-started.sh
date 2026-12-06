#!/bin/bash
# union-started.sh <tag> (L9 3 Dec ~03:5xZ, XO MAJOR: the dead-pending cap killed two LIVE chain unions mid-run, #85387 and #85412,
# because it measured age from LAUNCH, queue wait included). Prints one line:
#   STARTED <epoch>  the row has a REMOTE-RUN START; <epoch> is its start time, read from the worktree path's suffix
#                    (remote-wt/<sha40>-<epoch>, written by the launcher at start; checked 3 Dec: -1796267918 = 03:18:38Z for
#                    l9unionc15387-0d28ac6f-0, -1796267142 = 03:05:42Z for l9unionc15412-e54c5346-2)
#   QUEUED           the log exists and has no REMOTE-RUN START (still waiting in its slot queue)
#   UNKNOWN          no log, the host is unreadable, or a START with no readable epoch (callers never stop on UNKNOWN)
set -u; tag=${1:?tag}
case "${tag##*-}" in h|i|j|k|p|q|r|s|x|y|z|a|b|c|d|e|f|g|1b|1c|1d|1e) H=worker_a;; l|m|n|o|t|u|v|w|[0-9]|2[b-g]) H=worker_b;;
  *) echo UNKNOWN; exit 0;; esac
o=$(timeout 60 bash ${UNION_BH:-/var/tmp/lane-fleet/bh.sh} $H run "L=\$HOME/review_lane/detached/$tag.log; [ -f \$L ] || { echo UNKNOWN; exit 0; }
  s=\$(grep -m1 '^REMOTE-RUN START' \$L) || { echo QUEUED; exit 0; }
  e=\$(grep -oE 'worktree=[^ ]*/remote-wt/[0-9a-f]{40}-[0-9]{10}( |\$)' <<< \"\$s\" | grep -oE '[0-9]{10}' | tail -n 1)
  [ -n \"\$e\" ] && echo \"STARTED \$e\" || echo UNKNOWN" 2>/dev/null </dev/null | grep -m1 -E '^(STARTED [0-9]{10}|QUEUED|UNKNOWN)$')
echo "${o:-UNKNOWN}"
