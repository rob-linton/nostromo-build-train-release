# holdprog.sh (read-only): for each tag in $TAGS, the row's newest processes (phase: rustc compile vs test binary) and the step count
for t in $TAGS; do L=$HOME/review_lane/detached/$t.log; [ -e "$L" ] || { echo "$t NOLOG"; continue; }
  st=$(grep -m1 -oE 'REMOTE-RUN START.*' "$L" | grep -oE 'utc=[0-9T:-]+Z' | head -n 1)
  steps=$(grep -c '^== rc=' "$L"); sid=""
  for f in /proc/[0-9]*/fd/1; do [ "$(readlink "$f" 2>/dev/null)" = "$L" ] && { q=${f#/proc/}; sid=$(ps -o sid= -p ${q%%/*} | tr -d ' '); break; }; done
  [ -n "$sid" ] || { echo "$t start=$st steps=$steps NO-LIVE"; continue; }
  P=$(ps -e -o pid=,sid= | awk -v s=$sid '$2==s{print $1}' | tr '\n' ',' | sed 's/,$//')
  nr=$(ps -o args= -p $P | grep -c '^/.*rustc\|rustc ')
  tb=$(ps -o etime=,args= -p $P | grep -E '/deps/|nextest' | grep -v rustc | tail -n 2 | cut -c1-110 | tr '\n' '|')
  echo "$t start=$st steps=$steps rustc=$nr tests=[$tb]"
done
