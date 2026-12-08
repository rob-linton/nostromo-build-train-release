#!/usr/bin/env bash
# L6 8 Dec ~10:0xZ (XO/observer direction 20:56:07 AEDT): reclaim worker_a disk from build folders of EMPTY slots only.
# Per slot, largest first: the slot lock must show no HOLDER/WAITING (read twice, before and after the in-use scan);
# no process may name the slot dir in its cmdline, cwd or CARGO_TARGET_DIR. Then ONLY remote-target-l6 is renamed aside
# (atomic; a row that picks the slot later builds a fresh target) and the renamed dirs are deleted at idle I/O priority.
# remote-clone and remote-wt are never touched. MODE=dry lists only.
set -u
MODE=${MODE:-dry}; TS=$(date -u +%Y%m%dT%H%M%SZ)
free() { df -BG --output=avail,pcent / | tail -n 1 | tr -s ' '; }
echo "RECLAIM START $TS mode=$MODE free/pct:$(free)"
busy_lock() { grep -q '^\(HOLDER\|WAITING\)' "$1" 2>/dev/null; }
moved=()
for x in "$@"; do
  d=$HOME/review_lane-$x; X=$(echo "$x" | tr a-z A-Z); f=$HOME/locks/BUILD-VM-IN-USE-$X.lock
  [ -d "$d/remote-target-l6" ] || { echo "$x: no remote-target-l6, skip"; continue; }
  [ -f "$f" ] || { echo "$x: no lock file, skip"; continue; }
  busy_lock "$f" && { echo "$x: SKIP lock busy"; continue; }
  hit=""
  for p in /proc/[0-9]*; do
    c=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null); w=$(readlink "$p/cwd" 2>/dev/null)
    e=$(tr '\0' '\n' < "$p/environ" 2>/dev/null | grep -m1 '^CARGO_TARGET_DIR=')
    case "$c|$w/|$e/" in *"review_lane-$x/"*) hit=${p#/proc/}; break;; esac
  done
  [ -n "$hit" ] && { echo "$x: SKIP in use by pid $hit"; continue; }
  busy_lock "$f" && { echo "$x: SKIP lock turned busy"; continue; }
  sz=$(du -sBG --apparent-size "$d/remote-target-l6" 2>/dev/null | cut -f1)
  if [ "$MODE" = delete ]; then
    mv "$d/remote-target-l6" "$d/remote-target-l6.reclaim-$TS" && { moved+=("$d/remote-target-l6.reclaim-$TS"); echo "$x: MOVED aside ($sz)"; }
  else echo "$x: WOULD reclaim remote-target-l6 ($sz)"; fi
done
[ "$MODE" = delete ] || { echo "RECLAIM DRY END free/pct:$(free)"; exit 0; }
for m in "${moved[@]}"; do ionice -c3 nice -n 19 rm -rf -- "$m"; echo "deleted $m; free/pct:$(free)"; done
echo "RECLAIM DONE $(date -u +%TZ) free/pct:$(free)"
