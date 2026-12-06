#!/bin/bash
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# L3 6 Dec #4/#5 PR #85736 ctx-reads: key policy context reuses owner row, skips session read (auth.rs, policy_bridge.rs). Slot L6_SLOT.
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT}-q.sh; P="$P|^test |^test result|panicked|FAILED|left:|right:|^warning|^error|^ *--> |FMT-OK|^     Running"
eval "$(declare -f q | sed 's/head -n 40/head -n 3000/; s/grep -E -A4/grep -E -A12/; s/tail -n 8/tail -n 12/')"
q l3ctx${L6_TAGSFX:-}-${H:0:8}-${L6_SLOT} $H \
  "T:check|cargo check --locked -p sample_project-api --all-targets" \
  "T:fmt|cargo fmt --check -p sample_project-api && echo FMT-OK" \
  "T:clippy|cargo clippy --locked -p sample_project-api --all-targets -- -D warnings" \
  "T:ownerrow|$TL cargo test --locked -p sample_project-api --test pr_2026_12_05_api_key_policy_context_owner_row_tests --no-fail-fast -- --test-threads=1" \
  "T:keyauth|$TL cargo test --locked -p sample_project-api --test pr_2026_09_24_adh_auth_mfa_guardrail_tests --test pr_2026_11_29_g3_shape_b_bound_key_mfa_tests --test pr_2026_10_02_permission_trace_external_layers_tests --no-fail-fast -- --test-threads=1" \
  "T:mw-lib|$TL cargo test --locked -p sample_project-api --lib middleware:: --no-fail-fast -- --test-threads=1"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error'
)
