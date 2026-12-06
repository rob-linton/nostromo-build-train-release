#!/bin/bash
# L6 for L3 (S8.7 fix 2, exports as their own SMB shares): nexpG on PR/nas-exports-as-shares (slot B, after nlist pair).
# Usage: queue-nexp.sh G | R   (R only once l3/nexpR-red is pushed at the predicted sha)
set -u; cd /var/tmp/example-lane/rr
G=1d8b245b019b560c6c00739557d3568b1e077be6; R=cc3ef30ea5983a53e3e0d13f791926da19be53fe
( . ./slotb-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 120/')"; L6_NEED=45; L6_CAP=200
FT='--features s3,azure,test-license-injection,dev-mock-storage'
A="$TL cargo test -p sample_project-api $FT --no-fail-fast --message-format short"
N="$TL cargo test -p sampleci-nas --lib --no-fail-fast --message-format short"
G1='grep -E \"^test |test result|panicked|SELF-SKIP|OPT-IN|^error\" | tail -n 60'
GW='grep -E \"^test result|FAILED|panicked|SELF-SKIP|OPT-IN|^error\" | tail -n 60'
cl(){ echo "T:$1|bash -o pipefail -c 'cargo $2 $3 --all-targets --message-format short $4 2>&1 | grep -v -E \"^ *(Compiling|Checking|Blocking)\" | tail -n 60'"; }
if [ "${1:-G}" = G ]; then
q nexpG-9c27802a-b $G \
  "$(cl check-api check "-p sample_project-api $FT" "")" "$(cl clippy-api clippy "-p sample_project-api $FT" "-- -D warnings")" \
  "$(cl check-db check "-p sample_project-db" "")" "$(cl clippy-db clippy "-p sample_project-db" "-- -D warnings")" \
  "$(cl check-nas check "-p sampleci-nas" "")" "$(cl clippy-nas clippy "-p sampleci-nas" "-- -D warnings")" \
  "T:api-export-share-acl|bash -o pipefail -c '$A --test pr_2026_11_16_nas_export_share_acl_tests -- --test-threads=1 2>&1 | $G1'" \
  "T:api-servable-shares|bash -o pipefail -c '$A --test pr_2026_08_13_nas_servable_shares_tests -- --test-threads=1 2>&1 | $GW'" \
  "T:api-s86-licence|bash -o pipefail -c '$A --test pr_2026_11_15_s86_nas_gateway_licence_both_halves -- --test-threads=1 2>&1 | $GW'" \
  "T:api-s86-marker|bash -o pipefail -c '$A --test pr_2026_11_15_s86_nas_gateway_marker_both_halves -- --test-threads=1 2>&1 | $GW'" \
  "T:nas-ro-library|bash -o pipefail -c '$N -- s87_a_read_only_export_share_never_makes_its_library_share_read_only --test-threads=1 2>&1 | $G1'" \
  "T:nas-ro-flagged|bash -o pipefail -c '$N -- s87_only_flagged_items_are_read_only --test-threads=1 2>&1 | $G1'" \
  "T:nas-refresh-export|bash -o pipefail -c '$N -- refresh_export_set_reports_change_and_is_idempotent --test-threads=1 2>&1 | $G1'"
else
q nexpR-13154ece-b $R \
  "T:api-export-share-red|bash -o pipefail -c '$A --test pr_2026_11_16_nas_export_share_acl_tests -- an_export_is_served_as_its_own_share_and_its_read_only_subtree_holds_on_every_path --test-threads=1 2>&1 | $G1'" \
  "T:nas-ro-library-red|bash -o pipefail -c '$N -- s87_a_read_only_export_share_never_makes_its_library_share_read_only --test-threads=1 2>&1 | $G1'"
fi ) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|nexp'
