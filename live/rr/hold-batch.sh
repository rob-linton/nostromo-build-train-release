#!/bin/bash
# hold-batch.sh [--go] <pr>...: ADD train-hold to every named PR in ONE GraphQL request (aliased addLabelsToLabelable),
# then read back. The B9 one-attempt guard (XO 29 Nov): on RED/SPLIT, stop any re-run or side solo. Dry without --go.
set -euo pipefail
GO=0; [ "${1:-}" = --go ] && { GO=1; shift; }
LBL=LA_kwDORI51Sc8AAAADD-KxBg
q="query{repository(owner:\"ExampleOrg\",name:\"sample_project\"){"; for p in "$@"; do q+="p$p:pullRequest(number:$p){id number labels(first:30){nodes{name}}} "; done; q+="}}"
J=$(gh api graphql -f query="$q")
m="mutation{"; for p in "$@"; do id=$(echo "$J" | python3 -c "import json,sys; print(json.load(sys.stdin)['data']['repository']['p$p']['id'])"); m+="m$p:addLabelsToLabelable(input:{labelableId:\"$id\",labelIds:[\"$LBL\"]}){clientMutationId} "; done; m+="}"
if [ $GO = 0 ]; then echo "DRY: $m" | cut -c1-300; exit 0; fi
date -u +"HOLD-AT %FT%T.%3NZ"; gh api graphql -f query="$m" >/dev/null; date -u +"HOLD-DONE %FT%T.%3NZ"
gh api graphql -f query="$q" | python3 -c 'import json,sys; d=json.load(sys.stdin)["data"]["repository"]; bad=0
for k,v in d.items():
  l=sorted(n["name"] for n in v["labels"]["nodes"]); h="train-hold" in l; bad+=not h
  print("AFTER #%d train-hold=%s labels=%s" % (v["number"], "on" if h else "MISSING", ",".join(l)))
print("READBACK", "OK" if not bad else "FAIL")'
