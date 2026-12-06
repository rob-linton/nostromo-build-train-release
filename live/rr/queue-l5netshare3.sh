#!/bin/bash
# L6 for L5 (XO MAJOR 2, end-user network-drive address): PR/library-network-share 08744463 (+frontend-api-routes.json). Slot C.
set -u; cd /var/tmp/example-lane/rr; TL='env SAMPLECI_TEST_LANES=10-12 ../scripts/test-lane.sh'
G=fa1ca7d756da75072da449924b30652a2d76cc3a
E='grep -E ": (error|warning)(\[|:)|^error|^warning: unused|^ *--> " | tail -n 200'
W='grep -v -E "^ *(Compiling|Checking|Blocking|Downloaded|Downloading)" | tail -n 600'
P='-p sample_project-api -p sample_project-db'; F='--features s3,azure'
FL='export PATH=$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
( . ./slotc-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 700/')"; L6_NEED=30; L6_CAP=200
q l5netshare3-${G:0:8}-c $G \
  "T:fmt|bash -o pipefail -c 'cargo fmt $P -- --check 2>&1 | tail -n 60'" \
  "T:clippy|bash -o pipefail -c 'cargo clippy --message-format short $P --all-targets $F -- -D warnings 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:newfile|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-api $F --test pr_2026_11_21_library_network_share_tests -- --test-threads=1 2>&1 | $W'" \
  "T:regress|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-api $F --test pr_2026_09_16_library_get_zeroleak_404_body_tests --test pr_2026_08_13_nas_servable_shares_tests --test pr_2026_08_12_nas_share_toggle_tests --test classification_frontend_route_parity_runtime_tests -- --test-threads=1 2>&1 | $W'" \
  "T:fe-pubget|bash -o pipefail -c '$FL; cd ../frontend && flutter pub get --enforce-lockfile 2>&1 | tail -n 40'" \
  "T:fe-analyze|bash -o pipefail -c '$FL; cd ../frontend && flutter analyze --no-fatal-infos 2>&1 | tail -n 200'" \
  "T:fe-test|bash -o pipefail -c '$FL; cd ../frontend && flutter test test/features/files/library_network_drive_button_test.dart test/core/widgets/help_link_targets_test.dart test/core/i18n/catalogue_parity_test.dart test/core/i18n/i18n_catalogue_sync_test.dart 2>&1 | tail -n 200'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
