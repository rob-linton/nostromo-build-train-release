#!/bin/bash
# L6 for L3 (M1b NAS support bundle upload, stacked on M1a c074fadc, new migration): PR/nas-support-bundle-upload de9138c0. Slot C.
set -u; cd /var/tmp/example-lane/rr; TL='env SAMPLECI_TEST_LANES=10-12 ../scripts/test-lane.sh'
G=97bcb6029f2f77c419927e447628d307e75c1c19
E='grep -E ": (error|warning)(\[|:)|^error|^warning: unused|^ *--> " | tail -n 200'
T='grep -E "Running|^test |test result|panicked|^error|SELF-SKIP|OPT-IN|left:|right:" | tail -n 600'
P='-p sample_project-api -p sample_project-db -p sample_project-audit -p sampleci-nas-enroll'
C='--manifest-path ../tools/sampleci-ctl/Cargo.toml'; K='--manifest-path ../tools/sampleci-console/Cargo.toml'
SN='git diff --stat -- ../tools/sampleci-console/tests/snapshots || echo NO-GIT; git diff -- ../tools/sampleci-console/tests/snapshots | head -n 600'
( . ./slotc-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 900/')"; L6_NEED=45; L6_CAP=200
q m1bG3-${G:0:8}-c $G \
  "T:check|bash -o pipefail -c 'cargo check --message-format short --tests $P 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:clippy|bash -o pipefail -c 'cargo clippy --message-format short --tests $P -- -D warnings 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:upload-tests|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-api --features test-license-injection --test pr_2026_11_21_nas_support_bundle_upload_tests -- --test-threads=1 2>&1 | $T'" \
  "T:dl-tests|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-api --test pr_2026_11_21_support_bundle_download_tests -- --test-threads=1 2>&1 | $T'" \
  "T:lib-nsb|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-api --lib nas_support_bundles 2>&1 | $T'" \
  "T:lib-sb|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-api --lib support_bundles 2>&1 | $T'" \
  "T:audit|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-audit 2>&1 | $T'" \
  "T:db-lib|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-db --lib 2>&1 | $T'" \
  "T:enroll-lib|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sampleci-nas-enroll --lib 2>&1 | $T'" \
  "T:ctl-check|bash -o pipefail -c 'cargo check --message-format short --all-targets $C 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:ctl-clippy|bash -o pipefail -c 'cargo clippy --message-format short --all-targets $C -- -D warnings 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:ctl-test|bash -o pipefail -c '$TL cargo test --no-fail-fast $C support_bundle 2>&1 | $T'" \
  "T:con-check|bash -o pipefail -c 'cargo check --message-format short --all-targets $K 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:con-clippy|bash -o pipefail -c 'cargo clippy --message-format short --all-targets $K -- -D warnings 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:con-test|bash -o pipefail -c '$TL cargo test --no-fail-fast $K 2>&1 | $T'" \
  "T:con-snap-regen|bash -o pipefail -c 'env SAMPLECI_UPDATE_SNAPSHOTS=1 cargo test --no-fail-fast $K 2>&1 | grep -E \"^test result|FAILED\" | tail -n 20; $SN'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
