#!/bin/bash
# merge-chain7.sh: #83289 -> #83200 -> #83292 (after its auto-retarget), each on its own green CI, full bar. Re-proved on INT7 5d468061 (main d0a3be18 incl. train2-automerged #83244).
cd /home/reviewer/src/sample_project6
declare -A H=([13289]=20fe46cb997f3e8de14d3290fde90a4bdbecd242 [13200]=80a8941b6fbbad64de8a6bc5ed6b7a4aba035436 [13292]=158c195364863e10d245317060070582a491a5c3)
for p in 13289 13200 13292; do
  if [ $p = 13292 ]; then for j in $(seq 1 20); do bb=$(gh pr view 13292 -R ExampleOrg/sample_project --json baseRefName -q .baseRefName); [ "$bb" = main ] && break; sleep 15; done; [ "$bb" = main ] || { echo "STOP: #83292 not retargeted (base=$bb)"; exit 8; }; sleep 20; fi
  bash /var/tmp/example-lane/rr/wait-allgreen.sh $p ${H[$p]} /var/tmp/example-lane/rcpt-$p-${H[$p]:0:8}.txt "2026-11-18 10:00:00" 2>&1 | tail -n 4
  gh pr view $p -R ExampleOrg/sample_project --json state -q .state | grep -q MERGED || { echo "STOP: #$p not merged"; exit 6; }
  echo "MERGED #$p $(gh pr view $p -R ExampleOrg/sample_project --json mergeCommit -q .mergeCommit.oid)"; sleep 15
done
echo CHAIN-DONE
