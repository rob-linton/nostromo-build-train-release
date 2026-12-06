#!/bin/bash
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# L6 1 Dec (XO cut33pp launch rule): a tip whose only tested-file change is a manual page or doc link (rr/pp-need.py
# DOCLINKS) gets these tests, not the full backend pre-proof: the two sample_project-api doc-link tests (they walk the manuals
# for pages and anchors) and the iceberg metrics-exposition test (include_str! of the admin manual's metrics page).
# args: <head40> <tagprefix>. Slot L6_SLOT.
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; TP=${2:?tagprefix}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT}-q.sh; P="$P|^test |^test result|panicked|FAILED|^error|^     Running"
eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/grep -E -A4/grep -E -A8/; s/tail -n 8/tail -n 12/')"
q ${TP}-${H:0:8}-${L6_SLOT} $H \
  "T:doclinks-api|$TL cargo test --locked -p sample_project-api --test pr_2026_11_21_in_product_doc_links_tests --test pr_2026_11_21_preflight_doc_links_tests --no-fail-fast" \
  "T:metrics-exposition-iceberg|$TL cargo test --locked -p sample_project-iceberg --test metrics_exposition_tests --no-fail-fast"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error'
)
