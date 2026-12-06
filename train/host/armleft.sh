#!/bin/bash
# armleft.sh list|end [min-age-s]: runs ON a build host. Leftover processes of FINISHED check arms.
# An arm runs in its own session on the host (the executor l6-docsgate-exec-par.py <worktree> ...). Some gates start a
# helper (scripts/lib/sampleci-stub-appliance.py) that outlives the gate; when the arm ends the helper is left as an orphan
# (parent 1) in the arm's old session and process group, for days. No file records an arm's group, so the group is read
# from the leftover itself and checked: a session counts as a finished arm's only when EVERY process in it
#   - has parent 1 (nothing of the arm is alive above it),
#   - has its working directory under ~/gatearm/wt-<PR>-par,
#   - is older than min-age-s (default 7200),
# and NO arm executor is running in that worktree now (a running arm shares the worktree: its helpers are not leftovers).
# list prints one line per such session. end sends TERM to the session's process GROUP (never to a pid picked by a
# pattern), waits up to 20 s, then KILLs what is left of the group, and prints what it did. Nothing else is touched.
set -u; mode=${1:-list}; MIN=${2:-7200}; G=$HOME/gatearm
for sid in $(ps -eo sid=,ppid=,etimes=,args= | awk -v m="$MIN" '$2 == 1 && $3 > m && $0 ~ /gatearm\/wt-[0-9]+-par\// {print $1}' | sort -un); do
  ok=1; wt=; n=0; oldest=0; names=
  while read -r pid ppid pgid et comm; do
    n=$((n + 1)); cwd=$(readlink /proc/$pid/cwd 2>/dev/null)
    case "$cwd" in "$G"/wt-[0-9]*-par|"$G"/wt-[0-9]*-par/*) w=${cwd#$G/}; w=$G/${w%%/*};; *) ok=0; break;; esac
    [ "$ppid" = 1 ] && [ "$pgid" = "$sid" ] && [ "$et" -gt "$MIN" ] || { ok=0; break; }
    [ -z "$wt" ] && wt=$w; [ "$w" = "$wt" ] || { ok=0; break; }
    [ "$et" -gt "$oldest" ] && oldest=$et; names="$names $comm($pid)"
  done < <(ps -o pid=,ppid=,pgid=,etimes=,comm= --sid "$sid")   # no -e here: with -e ps lists every process
  [ $ok = 1 ] && [ $n -gt 0 ] || continue
  if pgrep -f "docsgate-exec(-par)?\.py $wt " >/dev/null 2>&1; then echo "SKIP session $sid $wt: an arm is running in that worktree now ($n process(es) left alone)"; continue; fi
  if [ "$mode" != end ]; then echo "LEFTOVER session/group $sid ${wt##*/} processes $n oldest $((oldest / 3600)) h:$names"; continue; fi
  kill -TERM -- -"$sid" 2>/dev/null; w=0; while kill -0 -- -"$sid" 2>/dev/null && [ $w -lt 20 ]; do sleep 1; w=$((w + 1)); done
  if kill -0 -- -"$sid" 2>/dev/null; then kill -KILL -- -"$sid" 2>/dev/null; how="KILLED after ${w}s"; else how="exited after ${w}s on TERM"; fi
  echo "ENDED group $sid ${wt##*/} processes $n oldest $((oldest / 3600)) h: $how"
done; echo "ARMLEFT-$mode done $(hostname) $(date -u +%TZ)"
