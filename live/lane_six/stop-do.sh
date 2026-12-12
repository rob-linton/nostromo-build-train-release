# kept-v1 (L6 13 Dec, staged): SET="<tag>:<pgid> ..." from a stop-read. A slot row may run in a KEPT worktree (remote-wt/kept-<12 hex>,
# one per target: l6 or guest) whose path carries no sha, so the pgid is now tied to its row the way rr/ec2-stop-started.sh does it:
# comm timeout, its own group AND session leader, cwd in this slot's remote-wt (<sha8>* or kept-<12 hex>), and its ancestor chain
# (itself included) holds a process with fd 1 == ~/review_lane/detached/<tag>.log. Kill guard: the literal pgid read from ps and
# printed on the READ line is the only thing signalled; anything else is REFUSED.
# In plain English: it stops the group only when that group provably belongs to the named row, in either worktree layout.
ownlog() { local p=$1 n=0; while [ "${p:-0}" -gt 1 ] 2>/dev/null && [ $n -lt 64 ]; do [ "$(readlink /proc/$p/fd/1 2>/dev/null)" = "$2" ] && return 0; p=$(awk '{sub(/.*\) /, ""); print $2}' /proc/$p/stat 2>/dev/null); n=$((n+1)); done; return 1; }
k12=$(printf '[0-9a-f]%.0s' 1 2 3 4 5 6 7 8 9 10 11 12)   # case pattern: exactly 12 hex digits
for x in $SET; do t=${x%%:*}; g=${x##*:}; s=${t##*-}; h=${t%-*}; h=${h##*-}; c=$(readlink /proc/$g/cwd); m=$(cat /proc/$g/comm); L=$HOME/review_lane/detached/$t.log
  case "$m|$c" in "timeout|"*/review_lane-$s/remote-wt/$h*|"timeout|"*/review_lane-$s/remote-wt/kept-$k12|"timeout|"*/review_lane-$s/remote-wt/kept-$k12/*) ;; *) echo "$t REFUSED: $g is '$m' in '$c'"; continue;; esac
  pg=$(ps -o pgid= -p $g | tr -d ' '); [ "$pg" = "$g" ] || { echo "$t REFUSED: not a group leader"; continue; }
  [ "$(ps -o sid= -p $g | tr -d ' ')" = "$g" ] || { echo "$t REFUSED: $g is not its own session leader (not the row's job timeout)"; continue; }
  ownlog $g "$L" || { echo "$t REFUSED: no process from $g up its parents has fd 1 = $L"; continue; }
  echo "$t READ pid=$g pgid=$pg cwd=$c log=$L"; kill -TERM -- -$pg; echo "$t TERM sent to group $pg"; done
sleep 12; for x in $SET; do t=${x%%:*}; g=${x##*:}; echo "$t group-left=$(pgrep -g $g | wc -l) session-left=$(pgrep -s $g | wc -l) $(grep -a '^DETACHED-END' ~/review_lane/detached/$t.log | tail -n 1)"; done; echo STOP-OK
