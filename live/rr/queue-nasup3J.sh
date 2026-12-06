#!/bin/bash
# L6 for L3 (PR/nas-online-upgrade-guide 04e253d9 (XO C6), stacked on #83562): sampleci-console check, clippy, all tests, then the upgrade-online-80x25 snapshot regenerated and shown.
set -u; cd /var/tmp/example-lane/rr; TL='env SAMPLECI_TEST_LANES=10-12 ../scripts/test-lane.sh'
G=8cf1107b1c40e9b844b3cf16d9792c31b3d416a6
E='grep -E ": (error|warning)(\[|:)|^error|^warning: unused" | tail -n 200'
W='grep -v -E "^ *(Compiling|Checking|Blocking|Downloaded|Downloading)" | tail -n 600'
MP='--manifest-path ../tools/sampleci-console/Cargo.toml'
( . ./slotc-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 600/')"; L6_NEED=20; L6_CAP=200
q nasup3J-${G:0:8}-c $G \
  "T:check|bash -o pipefail -c 'cargo check --message-format short --tests $MP 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:clippy|bash -o pipefail -c 'cargo clippy --message-format short --tests $MP -- -D warnings 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:test|bash -o pipefail -c '$TL cargo test --no-fail-fast $MP 2>&1 | $W'" \
  "T:snapshot|bash -o pipefail -c 'SAMPLECI_UPDATE_SNAPSHOTS=1 $TL cargo test $MP online_update_downloads_checks_then_upgrades_from_the_folder 2>&1 | tail -n 15; git -C .. diff --stat -- tools/sampleci-console/tests/snapshots; cat -A ../tools/sampleci-console/tests/snapshots/upgrade-online-80x25.txt'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
