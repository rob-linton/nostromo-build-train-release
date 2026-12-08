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
# Observer direction 21:10:46 AEDT (via XO): never start a pass while the 1-min load is above 80, re-check before every
# measurement and stop the pass if it crosses 80; every du runs alone under ionice -c3 nice -n19.
LOADMAX=${LOADMAX:-80}
load_ok() { awk -v m="$LOADMAX" '{exit !($1 <= m)}' /proc/loadavg; }
load_ok || { echo "RECLAIM SKIP-LOAD load1=$(cut -d' ' -f1 /proc/loadavg) > $LOADMAX: no pass; free/pct:$(free)"; exit 0; }
busy_lock() { grep -q '^\(HOLDER\|WAITING\)' "$1" 2>/dev/null; }
MIN_G=${MIN_G:-40}
AUTO=0
if [ $# -eq 0 ]; then
  # Auto (fixed 10:3xZ: sizing every idle slot first ran past the pass timeout and moved nothing): list the slots whose
  # lock is idle now, no du here; each is sized and judged ONE at a time in the loop below (targets >= MIN_G GB only).
  AUTO=1
  set -- $(for d in "$HOME"/review_lane-*/remote-target-l6; do [ -d "$d" ] || continue; s=${d%/remote-target-l6}; x=${s##*/review_lane-}
    X=$(echo "$x" | tr a-z A-Z); f=$HOME/locks/BUILD-VM-IN-USE-$X.lock; [ -f "$f" ] || continue; busy_lock "$f" || echo "$x"; done)
  echo "auto: idle slots now: ${*:-none} (each sized in turn; >= ${MIN_G}G reclaimed)"
fi
moved=()
for x in "$@"; do
  d=$HOME/review_lane-$x; X=$(echo "$x" | tr a-z A-Z); f=$HOME/locks/BUILD-VM-IN-USE-$X.lock
  [ -d "$d/remote-target-l6" ] || { echo "$x: no remote-target-l6, skip"; continue; }
  [ -f "$f" ] || { echo "$x: no lock file, skip"; continue; }
  busy_lock "$f" && { echo "$x: SKIP lock busy"; continue; }
  hit=""
  for p in /proc/[0-9]*; do
    c=$( { tr '\0' ' ' < "$p/cmdline"; } 2>/dev/null); w=$(readlink "$p/cwd" 2>/dev/null)
    e=$( { tr '\0' '\n' < "$p/environ"; } 2>/dev/null | grep -m1 '^CARGO_TARGET_DIR=')
    case "$c|$w/|$e/" in *"review_lane-$x/"*) hit=${p#/proc/}; break;; esac
  done
  [ -n "$hit" ] && { echo "$x: SKIP in use by pid $hit"; continue; }
  busy_lock "$f" && { echo "$x: SKIP lock turned busy"; continue; }
  load_ok || { echo "RECLAIM STOP-LOAD load1=$(cut -d' ' -f1 /proc/loadavg) > $LOADMAX before $x"; break; }
  sz=$(timeout 120 ionice -c3 nice -n19 du -sBG --apparent-size "$d/remote-target-l6" 2>/dev/null | cut -f1)
  if [ "$AUTO" = 1 ]; then g=${sz%G}; { [ -n "$g" ] && [ "$g" -ge "$MIN_G" ]; } || { echo "$x: small or unread (${sz:-?}), skip"; continue; }; fi
  if [ "$MODE" = delete ]; then
    mv "$d/remote-target-l6" "$d/remote-target-l6.reclaim-$TS" && { moved+=("$d/remote-target-l6.reclaim-$TS"); echo "$x: MOVED aside ($sz)"; }
  else echo "$x: WOULD reclaim remote-target-l6 ($sz)"; fi
done
[ "$MODE" = delete ] || { echo "RECLAIM DRY END free/pct:$(free)"; exit 0; }
for m in "${moved[@]}"; do ionice -c3 nice -n 19 rm -rf -- "$m"; echo "deleted $m; free/pct:$(free)"; done
echo "RECLAIM DONE $(date -u +%TZ) free/pct:$(free)"
