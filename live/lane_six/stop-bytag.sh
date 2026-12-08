# args via env ROWS="tag ..." : TERM the timeout group whose cwd is review_lane-<slot>/remote-wt/<sha8>*; refuse on 0 or >1 match
for t in $ROWS; do sl=${t##*-}; s=${t%-*}; s=${s##*-}; G=
  for g in $(pgrep -x timeout); do c=$(readlink /proc/$g/cwd 2>/dev/null); case "$c" in /home/builduser/review_lane-$sl/remote-wt/$s*) G="$G $g";; esac; done
  set -- $G; [ $# = 1 ] || { echo "REFUSE $t: $# timeout groups match (${G:-none})"; continue; }
  pg=$(ps -o pgid= -p $1 | tr -d ' '); [ "$pg" = "$1" ] || { echo "REFUSE $t: pid $1 is not its own pgid ($pg)"; continue; }
  kill -TERM -- -$1; echo "TERM $t -$1 rc=$?"; sleep 6; echo "  left=$(ps -eo pgid= | awk -v g=$1 '$1==g' | wc -l) end=$(grep -a DETACHED-END ~/review_lane/detached/$t.log | tail -n 1 | cut -c1-60)"; done
