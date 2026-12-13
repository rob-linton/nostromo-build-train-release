cd ~/review_lane/detached 2>/dev/null || exit 1
for p in $(pgrep -f "review_lane/detached/[^ ]*\.sh$"); do
  a=$(ps -o args= -p $p 2>/dev/null) || continue; t=$(basename "${a##* }" .sh); et=$(ps -o etimes= -p $p | tr -d ' ')
  gs=""; for q in $(ps -eo pid=,pgid= | awk -v g=$p '$2==g{print $1}'); do for c in $(pgrep -P $q -x timeout); do gs="$gs $c"; done; done
  rc=0; lk=0; ts=0; ot=""
  for g in $gs; do
    while read -r cm; do case "$cm" in rustc) rc=$((rc+1));; rust-lld|ld|ld.lld|cc|x86_64-linux-gn|collect2) lk=$((lk+1));; cargo-nextest|*-[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]*) ts=$((ts+1));; flutter|dart) ot="$ot flutter";; python3) ot="$ot py";; esac; done < <(ps -eo pgid=,comm= | awk -v g=$g '$1==g{print $2}')
  done
  ph=wait; [ $ts -gt 0 ] && ph=test; [ $lk -gt 0 ] && ph=link; [ $rc -gt 0 ] && ph=compile; [ -n "$ot" ] && [ $rc = 0 ] && ph="other:$(echo $ot | tr ' ' '\n' | sort -u | tr '\n' ',')"
  st=$(grep -ac '^== rc=' ${t}.log 2>/dev/null); n=$(grep -c '^T:' ${t}.sh 2>/dev/null)
  printf "%-36s %4dm %-16s rustc=%d link=%d testproc=%d step=%s\n" "$t" $((et/60)) "$ph" $rc $lk $ts "$((st+1))"
done | sort -k2 -rn
cut -d' ' -f1-3 /proc/loadavg
