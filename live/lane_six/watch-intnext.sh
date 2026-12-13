#!/bin/bash
# Prints INT-MOVED and the first CONFLICTING PR in the XO order on each int tip change.
cd /home/reviewer/src/sample_project6 || exit 1
ORDER="15989 14943 15035 15478 15427 15474 15239 16380 15998 15518 15260 15036"
last=$(git ls-remote origin refs/heads/integration/ExampleOrg-agents 2>/dev/null | cut -c1-12)
echo "INT-WATCH start tip=$last"
while true; do
  sleep 60
  t=$(git ls-remote origin refs/heads/integration/ExampleOrg-agents 2>/dev/null | cut -c1-12)
  [ -z "$t" ] && { echo "INT-WATCH ls-remote failed"; continue; }
  [ "$t" = "$last" ] && continue
  sleep 90   # let GitHub recompute mergeable
  line=""
  for p in $ORDER; do
    s=$(gh pr view $p --json state,mergeable,headRefOid -q '.state+" "+.mergeable+" "+.headRefOid[0:8]' 2>/dev/null || echo ERR)
    line="$line $p:${s// /,}"
  done
  echo "INT-MOVED $last -> $t ::$line"
  last=$t
done
