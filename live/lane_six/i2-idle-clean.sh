#!/bin/bash
# i2-idle-clean.sh (L6 9 Dec 03:0xZ; XO GO, Captain's standing order: clean idle targets when disk is tight). Runs ON worker_b
# via stdin, niced by the caller. SLOTS and RECENT (letters picked on the dev box in the last 10 min) are set by the caller in
# the first lines. For each slot in order (largest first), re-checked JUST BEFORE its removal:
#  (a) no process has its cwd or any open fd under the slot folder (/proc scan of cwd and fd links);
#  (b) no row assigned or starting: the slot's lock ~/locks/BUILD-VM-IN-USE-<X>.lock has no HOLDER/WAITING line, no row script
#      under ~/review_lane/detached without DETACHED-END names the slot folder, and the letter is not in RECENT.
# Then: one du -s of the target, rm -rf of the target ONLY (remote-target-l6), and a read-back of free space. Stops at 1600 GB free.
set -u; : "${SLOTS:?}"; RECENT=" ${RECENT:-} "
free() { df -BG --output=avail / | tail -n1 | tr -d ' G'; }
echo "START $(date -u +%TZ) free=$(free)G"
for x in $SLOTS; do d=$HOME/review_lane-$x; t=$d/remote-target-l6; [ -d "$t" ] || { echo "SKIP $x no target"; continue; }
  [ "$(free)" -ge 1600 ] && { echo "DONE free>=1600"; break; }
  case "$RECENT" in *" $x "*) echo "SKIP $x picked on the dev box in the last 10 min"; continue;; esac
  L=$HOME/locks/BUILD-VM-IN-USE-${x^^}.lock; [ -e "$L" ] && grep -qE '^(HOLDER|WAITING)' "$L" && { echo "SKIP $x lock has holder/waiter"; continue; }
  if grep -lE "review_lane-$x(/|\b)" $HOME/review_lane/detached/*.sh 2>/dev/null | while read -r f; do grep -q '^DETACHED-END' "${f%.sh}.log" 2>/dev/null || echo live; done | grep -q live; then echo "SKIP $x a row script without DETACHED-END names it"; continue; fi
  u=$(for p in /proc/[0-9]*; do readlink $p/cwd 2>/dev/null; ls -l $p/fd 2>/dev/null | awk '{print $NF}'; done | grep -c "^$d/")
  [ "$u" = 0 ] || { echo "SKIP $x $u cwd/fd under it"; continue; }
  s=$(du -sxBG "$t" 2>/dev/null | cut -f1); rm -rf -- "$t" && echo "REMOVED $x $s $t free=$(free)G $(date -u +%TZ)"
done; echo "END $(date -u +%TZ) free=$(free)G"
