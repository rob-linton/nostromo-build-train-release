#!/bin/bash
# L6 for L3 (#83866 NAS durability carry, 21734fb9): two GitHub-red tests in crates the PR does not touch, each twice at the head, and once at main 6803937b (control job naswbXm).
set -u; cd /var/tmp/example-lane/rr; TL='env SAMPLECI_TEST_LANES=10-12 ../scripts/test-lane.sh'
W='grep -v -E "^ *(Compiling|Checking|Blocking|Downloaded|Downloading)" | tail -n 600'
S3='-p sample_storage-api --test pr_2026_11_01_s3_hidden_bucket_zero_leak_tests -- --test-threads=1'
DLM='-p sample_project-api --test pr_2026_07_21_nas_dlm_d1_selfheal_tests -- --test-threads=1'
( . ./slotc-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 600/')"; L6_NEED=45; L6_CAP=200
G=df5f48cf66b32153afd2843e8380d0fb7ec85548
q naswbX-${G:0:8}-c $G \
  "T:s3-run1|bash -o pipefail -c '$TL cargo test --no-fail-fast $S3 2>&1 | $W'" \
  "T:s3-run2|bash -o pipefail -c '$TL cargo test --no-fail-fast $S3 2>&1 | $W'" \
  "T:dlm-run1|bash -o pipefail -c '$TL cargo test --no-fail-fast $DLM 2>&1 | $W'" \
  "T:dlm-run2|bash -o pipefail -c '$TL cargo test --no-fail-fast $DLM 2>&1 | $W'"
G=09fb5f973bbb6c4087755a048d27767ff7f52875
q naswbXm-${G:0:8}-c $G \
  "T:s3-main|bash -o pipefail -c '$TL cargo test --no-fail-fast $S3 2>&1 | $W'" \
  "T:dlm-main|bash -o pipefail -c '$TL cargo test --no-fail-fast $DLM 2>&1 | $W'"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
