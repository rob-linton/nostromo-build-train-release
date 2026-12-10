#!/bin/bash
# offload-clean.sh <keys-file> (L6, XO minute 10 Dec 08:3xZ; observer ruling; L9 no keeps 08:30Z).
# Oldest first. Per key: refuse odd names; re-check /proc/*/cwd and /proc/*/environ (skip the key if any process
# sits in or names it); then rm target/ and tmp/, git worktree remove --force the wt, drop refs/offload/<key>.
# out/ is kept. nice 19 + ionice idle. df before/after each batch of 20. Stops at the first error or surprise.
set -u
L=$1; R=$HOME/sample_project; i=0; b=0; skipped=0
av() { df -BG --output=avail "$HOME" | tail -n 1 | tr -d ' '; }
echo "START $(date -u +%TZ) avail=$(av) keys=$(wc -l < "$L")"
while read -r k; do
  case "$k" in ''|*/*|.*|*[!A-Za-z0-9._-]*) echo "UNEXPECTED bad-key '$k'"; exit 3;; esac
  if [ $((i % 20)) -eq 0 ]; then b=$((b + 1)); echo "BATCH $b BEFORE $(date -u +%TZ) avail=$(av)"; fi
  d=$HOME/offload/$k
  [ -d "$d" ] || { echo "UNEXPECTED missing $d"; exit 3; }
  hit=""
  for p in /proc/[0-9]*; do
    c=$(readlink "$p/cwd" 2>/dev/null) || c=""
    case "$c" in "$d"|"$d"/*) hit="$hit ${p#/proc/}"; continue;; esac
    if tr '\0' '\n' < "$p/environ" 2>/dev/null | grep -q -F "offload/$k"; then hit="$hit ${p#/proc/}"; fi
  done
  if [ -n "$hit" ]; then
    echo "SKIP-LIVE $k pids:$hit"; skipped=$((skipped + 1))
  else
    nice -n 19 ionice -c3 rm -rf --one-file-system "$d/target" "$d/tmp" || { echo "ERROR rm $k"; exit 4; }
    if [ -e "$d/wt" ]; then
      nice -n 19 ionice -c3 git -C "$R" worktree remove --force "$d/wt" || { echo "ERROR worktree-remove $k"; exit 5; }
    fi
    if git -C "$R" show-ref --verify -q "refs/offload/$k"; then
      git -C "$R" update-ref -d "refs/offload/$k" || { echo "ERROR update-ref $k"; exit 6; }
    else
      echo "NOTE no-ref $k"
    fi
    [ -d "$d/out" ] || echo "NOTE no-out $k"
    echo "DONE $k"
  fi
  i=$((i + 1))
  if [ $((i % 20)) -eq 0 ]; then echo "BATCH $b AFTER $(date -u +%TZ) avail=$(av)"; fi
done < "$L"
[ $((i % 20)) -ne 0 ] && echo "BATCH $b AFTER $(date -u +%TZ) avail=$(av)"
git -C "$R" worktree prune || { echo "ERROR prune"; exit 7; }
echo "END $(date -u +%TZ) processed=$i skipped=$skipped avail=$(av)"
