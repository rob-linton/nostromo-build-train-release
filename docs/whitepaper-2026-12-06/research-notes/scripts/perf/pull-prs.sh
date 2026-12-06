#!/usr/bin/env bash
# Bulk pull of merged PR metadata by date slice (one paged gh call per slice). Usage: pull-prs.sh <scratch> <slice-lines-file>
set -u
S="$1"; SL="$2"
Q='query($q:String!,$endCursor:String){ rateLimit{cost remaining} search(query:$q,type:ISSUE,first:50,after:$endCursor){ issueCount pageInfo{hasNextPage endCursor} nodes{ ... on PullRequest{ number createdAt mergedAt additions deletions changedFiles baseRefName headRefOid author{login} mergedBy{login} labels(first:10){nodes{name}} commits{totalCount} last:commits(last:1){nodes{commit{oid committedDate authoredDate}}} mergeCommit{oid} fp:timelineItems(itemTypes:[HEAD_REF_FORCE_PUSHED_EVENT],last:1){filteredCount nodes{... on HeadRefForcePushedEvent{createdAt}}} rr:timelineItems(itemTypes:[READY_FOR_REVIEW_EVENT],last:1){filteredCount nodes{... on ReadyForReviewEvent{createdAt}}} } } } }'
n=0
while read -r a b cnt d1 d2; do
  out="$S/gh/prs-$d1-$d2.jsonl"
  if [ -s "$out" ]; then echo "have $out"; continue; fi
  gh api graphql --paginate -f query="$Q" -f q="repo:ExampleOrg/sample_project is:pr is:merged merged:$a..$b" --jq '.data | {issueCount: .search.issueCount, rl: .rateLimit, nodes: .search.nodes}' > "$out.tmp" 2> "$out.err" </dev/null
  rc=$?
  n=$((n+1))
  echo "slice $d1..$d2 rc=$rc bytes=$(wc -c < "$out.tmp") err=$(head -c 300 "$out.err")"
  [ $rc -eq 0 ] && mv "$out.tmp" "$out"
  rem=$(tail -n 1 "$out" 2>/dev/null | sed -E 's/.*"remaining":([0-9]+).*/\1/')
  echo "graphql remaining after slice: $rem"
  case "$rem" in ''|*[!0-9]*) echo "cannot read remaining; stop"; break;; esac
  if [ "$rem" -lt 1700 ]; then echo "QUOTA GUARD: remaining $rem < 1700; stop"; break; fi
done < "$SL"
echo "gh calls made: $n"
