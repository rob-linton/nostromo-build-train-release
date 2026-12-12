# kept-v1 (L6 13 Dec, staged): a slot row may run in a KEPT worktree (remote-wt/kept-<12 hex>, one per target: l6 or guest), whose
# path carries no sha. This read is already scoped to the row by its tag (the processes under "bash detached/<tag>.sh"), so a
# timeout there whose cwd is in this slot's kept worktree is listed too. Read only: it signals nothing.
# In plain English: it now also lists rows that run in a kept worktree.
k12=$(printf '[0-9a-f]%.0s' 1 2 3 4 5 6 7 8 9 10 11 12)   # case pattern: exactly 12 hex digits
kids() { local k; for k in $(cat /proc/$1/task/*/children 2>/dev/null); do echo $k; kids $k; done; }
for t in $TAGS; do s=${t##*-}; h=${t%-*}; h=${h##*-}; root=$(pgrep -o -f "detached/$t\.sh"); n=0
  for p in $(kids ${root:-0}); do [ "$(cat /proc/$p/comm 2>/dev/null)" = timeout ] || continue; c=$(readlink /proc/$p/cwd); g=$(ps -o pgid= -p $p | tr -d ' '); a=$(tr '\0' ' ' < /proc/$p/cmdline | cut -c1-70); case $c in */review_lane-$s/remote-wt/$h*|*/review_lane-$s/remote-wt/kept-$k12|*/review_lane-$s/remote-wt/kept-$k12/*) echo "$t timeout=$p pgid=$g sid=$(ps -o sid= -p $p | tr -d ' ') procs=$(ps -o pid= -g $g 2>/dev/null | wc -l) et=$(ps -o etime= -p $p | tr -d ' ') :: $a";; esac; done
  for p in $(kids ${root:-0}); do for f in /proc/$p/fd/1 /proc/$p/fd/2; do l=$(readlink $f 2>/dev/null); case $l in /tmp/tmp.*) echo $l;; esac; done; done | sort -u | while read -r l; do [ -f "$l" ] && grep -aq 'check-tests-lane: ' "$l" && echo "   $(grep -aE 'diff base' $l | head -n 1 | cut -c1-75) $(grep -aoE 'select=.--workspace.' $l | head -n 1) results=$(grep -acE '^ *RESULT ' $l) batch=$(grep -aoiE 'batch [0-9]+/[0-9]+' $l | tail -n 1)"; done
done; echo READ-OK
