#!/bin/bash
# L6 for L3 (after-28): PR #84053 draft, PR/release-number-from-verified-deb 9529c7f6 (stacked on nasup3 9a26eede). Slot C, behind nasup3J + relguardG.
set -u; cd /var/tmp/example-lane/rr; TL='env SAMPLECI_TEST_LANES=10-12 ../scripts/test-lane.sh'
G=a5e019aad84288b399572696a306db0c35fa4eef
E='grep -E ": (error|warning)(\[|:)|^error|^warning: unused|^ *--> " | tail -n 200'
T='grep -E "Running|^test |test result|panicked|^error|SELF-SKIP|OPT-IN|left:|right:" | tail -n 600'
C='--manifest-path ../tools/sampleci-ctl/Cargo.toml'; K='--manifest-path ../tools/sampleci-console/Cargo.toml'
KT='tests::a_disc_dialog_names_the_release_by_the_number_inside_the_checked_package tests::portal_o_names_the_package_number_and_keeps_the_listing_when_the_package_has_none nas_tests::nas_o_names_the_release_by_the_number_inside_the_checked_sampleci_nas_package nas_tests::nas_installed_number_comes_from_the_sampleci_nas_package_file tests::upgrade_dialogs_name_ExampleOrg_n_with_the_build_and_never_invent_a_number nas_tests::nas_dialogs_name_ExampleOrg_n_only_where_it_is_known'
( . ./slotc-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 900/')"; L6_NEED=30; L6_CAP=200
q c11bG-${G:0:8}-c $G \
  "T:ctl-clippy|bash -o pipefail -c 'cargo clippy --message-format short $C --all-targets -- -D warnings 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:con-clippy|bash -o pipefail -c 'cargo clippy --message-format short $K --all-targets -- -D warnings 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:ctl-test|bash -o pipefail -c '$TL cargo test --no-fail-fast $C --bin sampleci-ctl -- upgrade_media:: release_version:: 2>&1 | $T'" \
  "T:con-test|bash -o pipefail -c 'cargo test --no-fail-fast $K --lib -- $KT 2>&1 | $T'" \
  "T:con-script|bash -o pipefail -c 'cd .. && bash scripts/test-sampleci-console.sh 2>&1 | tail -n 40'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
