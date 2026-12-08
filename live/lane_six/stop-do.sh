for x in $SET; do t=${x%%:*}; g=${x##*:}; s=${t##*-}; h=${t%-*}; h=${h##*-}; c=$(readlink /proc/$g/cwd); m=$(cat /proc/$g/comm)
  case "$m|$c" in "timeout|"*/review_lane-$s/remote-wt/$h*) ;; *) echo "$t REFUSED: $g is '$m' in '$c'"; continue;; esac
  [ "$(ps -o pgid= -p $g | tr -d ' ')" = "$g" ] || { echo "$t REFUSED: not a group leader"; continue; }
  kill -TERM -- -$g; echo "$t TERM sent to group $g"; done
sleep 12; for x in $SET; do t=${x%%:*}; g=${x##*:}; echo "$t group-left=$(pgrep -g $g | wc -l) session-left=$(pgrep -s $g | wc -l) $(grep -a '^DETACHED-END' ~/review_lane/detached/$t.log | tail -n 1)"; done; echo STOP-OK
