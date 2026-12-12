# args via env ROWS="tag ..." : TERM the timeout group whose cwd is review_lane-<slot>/remote-wt/<sha8>*; refuse on 0 or >1 match
# kept-v1 (L6 13 Dec, staged): a slot row may run in a KEPT worktree (remote-wt/kept-<12 hex>, one per target: l6 or guest),
# whose path carries no sha. A row is now found the way rr/ec2-stop-started.sh finds it: the one `timeout` that is its own
# session and group leader, whose cwd is in this slot's remote-wt (<sha8>* or kept-<12 hex>), and whose ancestor chain (itself
# included) holds a process with fd 1 == ~/review_lane/detached/<tag>.log. Kill guard: only the literal pgid just read from ps and
# printed on the READ line is signalled; 0 or more than one match refuses.
# In plain English: it stops a row by its own log, not by a folder name that kept worktrees no longer carry.
ownlog() { local p=$1 n=0; while [ "${p:-0}" -gt 1 ] 2>/dev/null && [ $n -lt 64 ]; do [ "$(readlink /proc/$p/fd/1 2>/dev/null)" = "$2" ] && return 0; p=$(awk '{sub(/.*\) /, ""); print $2}' /proc/$p/stat 2>/dev/null); n=$((n+1)); done; return 1; }
inslot() { case "$1" in /home/builduser/review_lane-$2/remote-wt/$3*) return 0;; esac; [[ "$1" =~ ^/home/builduser/review_lane-$2/remote-wt/kept-[0-9a-f]{12}(/.*)?$ ]]; }
for t in $ROWS; do sl=${t##*-}; s=${t%-*}; s=${s##*-}; G=; L=$HOME/review_lane/detached/$t.log
  for g in $(pgrep -x timeout); do c=$(readlink /proc/$g/cwd 2>/dev/null); inslot "$c" "$sl" "$s" || continue
    [ "$(ps -o sid= -p $g | tr -d ' ')" = "$g" ] && ownlog $g "$L" && G="$G $g"; done
  set -- $G; [ $# = 1 ] || { echo "REFUSE $t: $# timeout groups match (${G:-none}) (session-leader timeout in slot $sl remote-wt owning $L)"; continue; }
  pg=$(ps -o pgid= -p $1 | tr -d ' '); [ "$pg" = "$1" ] || { echo "REFUSE $t: pid $1 is not its own pgid ($pg)"; continue; }
  echo "READ $t pid=$1 pgid=$pg cwd=$(readlink /proc/$1/cwd 2>/dev/null) log=$L"
  kill -TERM -- -$pg; echo "TERM $t -$pg rc=$?"; sleep 6; echo "  left=$(ps -eo pgid= | awk -v g=$pg '$1==g' | wc -l) end=$(grep -a DETACHED-END ~/review_lane/detached/$t.log | tail -n 1 | cut -c1-60)"; done
