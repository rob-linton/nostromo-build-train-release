# per host: holders, waiters, oldest waiting age (min), per-slot waiters
now=$(date -u +%s); h=0; w=0; old=0; per=""
for f in ~/locks/BUILD-VM-IN-USE-?.lock ~/locks/BUILD-VM-IN-USE-??.lock; do [ -e "$f" ] || continue; x=${f##*-}; x=${x%.lock}
  nh=$(grep -c '^HOLDER' $f); nw=$(grep -c '^WAITING' $f); h=$((h+nh)); w=$((w+nw)); per="$per $x:$nh/$nw"
  for s in $(grep '^WAITING' $f | grep -oE '"since_utc":"[^"]+"' | cut -d'"' -f4); do a=$(( (now - $(date -ud "$s" +%s)) / 60 )); [ $a -gt $old ] && old=$a; done
done
echo "$(hostname | sed 's/nostromo-build-//') holders=$h waiters=$w oldest_wait_min=$old slots(h/w):$per"
f=$(ls -t ~/sar-xo-after-*.out 2>/dev/null | head -1); [ -n "$f" ] && grep -E "^Average" $f | awk '{print "sar-10min avg: user="$3" sys="$5" iowait="$6" idle="$NF}'
