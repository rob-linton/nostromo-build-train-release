#!/bin/bash
# L6 17 Nov (XO order 1): compile-only gate for U23b on stage89 before the full run. Usage: stage89-check-u23b.sh <union40>
set -u
. /var/tmp/build-train/ec2/env.sh; . /var/tmp/example-lane/rr/stage89-env.sh
U="$1"; F="azure,block_compression_zstd,cluster-mode,datalake-engine,dev-mock-storage,e2e-test-aids,embedded-frontend,iceberg,monoio-storage,provenance-topology,s3,s3-api,test-harness,test-hooks,test-license-injection"
P='^error|^ *--> |could not compile'
C="cd backend; export CARGO_INCREMENTAL=0;"
for s in "default|cargo check --workspace --all-targets" "clippyfeat|cargo check --workspace --all-targets --features $F" "nas-fakes|cargo check -p sampleci-nas --all-targets --features test-fakes"; do
  l=${s%%|*}; c=${s#*|}; C="$C $c > /tmp/l6c.\$\$ 2>&1; r=\$?; grep -E '$P' /tmp/l6c.\$\$ | head -n 60; tail -n 2 /tmp/l6c.\$\$; rm -f /tmp/l6c.\$\$; echo \"== rc=\$r CHECK:$l\";"
done
cd /home/reviewer/src/sample_project6 && exec python3 scripts/build_train.py remote-run --lane l6 --sha "$U" -- "$C"
