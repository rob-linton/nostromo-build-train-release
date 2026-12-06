#!/bin/bash
# offload-gates.sh (L9, S8.9 (d), XO GO 1 Dec): a drop-in for a lane's local gate runner (L4's run.sh shape) that runs
# the gates on a build host through offload.sh, and produces the SAME outputs as run.sh: one "<script> <args> rc=N" line
# per gate on stdout (in gates.txt order) and <logdir>/g-<name>.log per gate.
#
#   bash offload-gates.sh <worktree> <gates.txt> <logdir>
#
# gates.txt lines: "<script> <args|->" (python3 for *.py, else bash; timeout 1200 each), as run.sh reads them.
# - Gates that need an authenticated gh (GH_LOCAL_RX) run LOCALLY, after the offloaded ones (the hosts have no gh login).
# - The remote loop always exits 0 and reports each gate's own rc in its line, so offload.sh's exit code means only
#   "did the offload work". If it fails (75 = offload could not run or was refused, 255 = lost connection, or any rc
#   with no result lines), this prints "OFFLOAD-FAILED rc=N" and runs EVERY offloadable gate LOCALLY instead.
#   An offload failure therefore never yields a green: either each gate's rc line comes from a real run, or the gate
#   runs here.
set -uo pipefail
W=${1:?worktree}; G=${2:?gates.txt}; D=${3:?logdir}; OFF=/var/tmp/lane-nine/offload.sh
GH_LOCAL_RX='check-required-contexts-are-produced'
mkdir -p "$D"; cd "$W" || { echo "offload-gates: no worktree $W" >&2; exit 2; }
REM=$(grep -vE "$GH_LOCAL_RX" "$G" | grep -v '^\s*$'); LOC=$(grep -E "$GH_LOCAL_RX" "$G")
# the per-gate loop, identical to run.sh: name rule, interpreter rule, timeout 1200, "$s $a rc=$?" line
LOOP='while read -r s a; do [ -z "$s" ] && continue; [ "$a" = - ] && a=""
  n=$(basename "$s")$(echo "$a" | tr -c "a-z0-9" _); case "$s" in *.py) c="python3 $s $a";; *) c="bash $s $a";; esac
  timeout 1200 $c > "$LOGDIR/g-$n.log" 2>&1; echo "$s $a rc=$?"; done'
run_local() { LOGDIR="$D" bash -c "$LOOP" <<< "$1"; }
if [ -n "$REM" ]; then
  OUTF=$(mktemp); TMPO=$(mktemp -d)
  # the gate list travels inside the command (offload.sh runs the remote command with stdin closed)
  RCMD=$(printf 'LOGDIR=$OFFLOAD_OUT\n%s <<'"'"'L9GATES'"'"'\n%s\nL9GATES\nexit 0\n' "$LOOP" "$REM")
  bash "$OFF" run --out "$TMPO" -- bash -c "$RCMD" > "$OUTF" </dev/null; orc=$?
  want=$(printf '%s\n' "$REM" | wc -l); got=$(grep -cE ' rc=[0-9]+$' "$OUTF")
  if [ "$orc" = 0 ] && [ "$got" = "$want" ]; then cp -p "$TMPO"/g-*.log "$D"/ 2>/dev/null; cat "$OUTF"
  else echo "OFFLOAD-FAILED rc=$orc ($got of $want gate results came back): running the $want offloadable gates LOCALLY"
    run_local "$REM"; fi
  rm -rf "$OUTF" "$TMPO"
fi
[ -n "$LOC" ] && run_local "$LOC"
exit 0
