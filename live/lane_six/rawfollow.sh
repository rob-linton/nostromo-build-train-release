#!/bin/bash
# rawfollow.sh <tag-h8> (L6 8 Dec): wait for "LAUNCHED <tag-h8> <ip> <slot>" in placements.log, then on that host wait for the step's
# /tmp/l6o.<pid> (cwd review_lane-<slot>/remote-wt/<sha8>*) and start a read-only follow into ~/review_lane/detached/<tag-h8>-<slot>.raw
# (tail -f --pid: holds the file open past the launcher's rm, last read when the step shell exits). Touches nothing in the row.
T=$1; S8=${T##*-}
for i in $(seq 1 1440); do L=$(grep -E "^\S+ LAUNCHED $T " /var/tmp/example-lane/rr/placements.log | tail -n 1); [ -n "$L" ] && break; sleep 15; done
[ -n "$L" ] || { echo "RAWFOLLOW-NOLAUNCH $T"; exit 0; }
IP=$(awk '{print $4}' <<< "$L"); SL=$(awk '{print $5}' <<< "$L"); case "$IP" in 198.51.100.66) h=worker_a;; *) h=worker_b;; esac
timeout 900 bash /var/tmp/lane-fleet/bh.sh $h run "D=\$HOME/review_lane/detached; R=\$D/$T-$SL.raw; [ -e \$R ] && { echo EXISTS \$R; exit 0; }
for i in \$(seq 1 160); do f=; for x in /tmp/l6o.*; do p=\${x#/tmp/l6o.}; case \"\$(readlink /proc/\$p/cwd 2>/dev/null)\" in */review_lane-$SL/remote-wt/$S8*) f=\$x; break;; esac; done; [ -n \"\$f\" ] && break; sleep 5; done
[ -n \"\$f\" ] || { echo \"RAWFOLLOW-NOL6O $T-$SL\"; exit 0; }; p=\${f#/tmp/l6o.}
nohup setsid tail -c +1 -f --pid=\$p \$f > \$R 2>/dev/null < /dev/null & sleep 2
echo \"RAWFOLLOW $T-$SL host=$h src=\$f size=\$(stat -c %s \$f) raw=\$R rawsize=\$(stat -c %s \$R)\"" 2>&1 | tail -n 2
