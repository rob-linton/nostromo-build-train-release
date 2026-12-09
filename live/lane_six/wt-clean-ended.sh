#!/bin/bash
# wt-clean-ended.sh (L6 9 Dec, XO DISK order): runs ON a build host (stdin script). Removes ~/gatearm arm worktrees
# (wt-<PR>-par and the old wt-<PR> form only) whose arm has ENDED: no process has its cwd under the worktree, none names it
# on its command line, no remote-arm script is running for that PR, and the worktree was not touched in the last 20 min.
# DRY=1 lists only. Prints one line per worktree and a total.
set -u; DRY=${DRY:-0}; cd ~/sample_project || exit 2; G=~/gatearm; now=$(date +%s); rm_n=0; keep_n=0; freed=0
live_cwds=$(for p in /proc/[0-9]*; do readlink $p/cwd 2>/dev/null; done | grep -o "$G/wt-[^/]*" | sort -u)
live_cmds=$(ps -eo args= | grep -v -e grep -e "ps -eo" | grep -o -E "gatearm/wt-[^/ ]*|bash -s -- [0-9]+ " | sort -u)
for W in $G/wt-*; do b=${W##*/}
  l1=$(cut -d" " -f1 /proc/loadavg); [ "${l1%%.*}" -ge 75 ] && { echo "STOP-LOAD load1=$l1 at $b"; break; }
  [[ $b =~ ^wt-([0-9]+)(-par)?$ ]] || { echo "KEEP $b not an arm worktree"; keep_n=$((keep_n+1)); continue; }
  n=${BASH_REMATCH[1]}
  grep -qxF "$W" <<< "$live_cwds" && { echo "KEEP $b live cwd"; keep_n=$((keep_n+1)); continue; }
  grep -qE "gatearm/$b\$|bash -s -- $n \$" <<< "$live_cmds" && { echo "KEEP $b live arm process"; keep_n=$((keep_n+1)); continue; }
  m=$(stat -c %Y "$W" "$W/.git" 2>/dev/null | sort -n | tail -1); [ $((now - ${m:-0})) -lt 1200 ] && { echo "KEEP $b touched <20m"; keep_n=$((keep_n+1)); continue; }
  # re-check right before removal (an arm may have started meanwhile)
  ps -eo args= | grep -v -e grep -e "ps -eo" | grep -qE "bash -s -- $n |gatearm/$b( |/|\$)" && { echo "KEEP $b arm started"; keep_n=$((keep_n+1)); continue; }
  if [ "$DRY" = 1 ]; then echo "WOULD-RM $b"; rm_n=$((rm_n+1)); continue; fi
  git worktree remove --force "$W" 2>/dev/null || rm -rf --one-file-system "$W"
  [ -e "$W" ] && echo "RM-FAIL $b" || { echo "RM $b"; rm_n=$((rm_n+1)); }
done
git worktree prune 2>/dev/null
echo "TOTAL removed=$rm_n kept=$keep_n dry=$DRY free=$(df -BG / | tail -1 | awk '{print $4}')"
