#!/bin/bash
# L6 29 Nov (XO: no half batch). Usage lift-train-hold.sh [--go] <pr> <pr> ...
# Lifts train-hold from every named PR in ONE GraphQL request (aliased removeLabelsFromLabelable), then reads back.
# Without --go: prints the mutation and the PRs' current labels only (dry run).
# AFTER A LIFT (observer ruling 7 Dec 20:44 AEDT, delegated; text only): after lifting train-hold on a queued PR:
#   (1) wait until that PR's last line in union/chain-skip-main.txt (or -integration) is 15 minutes old;
#   (2) move /var/tmp/lane-nine/union/.prune-loop.last aside with a backup (.bak-<PR>-<ts>);
#   (3) confirm a '[main] ... LAUNCH #<PR>' (or UNION-NOTHING) line in prune-loop.log within one loop pass.
#   Whoever lifts the hold owns all three steps. (Why: a label lift is not a chain trigger; #85952 waited 09:22-09:39Z on 7 Dec.)
set -euo pipefail
GO=0; [ "${1:-}" = --go ] && { GO=1; shift; }
[ $# -ge 1 ] || { echo "usage: $0 [--go] <pr>..."; exit 2; }
LBL=LA_kwDORI51Sc8AAAADD-KxBg; O=ExampleOrg; N=sample_project
# HOLD_PR=<pr>: also remove the `hold` label from that one PR, in the same request (XO: #84801 at B8).
HOLD_PR=${HOLD_PR:-}; HLBL=""
if [ -n "$HOLD_PR" ]; then HLBL=$(gh api graphql -f query="query{repository(owner:\"$O\",name:\"$N\"){label(name:\"hold\"){id}}}" -q .data.repository.label.id); [ -n "$HLBL" ] || { echo "STOP: no hold label id"; exit 3; }; fi
q="query{repository(owner:\"$O\",name:\"$N\"){"; for p in "$@"; do q+="p$p:pullRequest(number:$p){id number isDraft labels(first:30){nodes{name}}} "; done; q+="}}"
J=$(gh api graphql -f query="$q")
echo "$J" | python3 -c 'import json,sys; d=json.load(sys.stdin)["data"]["repository"]
for k,v in d.items(): print("BEFORE #%d draft=%s labels=%s" % (v["number"], v["isDraft"], ",".join(sorted(n["name"] for n in v["labels"]["nodes"]))))'
m="mutation{"; for p in "$@"; do id=$(echo "$J" | python3 -c "import json,sys; print(json.load(sys.stdin)['data']['repository']['p$p']['id'])"); ids="\"$LBL\""; [ "$p" = "$HOLD_PR" ] && ids="$ids,\"$HLBL\""; m+="m$p:removeLabelsFromLabelable(input:{labelableId:\"$id\",labelIds:[$ids]}){clientMutationId} "; done; m+="}"
if [ $GO = 0 ]; then echo "DRY: $m" | cut -c1-400; exit 0; fi
date -u +"LIFT-AT %FT%T.%3NZ"; gh api graphql -f query="$m" >/dev/null; date -u +"LIFT-DONE %FT%T.%3NZ"
gh api graphql -f query="$q" | python3 -c 'import json,sys; d=json.load(sys.stdin)["data"]["repository"]; bad=0
for k,v in d.items():
  l=sorted(n["name"] for n in v["labels"]["nodes"]); h="train-hold" in l or (str(v["number"])==sys.argv[1] and "hold" in l); bad+=h
  print("AFTER #%d train-hold=%s labels=%s" % (v["number"], "STILL" if h else "off", ",".join(l)))
print("READBACK", "FAIL" if bad else "OK")' "${HOLD_PR:-0}"
