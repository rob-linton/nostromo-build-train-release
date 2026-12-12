# L6 worker_b disk passes (observer direction 23:21 AEDT, XO URGENT 12:2xZ). Runs ON worker_b.
set -u; B=/home/builder; fr() { df -BG --output=avail $B | tail -1 | tr -d ' G'; }
busy() { local m; m=$(for p in $(pgrep -u builder); do [ "$p" = "$$" ] && continue; echo "$p $(readlink /proc/$p/cwd 2>/dev/null) $(tr '\0' ' ' </proc/$p/cmdline 2>/dev/null)"; done 2>/dev/null | grep "review_lane-$1/" | grep -v "pgrep\|diskpass" | head -n 2); [ -n "$m" ] && { echo "BUSY-BY $1: ${m:0:200}"; return 0; }; return 1; }
P1="0 2 2h 2l 2o b c d-d d e-e e f g h i j k l v"; P2="2 l v b c d-d d e-e e f g h i j k"
echo "PASS0 $(date -u +%TZ) free=$(fr)G"
for s in $P1; do d=$B/review_lane-$s; t=$d/remote-target-l6; [ -d $t ] || continue; busy $s && { echo "SKIP $s busy"; continue; }
  ls -d $t/*/incremental >/dev/null 2>&1 || continue
  flock -n -E 75 $d/remote-target-l6.buildlock -c "rm -rf $t/*/incremental" ; echo "INCR $s rc=$?"; done
echo "PASS1 $(date -u +%TZ) free=$(fr)G"
for s in $P2; do d=$B/review_lane-$s; t=$d/remote-target-l6; [ -d $t ] || continue; busy $s && { echo "SKIP $s busy"; continue; }
  flock -n -E 75 $d/remote-target-l6.buildlock -c "find $t -mindepth 1 -delete" ; echo "TARGET $s rc=$? free=$(fr)G"; done
echo "PASS2 $(date -u +%TZ) free=$(fr)G"
