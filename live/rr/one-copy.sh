#!/bin/bash
# one-copy.sh: Program D (MASTER_PLAN §1D), D-3 one copy and D-2 graceful stop. Two ways to use it, one lock:
#
#   runner:  one-copy.sh <loop> <command...>     (a train unit's ExecStart)
#   guard:   . one-copy.sh <loop> "$@"           (first line of a loop script, so a hand run by habit is refused too)
#
# Lock: `flock -n` on the fixed file <TRAIN_LOOP_LOCK_DIR>/<loop>.lock (never mkdir or pgrep). The flock process holds it
# with -o, so the lock fd is closed before the loop runs: a row, waiter or runner the loop starts never keeps the lock.
# A second copy prints one LOOP-ALREADY-RUNNING line (with the holder's pid) to stderr and exits 75.
# The loop's own exit code passes through unchanged (5 = a cap, 2/7 = a stop that a person reads first).
#
# Graceful stop (runner only): on SIGTERM (systemd stop, KillMode=mixed sends it to this process alone) the runner waits
# until the loop is BETWEEN ROUNDS, then TERMs the loop. Between rounds = every process under the loop is a bash/sh or a
# `sleep`, with at least one sleep (a shell loop in its `sleep N`), or the loop has no children and sleeps itself
# (/proc/<pid>/wchan names nanosleep: python time.sleep). It waits at most TRAIN_STOP_WAIT_S (default 600) and then TERMs
# anyway; the unit's TimeoutStopSec must be longer. A stop by this route exits 0.
#
# Plain English: whoever starts a loop first owns it until it exits; every other start is refused with a line saying who
# holds it; and a service stop lets the round in progress finish before the loop is ended.
_oc_dir=${TRAIN_LOOP_LOCK_DIR:-/var/tmp/example-lane/rr/loop-locks}
_oc_name=${1:?loop name}; shift
case "$_oc_name" in *[!a-z0-9-]*|'') echo "ONE-COPY bad loop name '$_oc_name' (a-z 0-9 -)" >&2; exit 2;; esac
_oc_lock=$_oc_dir/$_oc_name.lock

_oc_tree() { local k; for k in $(cat /proc/"$1"/task/*/children 2>/dev/null); do echo "$k"; _oc_tree "$k"; done; }
_oc_between() {   # _oc_between <loop pid>: 0 when the loop is between rounds
  local t c n=0; t=$(_oc_tree "$1")
  for c in $t; do case "$(cat /proc/"$c"/comm 2>/dev/null)" in sleep) n=$((n + 1));; bash|sh|'') ;; *) return 1;; esac; done
  [ $n -gt 0 ] && return 0
  [ -z "$t" ] && grep -q nanosleep /proc/"$1"/wchan 2>/dev/null
}
_oc_stop() {
  local lp end; lp=$(cat "$_oc_lock.pid" 2>/dev/null); end=$(( $(date +%s) + ${TRAIN_STOP_WAIT_S:-600} ))
  echo "ONE-COPY $_oc_name: stop asked; waiting for the loop (pid ${lp:-?}) to be between rounds" >&2
  while [ -n "$lp" ] && [ -d /proc/"$lp" ] && [ "$(date +%s)" -lt $end ]; do _oc_between "$lp" && break; sleep 1; done
  [ -n "$lp" ] && [ -d /proc/"$lp" ] && { _oc_between "$lp" && w="between rounds" || w="wait cap reached, mid-round"; \
    echo "ONE-COPY $_oc_name: TERM loop pid $lp ($w)" >&2; kill -TERM "$lp" 2>/dev/null; }
  _oc_stopped=1
}
_oc_run() {   # _oc_run <command...>: run it under the lock; refused = 75
  mkdir -p "$_oc_dir" || exit 2
  _oc_stopped=0
  trap _oc_stop TERM
  TRAIN_LOOP_HELD=$_oc_name flock -n -o -E 75 "$_oc_lock" bash -c 'echo $$ > "$0.pid"; exec "$@"' "$_oc_lock" "$@" &
  local cp=$! rc
  while :; do wait $cp; rc=$?; [ -d /proc/$cp ] || break; done   # a trapped TERM interrupts wait: wait again
  trap - TERM
  if [ $rc = 75 ]; then
    echo "LOOP-ALREADY-RUNNING $_oc_name: another copy holds $_oc_lock (pid $(cat "$_oc_lock.pid" 2>/dev/null || echo ?)); this copy exits 75" >&2
  fi
  [ $_oc_stopped = 1 ] && { echo "ONE-COPY $_oc_name: stopped (loop rc $rc)" >&2; return 0; }
  return $rc
}
if [ "${BASH_SOURCE[0]}" != "$0" ]; then
  # guard mode (sourced): already under this loop's lock (started by the runner) -> carry on; else re-run the caller under it
  if [ "${TRAIN_LOOP_HELD:-}" != "$_oc_name" ]; then _oc_run bash "$0" "$@"; exit $?; fi
  unset _oc_dir _oc_name _oc_lock; unset -f _oc_run _oc_stop _oc_between _oc_tree
else
  [ $# -gt 0 ] || { echo "usage: one-copy.sh <loop> <command...>" >&2; exit 2; }
  _oc_run "$@"; exit $?
fi
