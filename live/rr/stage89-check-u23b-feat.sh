#!/bin/bash
# L6 17 Nov: U23b compile gate, the clippy feature set only, with the train's embedded-frontend stub (train2_host.py FEATURE_STUBS).
set -u
. /var/tmp/build-train/ec2/env.sh; . /var/tmp/example-lane/rr/stage89-env.sh
U="$1"; F="azure,block_compression_zstd,cluster-mode,datalake-engine,dev-mock-storage,e2e-test-aids,embedded-frontend,iceberg,monoio-storage,provenance-topology,s3,s3-api,test-harness,test-hooks,test-license-injection"
C="cd backend; export CARGO_INCREMENTAL=0; mkdir -p ../frontend/build/web && printf '<!doctype html><title>build-train lint stub</title>\n' > ../frontend/build/web/index.html; cargo check --workspace --all-targets --features $F > /tmp/l6c.\$\$ 2>&1; r=\$?; grep -E '^error|^ *--> |could not compile' /tmp/l6c.\$\$ | head -n 60; tail -n 2 /tmp/l6c.\$\$; rm -f /tmp/l6c.\$\$; echo \"== rc=\$r CHECK:clippyfeat\""
cd /home/reviewer/src/sample_project6 && exec python3 scripts/build_train.py remote-run --lane l6 --sha "$U" -- "$C"
