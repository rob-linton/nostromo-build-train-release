#!/bin/bash
# test-automerge-foreign.sh [automerge.sh]: run automerge.sh's union `case "$us"` block alone on each union-status answer.
AM=${1:-$(dirname "$0")/automerge.sh}; bad=0
blk=$(awk '/^  case "\$us" in$/{f=1} f{print} f && /^  esac$/{exit}' "$AM"); [ -n "$blk" ] || { echo "FAIL no case block"; exit 1; }
run() { ( P=15378; CT=094a261c72f528a0defdb20549b103b88d5b47ab; CWTD=0; T=integration; RR=/nonexistent; us=$1; say() { echo "$*"; }; eval "$blk"; echo "FELL-THROUGH" ) 2>&1; }
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 [$o]"; bad=$((bad+1)); fi; }
o=$(run "FOREIGN l9unionc15534-eb4fc2b6-p (for #85534)"); ok "FOREIGN refuses with no credit" '[[ "$o" == "REFUSE #85378 union PASS on merged tree af1ad156 is for another PR"* ]] && [[ "$o" != *FELL-THROUGH* ]]'
o=$(run "PASS l9unionc15378-a43d791c-a"); ok "own PASS still credits and falls through to the merge" '[[ "$o" == "UNION-OK #85378"* ]] && [[ "$o" == *FELL-THROUGH* ]]'
o=$(run "PENDING l9unionc15378-a43d791c-a"); ok "PENDING still refuses" '[[ "$o" == "REFUSE #85378 union check pending"* ]]'
o=$(run "FAIL l9unionc15378-a43d791c-a red: x"); ok "FAIL still refuses" '[[ "$o" == "REFUSE #85378 union check RED"* ]]'
echo "TEST-AUTOMERGE-FOREIGN $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
