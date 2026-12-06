#!/bin/bash
# L6 26 Nov 13:5xZ for L2: C3 #84730 "Not stored" wording: red 03b86836 / green 85755604 (all console targets). Slot B.
set -u; cd /var/tmp/example-lane/rr; TL='env SAMPLECI_TEST_LANES=10-12 ../scripts/test-lane.sh'
E='grep -E ": (error|warning)(\[|:)|^error|^warning: unused|^ *--> " | tail -n 120'
F='grep -E -A12 "Running|^test |test result|panicked at|^error" | grep -v -E "^--$" | tail -n 300'
M='--manifest-path ../tools/sampleci-console/Cargo.toml -p sampleci-console'
RV(){ git -C /home/reviewer/src/sample_project6 rev-parse refs/l6pr/$1; }
( . ./slotb-q.sh; L6_NEED=20; L6_CAP=200
eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"
R=$(RV rc3b)
q rgc3red2-${R:0:8}-b $R \
  "T:r|bash -o pipefail -c 'cargo test $M --no-fail-fast 2>&1 | $F; exit \${PIPESTATUS[0]}'"
eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 300/')"
G=$(RV hc3b)
q rgc3grn2-${G:0:8}-b $G \
  "T:fm|bash -o pipefail -c 'cargo fmt --manifest-path ../tools/sampleci-console/Cargo.toml -- --check 2>&1 | head -n 80; exit \${PIPESTATUS[0]}'" \
  "T:cl|bash -o pipefail -c 'cargo clippy --locked --message-format short $M --all-targets -- -D warnings 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:t|bash -o pipefail -c 'cargo test --locked $M --no-fail-fast 2>&1 | $F; exit \${PIPESTATUS[0]}'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
