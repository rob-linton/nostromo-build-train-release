for x in 1084324:w:aaf2c2d8 1184341:m:d67f3239 1316237:4:27b2c310; do g=${x%%:*}; r=${x#*:}; sl=${r%%:*}; s=${r#*:}
  cwd=$(readlink /proc/$g/cwd); comm=$(ps -o comm= -p $g); pg=$(ps -o pgid= -p $g | tr -d ' ')
  case "$cwd" in /home/builduser/review_lane-$sl/remote-wt/$s*) ;; *) echo "REFUSE $g: cwd '$cwd' not slot $sl sha $s"; continue;; esac
  [ "$comm" = timeout ] && [ "$pg" = "$g" ] || { echo "REFUSE $g: comm=$comm pgid=$pg"; continue; }
  kill -TERM -- -$g; echo "TERM -$g slot=$sl sha=$s rc=$?"; done
sleep 8; for g in 1084324 1184341 1316237; do echo "pgid $g left=$(ps -eo pgid= | awk -v g=$g '$1==g' | wc -l)"; done
