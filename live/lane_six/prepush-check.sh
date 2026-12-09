#!/bin/bash
# prepush-check.sh <head40> <lease-full-sha> <base-ref-sha>  (L6 push-OK pre-checks; read only)
set -u
cd /home/reviewer/src/sample_project6 || exit 2
H=$1 L=$2 B=$3
echo "== head ${H:0:8} lease ${L:0:8} base ${B:0:8}"
git merge-base --is-ancestor "$L" "$H" && echo "FF-OVER-LEASE yes" || echo "FF-OVER-LEASE NO (force push needed: lease form)"
git merge-base --is-ancestor "$B" "$H" && echo "BASE-CONTAINED yes" || echo "BASE-CONTAINED NO (merge-base $(git merge-base "$B" "$H" | cut -c1-8))"
t=$(git merge-tree --write-tree "$B" "$H" 2>&1); rc=$?
[ $rc = 0 ] && echo "MERGE-TREE clean" || { echo "MERGE-TREE CONFLICT rc=$rc"; echo "$t" | head -n 5; }
MB=$(git merge-base "$B" "$H")
echo "COMMITS $(git rev-list --count "$MB..$H") FILES $(git diff --name-only "$MB" "$H" | wc -l)"
ai=$(git log --format='%B' "$MB..$H" | grep -ciE 'co-authored-by: *claude|generated with|noreply@anthropic|🤖' || true)
echo "AI-LINES $ai"
oa=$(git log --format='%B' "$MB..$H" | grep -ci 'outside assistant' || true)
oa2=$(git diff "$MB" "$H" | grep -E '^\+' | grep -ci 'outside assistant' || true)
echo "OUTSIDE-ASSISTANT commits=$oa diff=$oa2"
em=$(git diff "$MB" "$H" | grep -E '^\+[^+]' | grep -c $'\xe2\x80\x94' || true)
emm=$(git log --format='%B' "$MB..$H" | grep -c $'\xe2\x80\x94' || true)
echo "NEW-EM-DASHES diff=$em messages=$emm"
mig=$(git diff --name-only --diff-filter=A "$MB" "$H" -- backend/migrations/ | sort)
if [ -n "$mig" ]; then
  last=$(git ls-tree --name-only "$B" backend/migrations/ | sort | tail -n 1)
  echo "MIGRATIONS added: $(echo $mig | tr '\n' ' ') ; main's last: $last"
  for m in $mig; do [[ "$m" > "$last" ]] && echo "  ORDER-OK $m" || echo "  ORDER-BAD $m <= $last"; done
else echo "MIGRATIONS none"; fi
