#!/bin/bash
# L6: XO 02:21 ruling (3) via L9: early rows on PREDICTED C11 commits (refs/nostromo-sim/c11/<PR>, fetched locally).
# They count only by strict tree equality at the real rebased head. PRIO, behind C10/C11's own heavy rows.
set -u; RR=/var/tmp/example-lane/rr; cd $RR
F="--features s3,azure,test-hooks,test-license-injection,dev-mock-storage,test-harness"
for p in 15649 15584 15657 15679 15693; do S=$(git -C /home/reviewer/src/sample_project6 rev-parse refs/nostromo-sim/c11/$p)
  echo "== #$p sim $S $(date -u +%TZ)"
  bash queue-X-gaterow.sh $S simc11-$p-console scripts/test-sampleci-console.sh 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR' | cut -c1-120
  bash queue-X-l1-rows.sh simc11-$p-3bin $S \
    "T:doclinks-inproduct|@TL@ cargo test --locked -p sample_project-api $F --test pr_2026_11_21_in_product_doc_links_tests" \
    "T:doclinks-preflight|@TL@ cargo test --locked -p sample_project-api $F --test pr_2026_11_21_preflight_doc_links_tests" \
    "T:node-fingerprint|@TL@ cargo test --locked -p sample_project-api $F,cluster-mode --test pr_2026_07_27_node_fingerprint_single_implementation_tests" 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR' | cut -c1-120
done; echo "SIM-END $(date -u +%TZ)"
