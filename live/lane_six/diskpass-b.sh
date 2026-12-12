# L6 worker_b disk passes (observer direction 23:21 AEDT, XO URGENT 12:2xZ). Runs ON worker_b.
set -u; B=/home/builder; fr() { df -BG --output=avail $B | tail -1 | tr -d ' G'; }
busy() { local m f=/tmp/l6dp-ps.$$; for p in $(pgrep -u builder); do echo "$p $(readlink /proc/$p/cwd 2>/dev/null) $(tr '\0' ' ' </proc/$p/cmdline 2>/dev/null)"; done > $f 2>/dev/null; m=$(grep "review_lane-$1/" $f | grep -v " grep \| tr \| readlink " | head -n 2); rm -f $f; [ -n "$m" ] && { echo "BUSY-BY $1: ${m:0:200}"; return 0; }; return 1; }
P1="1 2 2h 2l 2o l v"; P2="1 2 l v"
echo "PASS0 $(date -u +%TZ) free=$(fr)G"
for s in $P1; do d=$B/review_lane-$s; t=$d/remote-target-l6; [ -d $t ] || continue; busy $s && { echo "SKIP $s busy"; continue; }
  ls -d $t/*/incremental >/dev/null 2>&1 || continue
  flock -n -E 75 $d/remote-target-l6.buildlock -c "rm -rf $t/*/incremental" ; echo "INCR $s rc=$?"; done
echo "PASS1 $(date -u +%TZ) free=$(fr)G"
for s in $P2; do d=$B/review_lane-$s; t=$d/remote-target-l6; [ -d $t ] || continue; busy $s && { echo "SKIP $s busy"; continue; }
  flock -n -E 75 $d/remote-target-l6.buildlock -c "find $t -mindepth 1 -delete" ; echo "TARGET $s rc=$? free=$(fr)G"; done
echo "PASS2 $(date -u +%TZ) free=$(fr)G"
