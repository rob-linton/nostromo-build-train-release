cd ~/review_lane/detached
kids() { local k; for k in $(cat /proc/$1/task/*/children 2>/dev/null); do echo $k; kids $k; done; }
for t in $TAGS; do root=$(pgrep -o -f "detached/$t\.sh"); all="$(kids ${root:-0})"; echo "## $t"; cat /tmp/l6o.* 2>/dev/null </dev/null | head -c 0
  F=$(for p in $all; do for f in /proc/$p/fd/*; do l=$(readlink $f 2>/dev/null); [ -f "$l" ] && echo "$l"; done; done | sort -u | grep -vE '\.(so|rlib|rmeta|lock|d|o|sh|rs)$|/deps/|/dev/|\.git/' | head -n 14)
  for f in $F; do n=$(grep -acE 'check-tests-lane: diff base|^ *select=' "$f" 2>/dev/null); echo "  file $f size=$(stat -c %s "$f") hits=$n"; [ "$n" -gt 0 ] && grep -aE 'check-tests-lane: |^ *select=' "$f" | cut -c1-420 | head -n 12; done
  for p in $all; do a=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null); case $a in *cargo*test*|*cargo*nextest*|*run-integration*|*isolat*|*check-tests-lane*) echo "  cmd ${a:0:330}";; esac; done | sort -u | head -n 5
done
[ -n "$DONE" ] && { echo "## DONE $DONE"; ls -la $DONE.*; grep -ahE 'check-tests-lane: (diff base|PLAN|scope|crates|changed|overall)|^ *select=|^\[floor\]|unit\(|integration\(|^PASS|DETACHED-END|GATEEV' $DONE.log | cut -c1-420 | awk '!s[$0]++' | head -n 30; }; echo PROBE-OK
