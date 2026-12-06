# waiter-guard.sh (6 Dec 14:0xZ, observer 01:04 AEDT via XO): above 170 live waiters, hold my NON-R37 launchers at their source (freeze the
# active l6-postcut-rows-* units that are idle: no queue-X, ssh or slotpick child), until the count is back under 150; then thaw exactly
# those. R37 placers (l6-placer-r37-*) are never touched. Each event: a line here + /tmp/lane_six/waiter-guard.flag for the lane's watcher.
W=/var/tmp/example-lane/rr/slotpick-waiters.tsv; FZ=/tmp/lane_six/waiter-guard.frozen; : > $FZ
cnt() { local a=0 id cl enq seen pid rest; while IFS=$'\t' read -r id cl enq seen pid rest; do [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && a=$((a+1)); done < $W; echo $a; }
held=0; while true; do n=$(cnt)
  if [ $held = 0 ] && [ "$n" -gt 170 ]; then held=1; echo "OVER-170 waiters=$n $(date -u +%TZ): holding non-R37 launchers" | tee -a /tmp/lane_six/waiter-guard.flag
    for u in $(systemctl --user list-units --state=active --no-legend 'l6-postcut-rows-*' | awk '{print $1}'); do
      [ "$(systemctl --user show $u -p FreezerState --value)" = running ] || continue; m=$(systemctl --user show $u -p MainPID --value)
      [ "$(pstree -p $m 2>/dev/null | grep -c -E 'queue-X|rows-run|ssh|bh.sh|slotpick')" = 0 ] || continue
      systemctl --user freeze $u && echo $u >> $FZ; done; echo "  froze $(wc -l < $FZ)"
  elif [ $held = 1 ] && [ "$n" -lt 150 ]; then for u in $(cat $FZ); do systemctl --user thaw $u; done
    echo "UNDER-150 waiters=$n $(date -u +%TZ): thawed $(wc -l < $FZ)" | tee -a /tmp/lane_six/waiter-guard.flag; : > $FZ; held=0; fi
  sleep 60; done
