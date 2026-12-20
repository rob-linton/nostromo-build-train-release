cd /home/reviewer/src/sample_project6
declare -A done
for i in $(seq 1 110); do
  for p in 17991 17990 17988 17751 17968; do
    [ -n "${done[$p]:-}" ] && continue
    s=$(gh pr view $p --json state,mergeCommit -q '.state+" "+(.mergeCommit.oid//"-")' 2>/dev/null)
    case "$s" in MERGED*|CLOSED*) done[$p]=1; echo "$p $s $(date -u +%TZ)";; esac
  done
  [ ${#done[@]} -ge 5 ] && break
  sleep 30
done
