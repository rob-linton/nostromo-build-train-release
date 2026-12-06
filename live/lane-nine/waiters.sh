# not-started waiters: detached log with a live writer and no REMOTE-RUN START; tag, age min, cmd-file?
now=$(date +%s); D=$HOME/review_lane/detached
for f in /proc/[0-9]*/fd/1; do l=$(readlink $f 2>/dev/null) || continue; case $l in $D/*.log) ;; *) continue;; esac
  p=${f#/proc/}; p=${p%%/*}; grep -q 'REMOTE-RUN START' "$l" && continue
  t=$(basename "$l" .log); a=$(( (now - $(stat -c %Y "$D/$t.log" 2>/dev/null || echo $now)) / 60 )); b=$(( (now - $(stat -c %W "$l")) / 60 ))
  echo "$t pid=$p born_min=$b $(ls $D/$t.* 2>/dev/null | sed "s#$D/##" | tr '\n' ' ')"
done | sort -u -k1,1
