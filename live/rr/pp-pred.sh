#!/bin/bash
# pp-pred.sh <last-tags-file>: L6 2 Dec (XO ruling 05:17, observer direction delegated by the Captain): before a new release
# pre-proof launches for a branch, settle its predecessors. A predecessor that ENDED is dropped; one still QUEUED is
# cancelled (ec2-cancel-queued.sh refuses a started job); one that STARTED runs to its end: never stopped. Exit 0 = clear
# to launch (the file is emptied); exit 3 = a predecessor is running (the file is kept; launch nothing, leave the tip out
# of pp-loop.state so the next round retries). Seams for the test: PP_POLL, PP_CANCEL, PP_ALIVE.
# XO 2 Dec (M1, directive 1): a predecessor with no DETACHED-END is dropped as DEAD only on positive proof: its log has not
# grown for PP_DEAD_S (1800) s AND no process on the host holds it as fd1 (pp-alive.sh). Never on a missing reading alone.
set -u; L=$1; POLL=${PP_POLL:-bash /var/tmp/example-lane/rr/poll-detached.sh}; CANCEL=${PP_CANCEL:-bash /var/tmp/example-lane/rr/ec2-cancel-queued.sh}; ALIVE=${PP_ALIVE:-bash /var/tmp/example-lane/rr/pp-alive.sh}; DEAD_S=${PP_DEAD_S:-1800}
[ -s "$L" ] || exit 0
running=""
for t in $(cat "$L"); do
  e=$(timeout 90 $POLL "$t" 5 2>/dev/null); erc=$?
  [ $erc = 1 ] && [ -z "$e" ] && { echo "PRED-NOLOG $t (no log on the host: never launched, dropped)"; continue; }
  case "$e" in *DETACHED-END*) echo "PRED-ENDED $t";; *)
    if [ -n "${PP_CANCEL_ONLY:-}" ] && [ "${t#"$PP_CANCEL_ONLY"}" = "$t" ]; then a=$(timeout 90 $ALIVE "$t" 2>/dev/null); set -f; set -- $a; set +f
      if [ "$#" = 4 ] && [ "$1" = AGE ] && [ "$3" = LIVE ] && [ "$4" = 0 ] && [ "$2" -ge "$DEAD_S" ] 2>/dev/null; then echo "PRED-DEAD $t (log idle ${2}s, no live process: dropped)"
      else running="$running $t"; echo "PRED-KEEP $t (not cancelled here: PP_CANCEL_ONLY=$PP_CANCEL_ONLY; unfinished, holds)"; fi
    elif $CANCEL "$t" >/dev/null 2>&1; then echo "CANCEL-SUPERSEDED $t"; else
      a=$(timeout 90 $ALIVE "$t" 2>/dev/null); set -f; set -- $a; set +f
      if [ "$#" = 4 ] && [ "$1" = AGE ] && [ "$3" = LIVE ] && [ "$4" = 0 ] && [ "$2" -ge "$DEAD_S" ] 2>/dev/null; then echo "PRED-DEAD $t (log idle ${2}s, no live process: dropped)"
      else running="$running $t"; echo "PRED-RUNNING $t (runs to its end; ${a:-alive-probe gave nothing})"; fi
    fi;; esac
done
[ -n "$running" ] && exit 3
: > "$L"; exit 0
