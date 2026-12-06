#!/bin/bash
# audit-gated.sh: for each L9 receipt (/tmp/l9-audit-rcpts.txt: <H40> #<PR> ...), recompute gated-rows for that head against
# the base it merged onto (merge commit's first parent) or, if still open, the base branch tip. Prints PR H state rows labels.
G=/home/reviewer/src/sample_project; cd $G; git fetch -q origin main integration/ExampleOrg-agents
while read -r H P rest; do P=${P#\#}
  j=$(gh pr view $P -R ExampleOrg/sample_project --json state,baseRefName,mergeCommit,headRefOid -q '.state+" "+.baseRefName+" "+(.mergeCommit.oid//"-")+" "+.headRefOid')
  set -- $j; st=$1; base=$2; mc=$3; cur=$4
  git cat-file -e "$H^{commit}" 2>/dev/null || git fetch -q origin "+pull/$P/head:refs/l9a/pr$P" 2>/dev/null
  git cat-file -e "$H^{commit}" 2>/dev/null || { echo "#$P ${H:0:8} $st CANNOT-FETCH-HEAD"; continue; }
  if [ "$mc" != - ]; then git cat-file -e "$mc^{commit}" 2>/dev/null || git fetch -q origin "$base" main integration/ExampleOrg-agents 2>/dev/null; bt=$(git rev-parse "$mc^1" 2>/dev/null); else bt=$(git rev-parse "origin/$base" 2>/dev/null); fi
  [ -n "$bt" ] || { echo "#$P ${H:0:8} $st NO-BASE ($base)"; continue; }
  mb=$(git merge-base "$bt" "$H") || { echo "#$P ${H:0:8} $st MERGE-BASE-FAIL"; continue; }
  out=$(python3 /var/tmp/example-lane/rr/gated-rows.py $G $mb $H --labels 2>&1); rc=$?
  n=$(echo "$out" | head -1 | grep -oE 'rows=[0-9]+'); labs=$(echo "$out" | tail -n +2 | grep '^ ' | tr -s ' ' | tr '\n' ';')
  echo "#$P ${H:0:8} $st merged=${mc:0:8} head-now=${cur:0:8} gated-rc=$rc $n ${labs:0:300}"
done < /tmp/l9-audit-rcpts.txt
