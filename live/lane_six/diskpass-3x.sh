# L6 worker_b idle-slot target reclaim (XO 19 Dec ~22:00Z). Runs ON worker_b. Slots 3b-3j only (idle since 16 Dec); l and o left alone.
set -u; B=/home/builder; fr() { df -BG --output=avail $B | tail -1 | tr -d ' G'; }
busy() { for p in $(pgrep -u builder); do readlink /proc/$p/cwd 2>/dev/null; tr '\0' ' ' </proc/$p/cmdline 2>/dev/null; echo; done | grep -v "grep -q review_lane" | grep -q "review_lane-$1/"; }
echo "PASS0 $(date -u +%TZ) free=$(fr)G"
for s in 3b 3c 3d 3e 3f 3g 3h 3i 3j; do d=$B/review_lane-$s; t=$d/remote-target-l6; [ -d $t ] || continue
  if busy $s; then echo "SKIP $s busy"; continue; fi
  flock -n -E 75 $d/remote-target-l6.buildlock -c "find $t -mindepth 1 -delete"; echo "TARGET $s rc=$? free=$(fr)G"; done
echo "PASS1 $(date -u +%TZ) free=$(fr)G"
