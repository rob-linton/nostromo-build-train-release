#!/bin/bash
. /var/tmp/example-lane/rr/slotdefault.sh  # unset L6_SLOT -> slotpick.sh
# L4 4 Dec (m6c): S13.25 M6 design B + arms (a)(b) + pending-visible fix + plan/schema checks (anchor_id + label_id in the gram GIN index condition, btree_gin, fastupdate off,
# pending-visible coverage, recycle-bin trigger, no-AccessFiles skip) + the timing bars (structural 0, EXPLAIN
# rows-removed 0, equal GIN buffers hidden vs none at 400 and 20k, in-handler MDD, 81k own anchors).
# Head = timing branch on PR 2 #85671. Steps: fmt, clippy (4 crates; api CI), vector gram units, gram table,
# lookup, guide-check, timing (SAMPLECI_GRAM_81K=1).
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT}-q.sh; P="$P|^test |^test result|panicked|FAILED|left:|right:|^warning|^error|^ *--> |FMT-OK|^     Running|GRAM-WINDOW|GRAM-BACKFILL|GUIDE"
eval "$(declare -f q | sed 's/head -n 40/head -n 3000/; s/grep -E -A4/grep -E -A12/; s/tail -n 8/tail -n 12/')"
APIF="--features s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"
q l4m6e${L6_TAGSFX:-}-${H:0:8}-${L6_SLOT} $H \
  "T:fmt|cargo fmt --check -p sample_project-api -p sample_project-vector -p sample_project-db && echo FMT-OK" \
  "T:clippy|cargo clippy --locked -p sample_project-vector -p sample_project-api -p sample_project-storage -p sample_project-audit -p sample_project-db --all-targets -- -D warnings" \
  "T:clippy-api-ci|cargo clippy --locked -p sample_project-api $APIF --all-targets -- -D warnings" \
  "T:vector-hooks-compile|cargo check --locked -p sample_project-vector --all-targets && cargo check --locked -p sample_project-vector --features test-hooks --all-targets" \
  "T:vector-gram-units|$TL cargo test --locked -p sample_project-vector --lib gram_index --no-fail-fast -- --test-threads=1" \
  "T:gram-table|$TL cargo test --locked -p sample_project-api $APIF --test pr_2026_12_04_s1325_gram_table_tests --no-fail-fast -- --test-threads=1" \
  "T:lookup|$TL cargo test --locked -p sample_project-api $APIF --test pr_2026_12_04_s1325_gram_lookup_tests --no-fail-fast -- --test-threads=1 --nocapture" \
  "T:api-error-unit|$TL cargo test --locked -p sample_project-api $APIF --lib error:: -- --test-threads=1" \
  "T:guide-check|$TL cargo test --locked -p sample_project-api $APIF --test pr_2026_12_01_vector_guide_check_tests --no-fail-fast -- --test-threads=1" \
  "T:timing|SAMPLECI_GRAM_81K=1 $TL cargo test --locked -p sample_project-api $APIF --test pr_2026_12_04_s1325_guide_timing_tests --no-fail-fast -- --test-threads=1 --nocapture"
) 2>&1 | grep -E 'DETACHED-LAUNCH|HELD-NOT-LAUNCHED|ERROR|Error'
)
