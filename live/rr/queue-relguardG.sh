#!/bin/bash
# L6 for L3 (after-28): PR/portal-release-number-guard ef2dd95f, sampleci-ctl portal.rs only. Slot C.
set -u; cd /var/tmp/example-lane/rr; TL='env SAMPLECI_TEST_LANES=10-12 ../scripts/test-lane.sh'
G=f68c17d5ec05e011b8b7aab7bd50d76712b87334
E='grep -E ": (error|warning)(\[|:)|^error|^warning: unused|^ *--> " | tail -n 200'
T='grep -E "Running|^test |test result|panicked|^error|SELF-SKIP|OPT-IN|left:|right:" | tail -n 600'
C='--manifest-path ../tools/sampleci-ctl/Cargo.toml'
( . ./slotc-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 900/')"; L6_NEED=30; L6_CAP=200
q relguardG-${G:0:8}-c $G \
  "T:ctl-check|bash -o pipefail -c 'command -v dpkg-deb || echo NO-DPKG-DEB; cargo check --message-format short $C --tests 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:ctl-clippy|bash -o pipefail -c 'cargo clippy --message-format short $C --all-targets -- -D warnings 2>&1 | $E; exit \${PIPESTATUS[0]}'" \
  "T:portal-download|bash -o pipefail -c '$TL cargo test --no-fail-fast $C portal_download 2>&1 | $T'" \
  "T:portal-all|bash -o pipefail -c '$TL cargo test --no-fail-fast $C portal 2>&1 | $T'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
