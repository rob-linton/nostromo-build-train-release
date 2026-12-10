#!/bin/bash
# cut-pure-waiters.sh <table> [GO]: XO 10 Dec 00:2xZ (observer direction delegated). <table> lines: "<PR> <head40> PURE|REAL ...".
# For each PURE head, find QUEUED slotpick waiters (rr/slotpick-waiters.tsv pids) that are L6 pick loops (their sleep child's
# L6_CALL names that PR and head) and are NOT a db upgrade-order or schema-eq row; DRY prints them; GO stops each between picks
# with stop-at-sleep.sh (never a running row: a started row has no pick loop in the waiters file). REAL heads untouched.
# Other fleets' waiters (no L6_CALL from a /tmp/lane_six launcher) are never touched.
set -u; T=$1; MODE=${2:-DRY}; W=${CUT_WAITERS:-/var/tmp/example-lane/rr/slotpick-waiters.tsv}
declare -A pure; while read -r p h k _; do [[ $p =~ ^[0-9]+$ && $h =~ ^[0-9a-f]{40}$ ]] || continue; [ "$k" = PURE ] && pure[$p]=$h; done < "$T"
echo "PURE heads: ${#pure[@]}  waiters before: $(wc -l < $W)"
n=0; k=0; ns=0; : > /tmp/lane_six/cut-pure.list; set -f
declare -A sl; while read -r cp pp cm; do [ "$cm" = sleep ] && sl[$pp]=$cp; done < <(ps -e -o pid=,ppid=,comm=)
while IFS=$'\t' read -r id cls enq seen pid lw hint; do
  [[ $pid =~ ^[0-9]+$ ]] || continue
  c=${sl[$pid]:-}; [ -n "$c" ] || { ns=$((ns+1)); continue; }
  e=$(tr '\0' '\n' < /proc/$c/environ 2>/dev/null | grep -m1 '^L6_CALL=') || continue
  set -- ${e#L6_CALL=} _ _ _; fn=$1; p=$2; h=$3
  [ -n "${pure[$p]:-}" ] || continue; [ "$h" = "${pure[$p]}" ] || continue
  if printf %s "$e" | grep -qE 'T:schema-equality|upgrade_order|upgrade-order'; then k=$((k+1)); echo "KEEP $pid $id"; continue; fi
  n=$((n+1)); echo "$pid $id" >> /tmp/lane_six/cut-pure.list; echo "CUT $pid $id ($fn)"
done < "$W"
echo "to-cut=$n kept-upgrade/schema=$k not-sleeping-now=$ns mode=$MODE"
[ "$MODE" = GO ] || exit 0
while read -r pid id; do ( bash /tmp/lane_six/stop-at-sleep.sh $pid > /tmp/lane_six/cut-pure-$pid.out 2>&1 ) & done < /tmp/lane_six/cut-pure.list; wait
grep -h . /tmp/lane_six/cut-pure-*.out | grep -c STOPPED | sed 's/^/STOPPED=/'; echo "waiters after: $(wc -l < $W)"
