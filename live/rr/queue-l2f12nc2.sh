#!/bin/bash
# L6 for L2: F12 5bcc4844, three whole files --nocapture --test-threads=1; plus keyset file on main 9b6f74dc (order-dependence oracle). Slot C.
set -u; cd /var/tmp/example-lane/rr; TL='env SAMPLECI_TEST_LANES=10-12 ../scripts/test-lane.sh'
G=63dc8402e84b411f48a24253d538d6cba822a92f; M=1dc438f3365e18e564f62e2a880e88d93a55f938
F='grep -v -E "^ *(Compiling|Checking|Blocking|Downloaded|Downloading)" | tail -n 900'
( . ./slotc-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 1000/')"; L6_NEED=30; L6_CAP=200
q l2f12nc2-${G:0:8}-c $G \
  "T:listings|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-api --test pr_2026_11_21_admin_listings_label_zero_leak_tests -- --nocapture --test-threads=1 2>&1 | $F'" \
  "T:shares|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-api --test pr_2026_11_21_admin_shares_hidden_items_tests -- --nocapture --test-threads=1 2>&1 | $F'" \
  "T:keyset|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-api --test pr_2026_10_09_activity_keyset_paging_tests -- --nocapture --test-threads=1 2>&1 | $F'"
q l2keymain-${M:0:8}-c $M \
  "T:keyset-main|bash -o pipefail -c '$TL cargo test --no-fail-fast -p sample_project-api --test pr_2026_10_09_activity_keyset_paging_tests -- --nocapture --test-threads=1 2>&1 | $F'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
