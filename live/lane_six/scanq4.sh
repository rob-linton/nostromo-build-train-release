#!/bin/bash
# L3's GREEN half d85bf344 on buildnode_a, after the RED half has ended; L8's three programs (office24.sh) go between if they are asked for
until grep -q "ended\|never free" /tmp/lane_six/scanq3-go.out 2>/dev/null; do sleep 20; done
while [ -e /tmp/lane_six/L3-GREEN-WAIT ]; do sleep 20; done
while [ -e /tmp/lane_six/OFFICE-FIRST ]; do sleep 20; done
cd /var/tmp/l6-scanq-green/backend || exit 2
for i in $(seq 1 60); do
  /var/tmp/lane-nine/offload/vmrun.sh --lane L6 --vm buildnode_a --minutes 110 -- bash -c 'export SAMPLECI_TEST_REQUIRE_PREREQS=1 CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_DEV_DEBUG=0 CARGO_INCREMENTAL=0; echo "LOAD before $(uptime | sed "s/.*load/load/") tesseract=$(tesseract --version 2>&1 | head -n 1)"; timeout 6000 bash ../scripts/test-lane.sh cargo test --locked --no-fail-fast -p sample_project-api --test api_00 -- scan_queue:: --nocapture --test-threads=1; r=$?; echo "LOAD after $(uptime | sed "s/.*load/load/")"; echo "SCANQ rc=$r"; exit $r' > /tmp/lane_six/scanq4.out 2>&1; r=$?
  [ $r = 3 ] || { echo "ended rc=$r try=$i $(date -u +%T)"; exit $r; }; sleep 60
done; echo "never free"; exit 3
