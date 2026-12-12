# kept-v1 (L6 13 Dec, staged): a slot row may run in a KEPT worktree (remote-wt/kept-<12 hex>, one per target: l6 or guest) whose
# path carries no sha. Rows are already found by their tag (bash detached/<tag>.sh and its children), so only the wt= field
# changes: it now shows remote-wt/kept-<12 hex> too, where it was blank. Read only: it signals nothing.
# In plain English: the probe now names the kept worktree a row runs in.
cd ~/review_lane/detached
kids() { local k; for k in $(cat /proc/$1/task/*/children 2>/dev/null); do echo $k; kids $k; done; }
for t in $TAGS; do
  s=${t##*-}; root=$(pgrep -o -f "detached/$t\.sh"); all="$root $(kids ${root:-0})"; outs=
  for p in $all; do for f in /proc/$p/fd/*; do l=$(readlink $f 2>/dev/null); case $l in */l6o*|*/raw/*|*.raw|*.out) outs="$outs $l";; esac; done; done
  outs=$(tr ' ' '\n' <<< "$outs" | sort -u | grep .)
  wt=; for p in $all; do c=$(readlink /proc/$p/cwd 2>/dev/null); case $c in *remote-wt/*) wt=$(grep -oE 'remote-wt/(kept-[0-9a-f]{12}|[0-9a-f]{8})' <<< "$c"); break;; esac; done
  echo "## $t root=${root:-none} procs=$(wc -w <<< "$all") etime=$(ps -o etime= -p ${root:-0} | tr -d ' ') wt=$wt lock=$(grep -m1 -E '^HOLDER' ~/locks/BUILD-VM-IN-USE-${s^^}.lock 2>/dev/null | grep -oE "$t|[a-z0-9]+-[0-9a-f]{8}-$s" | head -n 1)"
  for o in $outs; do echo "  out $o size=$(stat -c %s $o 2>/dev/null)"; grep -aE 'check-tests-lane: diff base|^ *select=|^RESULT ' $o 2>/dev/null | awk '/^RESULT/{n++; next} {print "    " substr($0,1,330)} END{print "    RESULT lines so far: " n+0}'; done
  [ -n "$outs" ] || { echo "  no out file; leaf: $(for p in $all; do ps -o comm= -p $p; done 2>/dev/null | sort | uniq -c | sort -rn | head -n 4 | tr '\n' ' ')"; tail -n 2 $t.log | cut -c1-200; }
done; echo PROBE-OK
