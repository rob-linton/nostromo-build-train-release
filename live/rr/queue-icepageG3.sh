#!/bin/bash
# L6 for L3 (HARD ListViews paging token, stacked on F2+F8 cbcf8f3f): PR/iceberg-listviews-paging-token 2d922585.
set -u; cd /var/tmp/example-lane/rr; TL='env SAMPLECI_TEST_LANES=10-12 ../scripts/test-lane.sh'
G=9255e370f3e45a37c4c624170e3ad6cffd98df06
E='grep -E ": (error|warning)(\[|:)|^error|^warning: unused|^ *--> " | tail -n 200'
W='grep -v -E "^ *(Compiling|Checking|Blocking|Downloaded|Downloading)" | tail -n 600'
L6PKG=sample_project-iceberg
( . ./slotc-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 600/')"; L6_NEED=45; L6_CAP=200
q icepageG3-${G:0:8}-c $G \
  "T:check|bash -o pipefail -c 'cargo check --tests --message-format short -p $L6PKG 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:clippy|bash -o pipefail -c 'cargo clippy --message-format short -p $L6PKG --all-targets -- -D warnings 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:lib|bash -o pipefail -c '$TL cargo test --no-fail-fast -p $L6PKG --lib 2>&1 | $W'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
